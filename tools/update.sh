#!/bin/sh
# Fetch the newest closes, then rebuild the page around them.
set -e
cd "$(dirname "$0")/.."
python3 tools/checker.py --dbfile /tmp/latest.json
python3 tools/rebuild.py /tmp/latest.json index.html
