-- =====================================================================
-- 08  Power BI marts: friendly names, one view per model table
-- Power BI connects to these views (PostgreSQL connector) or to the CSV
-- exports in data/marts/ produced by ingest/export_marts.sh
-- =====================================================================
CREATE OR REPLACE VIEW mart.dim_state AS
SELECT state_key, state, zone FROM dw.dim_state;

CREATE OR REPLACE VIEW mart.dim_lga AS
SELECT l.lga_key, l.state_key, l.lga, l.lga_label, l.ward_count, l.population_2025,
       l.centroid_lat, l.centroid_lon
FROM dw.dim_lga l;

CREATE OR REPLACE VIEW mart.dim_ward AS
SELECT w.ward_key, w.ward_id, w.ward_name, w.lga_key, w.population_2025, w.ear_pct, w.power_band_key
FROM dw.dim_ward w;

CREATE OR REPLACE VIEW mart.dim_facility_type AS SELECT * FROM dw.dim_facility_type;
CREATE OR REPLACE VIEW mart.dim_ownership     AS SELECT * FROM dw.dim_ownership;
CREATE OR REPLACE VIEW mart.dim_power_band    AS SELECT power_band_key, power_band, readiness_pts FROM dw.dim_power_band;
CREATE OR REPLACE VIEW mart.budget_scenario   AS SELECT * FROM dw.budget_scenario;
CREATE OR REPLACE VIEW mart.readiness_weight  AS SELECT * FROM dw.readiness_weight;

CREATE OR REPLACE VIEW mart.fact_facility AS
SELECT f.facility_key, f.facility_uid, f.facility_name, f.state_key, f.lga_key, f.ward_key,
       f.facility_type_key, f.ownership_key, f.power_band_key, f.functional_status, f.settlement_type,
       f.latitude, f.longitude, f.is_primary, f.is_operational, f.is_locatable, f.geo_match_method,
       r.pts_status, r.pts_power, r.pts_scope, r.pts_location, r.pts_public,
       r.readiness_score, r.readiness_band
FROM dw.fact_facility f JOIN dw.fact_facility_readiness r USING (facility_key);

CREATE OR REPLACE VIEW mart.fact_ward_coverage AS SELECT * FROM dw.fact_ward_coverage;
CREATE OR REPLACE VIEW mart.fact_state_outcome AS SELECT * FROM dw.fact_state_outcome;

CREATE OR REPLACE VIEW mart.lga_gap AS
SELECT lga_key, state_key, population, wards, wards_without_phc, pop_without_phc, primary_facilities,
       round(pop_per_phc) AS pop_per_phc, round(avg_readiness, 1) AS avg_readiness,
       round(pct_critical, 1) AS pct_critical, round(pct_phc_dark, 1) AS pct_phc_dark,
       gap_index, national_rank, rank_in_state, gap_quintile
FROM dw.lga_gap;

CREATE OR REPLACE VIEW mart.allocation AS
SELECT scenario, budget_naira, facility_key, lga_key, state_key, readiness_score,
       round(catchment_pop) AS catchment_pop, priority_score, priority_rank, unit_cost,
       cumulative_cost, is_funded
FROM dw.allocation;

-- National snapshot used for "vs national" comparisons in KPI subtitles
CREATE OR REPLACE VIEW mart.national_benchmark AS
SELECT indicator, value, note FROM stg.ndhs_national
UNION ALL SELECT 'pop_per_phc', round(sum(population) / sum(primary_facilities)), 'GRID3 2026 / ward population 2025' FROM dw.lga_gap
UNION ALL SELECT 'avg_readiness', round(avg(readiness_score), 1), 'Operational primary facilities'
          FROM dw.fact_facility_readiness r JOIN dw.fact_facility f USING (facility_key)
          WHERE f.is_primary AND f.is_operational;

CREATE OR REPLACE VIEW mart.dq_test_result AS SELECT * FROM dq.test_result;
