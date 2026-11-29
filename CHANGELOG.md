# Changelog

Format: [Keep a Changelog](https://keepachangelog.com), versions follow [Semantic Versioning](https://semver.org).

## [0.1.2] - 2026-11-29
Fixes from a full audit of 0.1.1.
- The release is now one universal binary (Apple Silicon and Intel) with a macOS 14 minimum. The 0.1.0 and 0.1.1 builds
  were arm64 only and needed macOS 26, although the README said macOS 14.
- A provider that leaves a child process behind can no longer freeze every item: output is read with a deadline and
  capped at 1 MB, and every system command the providers run has a timeout.
- Claude: honours `Retry-After` after a 429 instead of calling again every minute; says "login expired" instead of
  sending an expired token; reads per-model weekly windows from the `limits` list; caps every window by the week; drops a
  cached reading once its reset time has passed; writes the cache atomically.
- Antigravity: only reads servers inside `Antigravity.app` (other editors ship a server with the same name), tries every
  match, and reads a pool that has a reset time but no fraction as empty (inferred from the wire format).
- Refreshes about 5 seconds after the Mac wakes.
- `accounts.json`: one bad entry no longer hides the others, `"enabled": "false"` works, labels are cut at 6 characters.
- CI builds the app and checks the architectures and minimum macOS; actions are pinned by commit; Dependabot watches them.
- `scripts/test-hang.sh` reproduces the hung-provider case against the real app.
- Tests also run on macOS's own Python 3.9. New docs: troubleshooting, uninstall, first-open steps for macOS 15.

## [0.1.1] - 2026-11-27
- A reading served from cache because the source refused is now marked with `~` on the bar, not only in the dropdown.
- Providers refresh side by side, so one slow source no longer delays the others.
- A broken `accounts.json` shows `bad config` and says why, instead of looking like an empty one.
- The Claude provider deletes the cached readings of earlier versions of itself.
- Tests for the Antigravity pool and token rules.
- README: `python3` is a runtime requirement; the cask uses the current `depends_on macos:` form and quits the app on uninstall.

## [0.1.0] - 2026-11-27
First public release.
- Menu bar item per account, two compact rows each (percent remaining and reset time).
- Providers: Claude Code (any login), Antigravity, local model servers (llama.cpp, Ollama, LM Studio, MLX).
- Config lives in `~/.config/headroom/`; providers you add there load without a rebuild.
- "Refresh Now" always reads live. The Claude reading is cached 5 minutes otherwise.
- The 5-hour row never shows more than the weekly limit has left.
