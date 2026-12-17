#!/usr/bin/env bash
# Export every mart view to data/marts/*.csv (for Power BI "Get data > Text/CSV" or the HTML mockup)
# Usage: ingest/export_marts.sh [psql connection args]
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p data/marts
for v in $(psql -At "$@" -c "select table_name from information_schema.views where table_schema='mart' order by 1"); do
  psql -q "$@" -c "\copy (select * from mart.$v) to 'data/marts/$v.csv' with (format csv, header true)"
  echo "exported $v"
done
