#!/bin/sh
# Refresh the app's data files and push them. Run from the repo root.
set -e
cd "$(dirname "$0")/.."
python3 scripts/build_data.py
if git diff --quiet -- data; then
  echo "no data change"
  exit 0
fi
git add data
git -c user.name="ZSC Bot" -c user.email="bot@zsc.local" commit -q -m "data: automatic refresh $(date -u +%Y-%m-%dT%H:%MZ)"
git push origin HEAD:main
echo "pushed"
