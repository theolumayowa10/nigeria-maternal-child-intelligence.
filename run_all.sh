#!/usr/bin/env bash
# Build the whole warehouse: ./run_all.sh [psql connection args]
# Example: ./run_all.sh -h localhost -U postgres -d phc
set -euo pipefail
cd "$(dirname "$0")"
for f in $(ls sql/[0-9][0-9]_*.sql | sort); do
  echo ">> $f"
  psql -q -v ON_ERROR_STOP=1 "$@" -f "$f"
done
