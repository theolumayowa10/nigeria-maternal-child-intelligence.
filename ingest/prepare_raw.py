"""Prepare raw extracts for the warehouse from public sources.

Inputs (cloned from GitHub):
  - Kemabonta/nigeria-health-facilities-ward-ear  (GRID3 v4.0 facilities + 2025 ward population / electricity)
Outputs (data/raw/):
  - grid3_health_facilities_v4.csv   GRID3 records only (OSM additions dropped), columns as published
  - ward_population_ear_2025.csv     ward table as published
No values are changed here: cleaning happens in SQL (sql/02_staging.sql) so it is auditable.

Usage: python -I ingest/prepare_raw.py <path-to-kemabonta-repo> <output-dir>
"""
import sys
from pathlib import Path
import pandas as pd

src, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

COLS = ["uid", "source_id", "facility_name", "facility_type", "level_source", "level_harmonized",
        "ownership", "ownership_type", "functional_status", "settlement_type", "nhfr_facility_code",
        "state", "lga", "ward_name", "ward_id", "latitude", "longitude", "has_coords",
        "ward_ear_2025_pct", "ear_join_method", "grid3_input_sources", "grid3_issues"]

f = pd.read_csv(src / "data/nigeria_health_facilities_combined_v1.0.csv", low_memory=False, dtype=str)
f = f[f["source"].str.startswith("GRID3")][COLS]
f.to_csv(out / "grid3_health_facilities_v4.csv", index=False)

w = pd.read_csv(src / "data/ward_ear_2025_with_facility_counts.csv", dtype=str)
w.to_csv(out / "ward_population_ear_2025.csv", index=False)
print(f"facilities: {len(f):,}  wards: {len(w):,}")
