#!/usr/bin/env bash
# Regenerates docs/screenshots from the demo page (scripts/demo.py, a made-up server) and docs/architecture.png.
# Usage: scripts/screenshots.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT=$PWD; PORT=8091
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
python3 scripts/demo.py $PORT > /dev/null 2>&1 &
DEMO=$!
trap 'kill $DEMO 2>/dev/null || true' EXIT
for _ in $(seq 50); do curl -fs -o /dev/null "http://127.0.0.1:$PORT/api/status" && break; sleep 0.2; done
curl -fs -o /dev/null "http://127.0.0.1:$PORT/api/status" || { echo "the demo page did not start"; exit 1; }
rm -f docs/screenshots/*.png
"$CHROME" --headless=new --hide-scrollbars --virtual-time-budget=4000 --force-device-scale-factor=1 \
  --window-size=1280,900 --screenshot="$ROOT/docs/screenshots/status.png" "http://127.0.0.1:$PORT/" 2>/dev/null
echo "saved status"
# Phone: headless Chrome will not go below ~500 px, so the page goes in a 390 px iframe that is cropped
"$CHROME" --headless=new --hide-scrollbars --virtual-time-budget=4000 --force-device-scale-factor=2 --window-size=600,1700 \
  --screenshot="$ROOT/docs/screenshots/status-phone.png" "file://$ROOT/scripts/phone.html?src=http://127.0.0.1:$PORT/" 2>/dev/null
sips -c 3400 780 "$ROOT/docs/screenshots/status-phone.png" >/dev/null
echo "saved status-phone"
"$CHROME" --headless=new --hide-scrollbars --force-device-scale-factor=2 --window-size=1340,1150 \
  --screenshot="$ROOT/docs/architecture.png" "file://$ROOT/docs/architecture.html" 2>/dev/null || true
