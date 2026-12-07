#!/usr/bin/env python3
"""
Claude subscription usage for Headroom. Works for any plan (Pro, Max, Team, Enterprise):
it shows whichever usage windows the account reports, in the order the API gives them.

Account fields (accounts.json):
    "login": Claude Code config folder, e.g. "~/.claude-second". Omit or "~/.claude" for the default login.

Reads that Claude Code login from the macOS Keychain. Zero LLM tokens used.
The token is never printed or written anywhere.
"""

import getpass
import hashlib
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

from _common import CACHE_DIR, FORCE, account_arg, emit, parse_iso, read_cache, write_cache

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
ICON = {"path": "/Applications/Claude.app/Contents/Resources/TrayIconTemplate@2x.png", "style": "template"}

# The usage endpoint rate-limits (HTTP 429), so hit it at most every MIN_INTERVAL seconds
# and keep serving the last good reading (up to MAX_STALE seconds) when it refuses.
MIN_INTERVAL = 300
MAX_STALE = 3600
DEFAULT_BACKOFF = 120   # seconds to leave the endpoint alone after a 429 that names no wait

# Short names for window keys the API is known to send; any other key is shown with its words tidied up.
SHORT = {"five_hour": "5h", "seven_day": "Week"}
FIRST = ["five_hour", "seven_day"]


def config_dir(login):
    """None for the default ~/.claude login, else the absolute folder path."""
    if not login:
        return None
    path = os.path.abspath(os.path.expanduser(login))
    return None if path == os.path.expanduser("~/.claude") else path


def keychain_service(cfg):
    # Claude Code names the Keychain entry after the config folder: the default login uses the bare name,
    # others add the first 8 hex of sha256(CLAUDE_CONFIG_DIR).
    if cfg is None:
        return "Claude Code-credentials"
    return "Claude Code-credentials-" + hashlib.sha256(cfg.encode()).hexdigest()[:8]


def meter_name(key):
    if key in SHORT:
        return SHORT[key]
    words = key.replace("seven_day", "week").replace("five_hour", "5h").split("_")
    return " ".join(w.capitalize() if not w[0].isdigit() else w for w in words if w)


def meters(data):
    """Every usage window in the response (anything with a utilization number), known ones first.
    A known window the account has but isn't in right now (e.g. no 5h window open) keeps its row as "–",
    so the top and bottom rows mean the same thing every refresh."""
    keys = [k for k, v in data.items()
            if (isinstance(v, dict) and v.get("utilization") is not None) or (k in FIRST and k in data)]
    keys.sort(key=lambda k: (FIRST.index(k) if k in FIRST else len(FIRST), list(data).index(k)))
    out = []
    for k in keys:
        w = data[k] if isinstance(data[k], dict) else {}
        if w.get("utilization") is None:
            out.append({"name": meter_name(k), "text": "–"})
        else:
            out.append({"name": meter_name(k),
                        "pct": max(0, min(100, 100 - int(round(w["utilization"])))),
                        "reset": w.get("resets_at")})
    # Per-model weekly windows (for example one model's own weekly cap) arrive in a "limits" list.
    for lim in data.get("limits") or []:
        if not isinstance(lim, dict) or lim.get("kind") != "weekly_scoped" or not lim.get("is_active"):
            continue
        model = (((lim.get("scope") or {}).get("model") or {}).get("display_name")) or "model"
        name = f"Week {model}"
        if lim.get("percent") is not None and not any(m["name"] == name for m in out):
            out.append({"name": name, "pct": max(0, min(100, 100 - int(round(lim["percent"])))),
                        "reset": lim.get("resets_at")})
    return cap_by_week(out)


def cap_by_week(out):
    """At 0% for the week you are locked out whatever the 5h row or a per-model row says,
    so every other window shows 0% (and the week's reset). When the week still has headroom,
    each window keeps its own percentage and reset time."""
    week = next((m for m in out if m["name"] == "Week" and "pct" in m), None)
    if week and week["pct"] == 0:
        for m in out:
            if m is not week and "pct" in m:
                m["pct"], m["reset"] = 0, week["reset"]
    return out


def read_oauth(service):
    """The login's OAuth block from the Keychain. Several entries can share one service name (a stray one made
    under account "unknown" holds only MCP data), and `security -s` alone picks any of them at random. So ask for
    the entry under your own account name first, then fall back to any entry that actually has the token."""
    for account in (getpass.getuser(), None):
        cmd = ["security", "find-generic-password", "-s", service] + (["-a", account] if account else []) + ["-w"]
        try:
            oauth = json.loads(subprocess.check_output(cmd, stderr=subprocess.DEVNULL, timeout=5)).get("claudeAiOauth")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
            continue
        if oauth:
            return oauth
    raise subprocess.CalledProcessError(44, "security")   # not found: reported as "login not found"


def fetch_live(service):
    try:
        oauth = read_oauth(service)
        expires = oauth.get("expiresAt")   # milliseconds since the epoch
        if isinstance(expires, (int, float)) and expires / 1000 < time.time():
            # Claude Code renews this token when it runs. Don't renew it here: refresh tokens are single-use,
            # and using one would sign Claude Code out.
            return {"status": "error", "error": "login expired: open Claude Code once to renew it"}
        req = urllib.request.Request(USAGE_URL, headers={
            "Authorization": f"Bearer {oauth['accessToken']}",
            "anthropic-beta": "oauth-2025-04-20",
        })
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        plan = oauth.get("subscriptionType")
        result = {"status": "ok", "meters": meters(data)}
        if plan:
            result["plan"] = str(plan).capitalize()
        return result
    except subprocess.CalledProcessError:
        return {"status": "error", "error": "Claude Code login not found in Keychain"}
    except urllib.error.HTTPError as e:
        hint = (" (rate limited, will retry)" if e.code == 429
                else " (login expired? open Claude Code once)" if e.code in (401, 403) else "")
        result = {"status": "error", "error": f"usage API HTTP {e.code}{hint}"}
        if e.code == 429:
            try:
                wait = int(e.headers.get("Retry-After", ""))
            except (TypeError, ValueError):
                wait = DEFAULT_BACKOFF
            result["retry_after"] = max(30, min(wait, 3600))
        return result
    except Exception as e:
        return {"status": "error", "error": str(e)}


def prune_old_caches(current):
    """Each code change gets a new cache name; drop the readings of earlier versions for the same login."""
    prefix = current.rsplit("-", 1)[0] + "-"
    try:
        for name in os.listdir(CACHE_DIR):
            if name.startswith(prefix) and name not in (current, current.replace(".json", ".retry.json")):
                os.remove(os.path.join(CACHE_DIR, name))
    except OSError:
        pass


def get(account):
    service = keychain_service(config_dir(account.get("login")))
    # The cache name carries a hash of this file, so any code change (a new rule, a fixed bug) drops old
    # readings instead of serving what the previous version computed (stale-cache bug, 27 Nov 2026).
    with open(__file__, "rb") as f:
        code = hashlib.sha256(f.read()).hexdigest()[:6]
    cache = "claude-" + hashlib.sha256(service.encode()).hexdigest()[:8] + "-" + code + ".json"
    prune_old_caches(cache)
    retry_name = cache.replace(".json", ".retry.json")
    fetched_at, cached = read_cache(cache)
    now = time.time()
    # A reading is only good until the first reset it names: after that the numbers describe a window that's over.
    if cached and any((parse_iso(m.get("reset")) or now + 1) < now for m in cached.get("meters", [])):
        cached = None
    _, retry = read_cache(retry_name)
    backing_off = bool(retry) and now < retry.get("until", 0) and not FORCE
    if cached and not FORCE and now - fetched_at < MIN_INTERVAL:
        result = cached
    elif backing_off:
        result = ({**cached, "stale": True} if cached and now - fetched_at < MAX_STALE
                  else {"status": "error", "error": "rate limited by the usage API, waiting before the next try"})
    else:
        result = fetch_live(service)
        if result.get("status") == "ok":
            write_cache(cache, result)
            write_cache(retry_name, {"until": 0})
        else:
            if result.get("retry_after"):
                write_cache(retry_name, {"until": now + result["retry_after"]})
            result.pop("retry_after", None)
            if cached and now - fetched_at < MAX_STALE:
                result = {**cached, "stale": True}
    return {**result, "icon": ICON}


if __name__ == "__main__":
    emit(get(account_arg()))
