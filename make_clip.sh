#!/usr/bin/env bash
# The whole touch-track chain in one command:
#   ./make_clip.sh FILMED.mov recorder/logs/touch-log-....json SCREEN_URL out/NAME.mp4
# 1. touch_track.py: finds the white flash, lines the touches up with the video frames
# 2. replay.mjs: the real page gets the same touches in headless Chrome and is recorded
# 3. composite_ck.py: that recording goes onto the green phone (CorridorKey cut-out, light, glow)
set -e
cd "$(dirname "$0")"
[ $# -eq 4 ] || { echo "usage: $0 FILMED_VIDEO TOUCH_LOG SCREEN_URL OUT.mp4"; exit 1; }
VIDEO="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
LOG="$(cd "$(dirname "$2")" && pwd)/$(basename "$2")"
URL="$3"; OUT="$(mkdir -p "$(dirname "$4")" && cd "$(dirname "$4")" && pwd)/$(basename "$4")"
NAME="$(basename "$OUT" .mp4)"; mkdir -p work
echo "== 1/3 touch track"; .venv/bin/python touch_track.py "$VIDEO" "$LOG" "work/$NAME.track.json"
echo "== 2/3 replay on the real page"; node replay.mjs "work/$NAME.track.json" "$URL" "work/$NAME.screen.mp4"
echo "== 3/3 onto the phone"; (cd external/CorridorKey && uv run python ../../composite_ck.py "$VIDEO" "../../work/$NAME.screen.mp4" "$OUT" --scroll none)
echo "Done: $OUT"
