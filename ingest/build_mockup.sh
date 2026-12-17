#!/usr/bin/env bash
# Rebuild mockup/index.html from the exported marts: ingest/build_mockup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 ingest/make_mockup_data.py mockup/data.json
python3 - <<'P'
d=open('mockup/data.json').read(); t=open('ingest/mockup_template.html').read()
open('mockup/index.html','w').write(t.replace('/*DATA*/null', d))
P
echo "built mockup/index.html"
