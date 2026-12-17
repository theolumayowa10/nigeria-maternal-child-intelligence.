# Power BI build guide

**Fastest route: open the ready-made project.** `powerbi/pbip/NigeriaMCH.pbip` is a complete Power BI project (PBIP: PBIR report + TMDL model). It has 3 pages at 1280 × 720, a 19-table model with the real mart data embedded (no data source to set up), 23 measures, and native Power BI text: page titles, questions, visual titles and subtitles, KPI cards, slicers, page buttons and tables are all Segoe UI. The custom charts are 23 Deneb (Vega-Lite) visuals bound to model fields.

1. Power BI Desktop (current version). If it refuses the folder, turn on **File → Options → Preview features → Power BI Project (.pbip) save option** and **Store reports using enhanced metadata format (PBIR)**, then restart.
2. **File → Open** → `powerbi/pbip/NigeriaMCH.pbip`. Sign in if asked, so Desktop can load the certified **Deneb** visual from AppSource.
3. **Refresh** once. The data is embedded as M `#table` literals, so it needs no connection.
4. Regenerate after changing the warehouse: `ingest/export_marts.sh -d phc`, then `python3 powerbi/build_pbip.py`. `python3 powerbi/preview_pbip.py` renders a static layout check to `powerbi/preview/` (also in `docs/preview/powerbi/`).

Every JSON file is validated against Microsoft's published PBIR schemas (report, page, pages, visualContainer, version, pbir, pbism, pbip), and every Deneb spec compiles with Vega-Lite 5. The project was built and checked on Linux, so it has not yet been opened in Power BI Desktop: if Desktop flags anything on first open, the generator is the place to fix it.

The rest of this guide rebuilds the report by hand, visual by visual, on the live warehouse.

---

## 1. Setup

1. Install the **Deneb** custom visual from AppSource (it is certified).
2. **Get data** → PostgreSQL → server `localhost`, database `phc` → select every view in `mart`. If you are not running Postgres, load `data/marts/*.csv` with Text/CSV instead.
3. **View → Themes → Browse** → `powerbi/theme.json` (dark).
4. **Canvas:** Format page → Canvas settings → Custom **1600 × 900**. Set the page background to `#11181A`.
5. Create a `_Measures` table and paste in `powerbi/measures.dax`. Tabular Editor → Advanced scripting is the fastest way.
6. **Helper tables.** Their DAX is in the comments of `measures.dax`: `ReadinessComponent`, `WF`, `DeathAge`, `VaccStatus`, `PpPhcBand`, and the `Unit Cost` what-if parameter.

## 2. Model

| From (many) | To (one) | Key |
|---|---|---|
| fact_facility | dim_state / dim_lga / dim_ward / dim_facility_type / dim_ownership / dim_power_band | `*_key` |
| fact_ward_coverage | dim_ward, dim_lga, dim_power_band | `ward_key`, `lga_key`, `power_band_key` |
| dim_lga → dim_state | | `state_key` |
| lga_gap | dim_lga (1:1, single direction) | `lga_key` |
| fact_state_outcome_round | dim_state, dim_round | `state_key`, `ndhs_round` |
| fact_zone_outcome, fact_national_outcome | dim_round | `ndhs_round` |
| allocation | budget_scenario, dim_lga, dim_state | `scenario`, `lga_key`, `state_key` |
| state_panel, lga_action, lga_rank_uncertainty | dim_state / dim_lga | `state_key`, `lga_key` |
| association, access_lorenz, access_inequality, mc_summary, strategy_comparison | *(stand-alone evidence tables)* | |
| fact_annual_indicator | *(no relationship; measures filter `year <= [Selected Round]`)* | |

- Hide every `*_key` column. Sort `dim_round[round_label]` by `ndhs_round`.
- The **NDHS round pills** come from a slicer on `dim_round[round_label]`, filtered to `has_state_data = TRUE`. Set it to single select, tile style, default 2023/24, and sync it across Overview and Readiness.
- The **budget pills** on Investment come from a slicer on `budget_scenario[scenario]`, single select, default ₦1bn.

## 3. Shell (identical on all three pages)

| Element | Position (x, y, w, h) | Build |
|---|---|---|
| Title + italic question | 24, 14 | *Nigeria Maternal & Child Care Intelligence*, Segoe UI Semibold 23, `#E6ECEC`. Question 12.5 italic `#8C989C`. |
| Page tabs | 560, 18, 468, 36 | Page navigator: Overview · Diagnosis · Action. Selected: ink text + 2 px `#3D8597` underline. |
| Period pills | 1046, 18, 360, 32 | NDHS round slicer (Overview, Diagnosis) or budget slicer (Action). Selected fill `#2E6B79`, others `#223036`. |
| ∑ ↺ ⓘ | 1440, 18, 120, 32 | ∑ shows the methods tooltip page, ↺ the reset bookmark, ⓘ the sources tooltip page. |
| Cards | | Fill `#192225`, 1 px `#26323A` border, radius 2, 12 px gutters, 24 px margins. |

## 4. Page 1: Overview (*Is care for mothers and newborns reaching more people?*)

Four tall column cards (381 × 804), each stacking a KPI, an area chart, a donut and bars, as in the reference.

| Col | KPI | Area by year (Deneb 09) | Donut (Deneb 03) | Bottom visual |
|---|---|---|---|---|
| 1 | Under-5 mortality vs previous round | U5MR 2000 → round | Deaths by age | U5MR by zone, top 3 |
| 2 | Basic vaccination | DTP3 coverage | All basic / partial / zero-dose | Zero-dose by zone, top 3 |
| 3 | Skilled birth attendance | Neonatal mortality | Facility vs home births | **Largest skilled-birth declines since 2013** (diverging, `state_panel[sba_change]`) |
| 4 | People per PHC, footer = access Gini | People per PHC by zone (gold) | **People by recommended action** (`lga_action`) | Skilled birth bar + facility-delivery tick (Deneb 05) |

## 5. Page 2: Diagnosis (*Why is primary care failing, and where?*)

| Area | Visual | Fields / measures |
|---|---|---|
| KPI row (5 × 300 × 128) | Avg readiness · **Readiness ↔ skilled birth r 0.70** (CI, p) · **Access Gini 0.35** · PHCs in dark wards · Zero-dose | `[Corr r]`, `[Access Gini]` |
| Row 2 left (760 × 300), tabs by outcome | **Forest plot**: r with 95% CI per driver, gold tick = partial r controlling for North/South, grey = not significant | Deneb on `association`, `[Corr Colour]` |
| Row 2 right, Drivers / Variance | **State regression scatter**: 37 states, readiness (Drivers) or people per PHC (Variance) vs skilled birth, OLS line, r · p · n, North/South colour, top residuals labelled | Deneb 07 + rule layer `[Regression Fitted SBA]` |
| Row 3 left, Gap / Break-even / Geography | Gap = **Lorenz curve** with Gini; Break-even = readiness points vs maximum; Geography = readiness vs national by zone | `access_lorenz`; Deneb 05; Deneb 04 |
| Row 3 middle, Actions / PHCs | Actions = worst-served 155 LGAs at their centroids, colour = action, size = people, white ring = robust priority. PHCs = zone donut bubbles | Deneb 08 on `lga_action` + `dim_lga` |
| Row 3 middle (Break-even) | Power drag by zone | bar |
| Row 3 right | **Skilled birth trend matrix** 2013 / 2018 / 2023-24 / Δ / rank, red = clear decline (≥10 pts) | Matrix on `state_panel`, background `[SBA Change Colour]` |

## 6. Page 3: Action (*What should be fixed first, where, and does the rule matter?*)

| Area | Visual | Fields / measures |
|---|---|---|
| KPI row | PHCs funded · People reached · **Reach in robust-priority LGAs 97.7%** · **Ranking stability ρ 0.94** · **Robust priority LGAs 63** | `[Strategy Reach in Robust LGAs %]`, `[Ranking Stability rho]`, `[Robust Priority LGAs]` |
| Row 2 left | People reached vs the chosen rule (diverging) | `[Strategy Reach vs Chosen %]` |
| Row 2 middle | **Efficiency vs targeting frontier**: 4 rules × 3 budgets, x = people reached, y = % in robust-priority LGAs | Deneb 07 on `strategy_comparison` |
| Row 2 right | What the 155 worst-served LGAs need (bars by action) | `lga_action`, gap_quintile = 1 |
| Row 3 left (880 × 386) | **Priority action list**: LGA, action, people, per PHC, readiness, dark %, Monte Carlo rank interval (5th–95th), funded at selected budget | Table on `priority_action_list` + Deneb interval column |
| Row 3 right, Drivers / Waterfall | Waterfall budget → zones (Deneb 06); Drivers = reach curve (Deneb 09) | `allocation` |

## 7. Palette (dark only)

| Role | Hex |
|---|---|
| Page / card / border | `#11181A` / `#192225` / `#26323A` |
| Series 1 (petrol) | `#3D8597` |
| Series 2 (mint, main bars) | `#7CC3C5` |
| Series 3 (gold: markers, subtotals, North) | `#C49D4E` |
| Series 4 (slate) | `#8A93B8` |
| Negative / decline | `#E0858A`, cell `#4A2A2D`; gain cell `#1F3A3C` |

Adjacent series pass a colour-vision-deficiency separation check on the dark surface (worst ΔE 14.3). Every mark also carries a direct label, so colour is never the only cue.
