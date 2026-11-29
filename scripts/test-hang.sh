#!/bin/bash
# Regression test for the provider timeout: a provider that leaves a child holding its output open must be stopped,
# and the next refresh must still run (the app used to freeze every item). Needs a GUI session (it starts the app
# for ~15 s and briefly adds menu bar items). Not part of verify.sh for that reason.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -x build/Headroom.app/Contents/MacOS/Headroom ] || ./scripts/build.sh
T=$(mktemp -d); mkdir -p "$T/cfg/providers"
cat > "$T/cfg/providers/hang.py" <<PY
import subprocess, time
open("$T/starts.log", "a").write(str(int(time.time())) + "\n")
subprocess.Popen(["sleep", "120"])
time.sleep(120)
PY
cat > "$T/cfg/providers/quick.py" <<PY
import json
open("$T/quick.log", "a").write("x\n")
print(json.dumps({"status": "ok", "meters": [{"name": "Day", "pct": 50}]}))
PY
printf '[{"provider":"hang","label":"H"},{"provider":"quick","label":"Q"}]' > "$T/cfg/accounts.json"
HEADROOM_CONFIG_DIR="$T/cfg" HEADROOM_CACHE_DIR="$T/cache" HEADROOM_PROVIDER_TIMEOUT=2 HEADROOM_REFRESH_SECONDS=4 \
  build/Headroom.app/Contents/MacOS/Headroom & pid=$!
sleep 14
alive=no; kill -0 $pid 2>/dev/null && alive=yes
hangs=$(wc -l < "$T/starts.log" | tr -d ' '); quick=$(wc -l < "$T/quick.log" | tr -d ' ')
kill $pid 2>/dev/null || true; pkill -f "sleep 120" || true; pkill -f "$T/cfg/providers/hang.py" || true; rm -rf "$T"
echo "app alive: $alive | hang provider started $hangs times | quick provider ran $quick times"
[ "$alive" = yes ] && [ "$hangs" -ge 3 ] && [ "$quick" -ge 3 ] && echo "test-hang: ok" || { echo "test-hang: FAILED"; exit 1; }
