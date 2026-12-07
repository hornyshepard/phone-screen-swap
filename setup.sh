#!/usr/bin/env bash
# One-time setup on a Mac (Apple silicon): Python tools, CorridorKey (the neural keyer, ~1.3 GB with its model).
# Needs: python3, node 22+, ffmpeg (brew install ffmpeg), Google Chrome in /Applications.
set -e
cd "$(dirname "$0")"
for t in python3 node ffmpeg git; do command -v $t >/dev/null || { echo "missing: $t"; exit 1; }; done
[ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ] || { echo "missing: Google Chrome in /Applications"; exit 1; }
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q opencv-python-headless numpy pillow
mkdir -p external out work
if [ ! -d external/CorridorKey ]; then
  git clone https://github.com/nikopueringer/CorridorKey.git external/CorridorKey
  git -C external/CorridorKey checkout -q 97e55a4   # the version this was tested with
fi
(cd external/CorridorKey && bash Install_CorridorKey_Linux_Mac.sh < /dev/null)
echo "Setup done."
