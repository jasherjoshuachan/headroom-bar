# Troubleshooting

## What the bar shows

| Bar | Meaning |
|---|---|
| `62% 3:40p` | 62% left, resets today at 3:40 pm |
| `62% Wed` | resets within a week, on that day |
| `~62% Wed` | the source refused the latest request, so this is the last good reading |
| `off` | the source isn't running or you're signed out (normal) |
| `err` | the source is there but couldn't be read: click the item for the reason |
| `bad config` | `accounts.json` can't be read: click the item for the reason |

## Common reasons for `err`

- **"login expired: open Claude Code once to renew it"**: the Claude token ran out. Open Claude Code (any command) and
  Headroom picks it up on the next refresh. Headroom never renews the token itself.
- **"usage API HTTP 429"**: you asked too often. Headroom waits before the next try and shows the last good reading
  marked `~`. **Refresh Now** tries immediately.
- **"Claude Code login not found in Keychain"**: that `login` folder has no sign-in. Check the path in `accounts.json`.
  `~/.claude` is the default login; another login is its own folder such as `~/.claude-second`.
- **"couldn't read the language server's CSRF token" / "GetUserStatus RPC didn't answer"**: Antigravity is running but
  Headroom can't read it. Antigravity can change how it exposes this between versions; please open an issue with your
  Antigravity version.
- **"provider took over 20s, stopped"**: a provider hung. Run it by hand to see why:
  `python3 /Applications/Headroom.app/Contents/Resources/providers/<name>.py '{"label":"X"}'`.
- **"couldn't run python3"**: install the Xcode Command Line Tools: `xcode-select --install`.

## The icons are missing from the menu bar

- Keep Headroom in `/Applications`. On macOS 27, menu bar managers lose items from apps elsewhere.
- Bartender, Thaw and similar tools remember items by app. A new app (or a renamed one) starts hidden: open the
  manager's settings and move Headroom's items to the visible section.
- Too many items for the bar? Shorten labels (6 characters at most) or set `"enabled": false` on an entry.

## Start commands and PATH

`start_command` and `stop_command` run with a minimal PATH (the one launchd gives apps), so Homebrew tools such as
`llama-server` aren't found by name. Use full paths (`/opt/homebrew/bin/...`). A provider must never put text it got
from the network into `actions[].command`, because Headroom runs that command as a shell command.
