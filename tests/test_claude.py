#!/usr/bin/env python3
"""Regression checks for claude.py's meter rules. Run by scripts/verify.sh."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "providers"))
import claude

def w(u, r="2026-11-28T00:00:00+00:00"):
    return {"utilization": u, "resets_at": r}

# Week used up, 5h window unused (the 27 Nov 2026 Team case): the 5h row must not read 100%.
m = claude.meters({"five_hour": w(0.0, None), "seven_day": w(100.0)})
assert [x["pct"] for x in m] == [0, 0], m
assert m[0]["reset"] == m[1]["reset"], m
# Normal case: 5h lower than week stays as is.
m = claude.meters({"five_hour": w(70.0), "seven_day": w(10.0)})
assert [x["pct"] for x in m] == [30, 90], m
# No 5h window (Max): row stays "-" and the week is reported as is.
m = claude.meters({"five_hour": None, "seven_day": w(58.0)})
assert m[0].get("text") == "\u2013" and m[1]["pct"] == 42, m

# Keychain: a same-named entry without the token must never win over the real one.
import json, subprocess
real = json.dumps({"claudeAiOauth": {"accessToken": "x"}}).encode()
stray = json.dumps({"mcpOAuth": {}}).encode()
def fake(cmd, **kw):
    if "-a" in cmd:
        return real
    return stray
claude.subprocess.check_output = fake
assert claude.read_oauth("svc") == {"accessToken": "x"}
def only_stray(cmd, **kw):
    if "-a" in cmd:
        raise subprocess.CalledProcessError(44, cmd)
    return stray
claude.subprocess.check_output = only_stray
try:
    claude.read_oauth("svc"); raise SystemExit("expected not-found")
except subprocess.CalledProcessError:
    pass

# Every other window is capped by the week, including per-model weekly windows from the "limits" list.
m = claude.meters({"five_hour": w(10.0), "seven_day": w(100.0),
                   "limits": [{"kind": "weekly_scoped", "is_active": True, "percent": 20,
                               "resets_at": "2026-12-01T00:00:00+00:00", "scope": {"model": {"display_name": "Opus"}}},
                              {"kind": "weekly_scoped", "is_active": False, "percent": 0, "scope": {"model": {"display_name": "Idle"}}}]})
assert [(x["name"], x["pct"]) for x in m] == [("5h", 0), ("Week", 0), ("Week Opus", 0)], m
# When the week still has headroom, 5h and per-model windows keep their own percentages and reset times.
m = claude.meters({"five_hour": w(11.0, "2026-12-07T12:29:59+00:00"), "seven_day": w(18.0, "2026-12-12T22:59:59+00:00")})
assert [(x["name"], x["pct"], x["reset"]) for x in m] == [
    ("5h", 89, "2026-12-07T12:29:59+00:00"),
    ("Week", 82, "2026-12-12T22:59:59+00:00"),
], m
m = claude.meters({"seven_day": w(40.0), "limits": [{"kind": "weekly_scoped", "is_active": True, "percent": 20,
                   "resets_at": "x", "scope": {"model": {"display_name": "Opus"}}}]})
assert [(x["name"], x["pct"]) for x in m] == [("Week", 60), ("Week Opus", 80)], m

# get(): cache, force, stale, backoff, expiry and reset handling, with a throwaway cache folder and a fake API.
import tempfile, time, urllib.error, email.message
tmp = tempfile.mkdtemp()
claude.CACHE_DIR = tmp
import _common
_common.CACHE_DIR = tmp
calls = []
def fake_fetch(result):
    def f(service):
        calls.append(1)
        return dict(result)
    return f
future = "2999-01-01T00:00:00+00:00"
ok = {"status": "ok", "meters": [{"name": "Week", "pct": 50, "reset": future}]}
claude.fetch_live = fake_fetch(ok)
claude.FORCE = False
r = claude.get({}); assert r["status"] == "ok" and len(calls) == 1
r = claude.get({}); assert len(calls) == 1, "second read within 5 minutes must come from the cache"
claude.FORCE = True
claude.get({}); assert len(calls) == 2, "Refresh Now must read live"
claude.FORCE = False
# A refused request serves the last good reading, marked stale, and backs off when told to wait.
for f in os.listdir(tmp):
    if f.endswith(".json") and ".retry" not in f:
        import json as _j
        d = _j.load(open(os.path.join(tmp, f))); d["fetched_at"] = time.time() - 400; _j.dump(d, open(os.path.join(tmp, f), "w"))
claude.fetch_live = fake_fetch({"status": "error", "error": "usage API HTTP 429", "retry_after": 600})
n = len(calls)
r = claude.get({}); assert r.get("stale") is True and r["meters"][0]["pct"] == 50 and len(calls) == n + 1, r
assert "retry_after" not in r
r = claude.get({}); assert r.get("stale") is True and len(calls) == n + 1, "must not call the API while backing off"
# A cached reading whose reset time has passed is thrown away, not shown.
for f in os.listdir(tmp):
    os.remove(os.path.join(tmp, f))
past = {"status": "ok", "meters": [{"name": "Week", "pct": 0, "reset": "2000-01-01T00:00:00+00:00"}]}
claude.fetch_live = fake_fetch(past)
claude.get({})
claude.fetch_live = fake_fetch({"status": "error", "error": "down"})
claude.CACHE_DIR = _common.CACHE_DIR = tmp
for f in list(os.listdir(tmp)):
    if ".retry" in f:
        os.remove(os.path.join(tmp, f))
r = claude.get({}); assert r["status"] == "error", "an expired reading must not be served as current"
# Expired login: no API call, a clear message.
claude.read_oauth = lambda svc: {"accessToken": "x", "expiresAt": 1000}
calls.clear()
orig = urllib.request.urlopen if hasattr(claude, "urllib") else None
import importlib
fl = importlib.reload(claude)
fl.read_oauth = lambda svc: {"accessToken": "x", "expiresAt": 1000}
assert "expired" in fl.fetch_live("svc")["error"]
print("claude.py meter rules: ok")
