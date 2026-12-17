# Nigeria Maternal & Child Care Intelligence

![Overview](dashboard/overview.png)
![Diagnosis](dashboard/diagnosis.png)
![Action](dashboard/action.png)

**Open it:** `powerbi/pbip/NigeriaMCH.pbip` in Power BI Desktop (data embedded, nothing to connect). See `docs/BUILD_GUIDE.md`.

**Which LGAs have the weakest primary care for mothers and children, and where would the next ₦1bn reach the most people?**

A PostgreSQL warehouse and a three-page Power BI report built only on public, real-world data: 70,235 health facilities from the GRID3 registry, 2025 population and electricity access for 9,307 wards, NDHS maternal and child health outcomes for three survey rounds (2013, 2018, 2023-24) for all 36 states plus the FCT, and UN IGME / WUENIC annual series for 2000-2024.

Author: Mayowa · Health & Public Sector Analytics · Akure, Nigeria

---

## Key findings → actions

| Finding | Evidence | Action |
|---|---|---|
| **Readiness, not PHC numbers, tracks outcomes** | Readiness vs skilled birth across 37 states: r = 0.70 (95% CI 0.48 to 0.83), partial r = 0.47 after the North/South split. People per PHC: r = 0.08 (n.s.) | Spend on power, status and services before new buildings |
| **Access is concentrated** | PHC access Gini 0.35. The worst-served 20% of people have 6% of PHCs | Target LGAs, not states |
| **63 LGAs are priority under any reasonable weighting** | Worst-served fifth in ≥90% of 1,000 Monte Carlo re-weightings. Ranking ρ = 0.94 | Fund these first (22 Jigawa, 10 Borno, 8 Akwa Ibom, 6 Kano, 5 Sokoto) |
| **The funding rule matters** | At ₦1bn, need-ranking puts 98% of reach in robust-priority LGAs. Other rules manage 35–42%. Population-share and equal-split rules are dominated | Allocate by need, not by state quotas |
| **Progress reversed in three states** | Skilled birth 2013 → 2023/24: Kwara −23.8, Adamawa −14.3, Kogi −10.4 pts | Review these states' PHC programmes |
| **What each worst-served LGA needs** | Upgrade readiness 61 · power 39 · extend coverage 33 · demand-side 7 | A per-LGA action list in the dashboard |

Full write-up, methods and limits: [`docs/ANALYSIS.md`](docs/ANALYSIS.md).

## What's in the repo

```
data/raw/           public source extracts (see Data sources)
data/marts/         Power BI-ready CSVs exported from the mart views
ingest/             prepare_raw.py, fetch_dhs.py, export_marts.sh
sql/01-10           schemas → raw load → staging → star schema → readiness & gap → investment → DQ tests → marts → survey rounds → analytics
run_all.sh          builds the warehouse end to end
powerbi/            pbip/NigeriaMCH.pbip (open in Power BI Desktop), build_pbip.py (generates it),
                    preview_pbip.py, measures.dax, theme.json (dark), deneb/*.json
docs/ANALYSIS.md    decision memo: findings, methods, limits
docs/BUILD_GUIDE.md page-by-page build guide, mapping every visual to the reference layout
mockup/index.html   interactive HTML preview of all three pages (NDHS round and budget toggles, tabs, methods panel)
docs/preview/       screenshots of the target pages
```

## Quick start

```bash
# 1. Source extracts (already in data/raw; to rebuild from source)
git clone --depth 1 https://github.com/Kemabonta/nigeria-health-facilities-ward-ear ../src
python -I ingest/prepare_raw.py ../src data/raw

# 2. Build the warehouse (PostgreSQL 14+)
createdb phc
./run_all.sh -d phc            # prints the data-quality report at the end

# 3. Export marts for Power BI (or connect Power BI straight to the mart schema)
ingest/export_marts.sh -d phc
```

## Warehouse design

| Layer | Objects | Purpose |
|---|---|---|
| `raw` | 5 landing tables, all `text` | source files exactly as published |
| `stg` | `facility`, `ward`, `ndhs_state`, `cost_reference` | typing, name harmonisation, QA flags |
| `dw` | `dim_state`, `dim_lga`, `dim_ward`, `dim_facility_type`, `dim_ownership`, `dim_power_band`; `fact_facility`, `fact_facility_readiness`, `fact_ward_coverage`, `fact_state_outcome`; `lga_gap`, `facility_priority`, `allocation` | star schema and analytics tables |
| `mart` | 15 views | the Power BI model |
| `dq` | `test_result` | 24 tests: 16 pass, 8 documented warnings, 0 errors |

SQL techniques used: multi-step CTE pipelines; `percent_rank`, `rank … PARTITION BY`, `ntile`, and running totals with `SUM() OVER (ROWS UNBOUNDED PRECEDING)` for the greedy budget allocation; `percentile_cont` for robust LGA centroids; `FILTER` aggregates; generated columns; an immutable SQL function for name harmonisation; and set-based data repair.

### Data-quality issues found and fixed in SQL
- Two spellings of the FCT ("FCT, Abuja" and "Federal Capital Territory") were merged into one state.
- 167 ward rows were shifted one column left in the source (blank state, state name in the LGA column). These were detected and repaired, which restored all 774 LGAs.
- One ward had a blank state. Its state was inferred from the other wards in the same LGA.
- Facilities without coordinates (16.7%), points outside their own ward (12.7%) and 50 m duplicate clusters (12.2%) are all flagged. They lower the readiness score through the "verified location" component instead of being silently dropped.

### Readiness score (0-100, primary facilities)
| Component | Points | Observed input |
|---|---|---|
| Operating status | 35 | GRID3 functional status |
| Power | 25 | ward electricity access 2025 (VIIRS night lights) |
| Service scope | 20 | facility type (PHC/maternity vs clinic vs health post) |
| Verified location | 10 | GRID3 QA flags |
| Public, BHCPF-eligible | 10 | ownership |

The weights are analyst choices, stored in `dw.readiness_weight` so they can be changed in one place. Every input is an observed field. Nothing is simulated.

### LGA gap index
The gap index is a weighted percentile rank across the 774 LGAs: people per PHC (30%), share of people in wards without a PHC (20%), PHC readiness (25%), state skilled-birth gap (15%) and state under-5 mortality (10%).

### Investment model
- **Candidates:** public, operational PHCs scoring below 60 (19,623 facilities).
- **Unit cost:** the BHCPF grant for a high-volume PHC, ₦800,000 a quarter (₦3.2m a year).
- **Priority:** LGA need (60%), facility weakness (25%) and catchment size (15%).
- **Allocation:** PHCs are funded in priority order until each budget scenario (₦0.5bn, ₦1bn or ₦2bn) runs out.

## Data sources

| Source | Use | Licence |
|---|---|---|
| GRID3 NGA Health Facilities v4.0 (CIESIN, Columbia University, Oct 2026) | facility registry | CC BY 4.0 |
| Kemabonta, T. (2026), *Nigeria health facilities, combined layer with 2025 ward electricity access* | ward join, 2025 ward population, VIIRS electricity access | ODbL / CC BY-SA 4.0 |
| NPC & ICF (2025), *Nigeria DHS 2023-24 Key Indicators Report* (PR157), Tables 11, 12, 15; *Key Findings* (SR294) | state ANC4+, skilled birth, facility delivery, vaccination, zero-dose, mortality | DHS terms of use |
| DHS Program API (api.dhsprogram.com), NDHS 2003-2024, IsPreferred values | state, zone and national indicators by survey round | DHS terms of use |
| World Bank WDI: UN IGME (SH.DYN.MORT, SH.DYN.NMRT) and WHO/UNICEF WUENIC (SH.IMM.IDPT, SH.IMM.MEAS), 2000-2024 | annual trend charts | CC BY 4.0 |
| Federal Government / NPHCDA BHCPF grant announcement (Apr 2025), via Nairametrics and The Guardian | unit cost | public statement |

Derived data in this repository is shared under **CC BY-SA 4.0**, following the ward-level inputs. Attribution: "Contains data from GRID3 NGA Health Facilities v4.0 (CIESIN, Columbia University, CC BY 4.0); ward population and electricity access by T. Kemabonta (2026, CC BY-SA 4.0); NDHS 2023-24 (NPC & ICF)."

## Limitations
- Associations are ecological (37 states) and cross-sectional. They point to where to act; they do not prove cause.
- The Monte Carlo test perturbs only the gap-index weights. It is a sensitivity test of the ranking, not a model of outcomes.
- State NDHS outcomes are applied to every LGA in the state. There is no LGA-level survey estimate.
- State mortality rates are 10-year rates with wide confidence intervals in small states.
- The original 2023-24 report table left five zero-dose values blank. The survey-rounds layer (`sql/09`) fills them from the DHS API.
- Comparisons of funded areas use population-weighted state values on both sides. These differ slightly from the official national figures, which are weighted by births.
- Ward electricity access measures night-time light where people live. It does not measure a facility's own power supply.
- 49% of facilities have no functional status on record, so status points are a floor, not a measurement.
- "People in catchment" shares each ward's population equally across its PHCs. It is a reach estimate, not a health-impact or lives-saved figure.
- **Planned:** add the NMIS 2014 facility census (staff, water, cold chain) as a readiness baseline.
