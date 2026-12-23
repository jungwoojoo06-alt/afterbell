#!/bin/sh
# Fetch the newest closes, then rebuild the page around them.
set -e
cd "$(dirname "$0")/.."
python3 tools/checker.py --dbfile /tmp/latest.json
python3 tools/rebuild.py /tmp/latest.json index.html
# the page reads this file for fresh prices
python3 -c "import json;d=json.loads(json.load(open('/tmp/latest.json'))['json']);json.dump(d,open('latest.json','w'),separators=(',',':'))"
