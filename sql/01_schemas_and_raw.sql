-- =====================================================================
-- Nigeria PHC Readiness Warehouse
-- 01  Schemas and raw landing tables
-- Target: PostgreSQL 14+ (tested on 16). Run with psql from the repo root.
-- Layers: raw (as published, all text) -> stg (typed, cleaned)
--         -> dw (star schema) -> mart (Power BI views) ; dq (tests)
-- =====================================================================
DROP SCHEMA IF EXISTS mart CASCADE;
DROP SCHEMA IF EXISTS dw   CASCADE;
DROP SCHEMA IF EXISTS stg  CASCADE;
DROP SCHEMA IF EXISTS dq   CASCADE;
DROP SCHEMA IF EXISTS raw  CASCADE;
CREATE SCHEMA raw; CREATE SCHEMA stg; CREATE SCHEMA dw; CREATE SCHEMA mart; CREATE SCHEMA dq;

-- GRID3 NGA Health Facilities v4.0 (CIESIN), joined to 2025 wards (Kemabonta 2026)
CREATE TABLE raw.grid3_facility (
    uid text, source_id text, facility_name text, facility_type text, level_source text,
    level_harmonized text, ownership text, ownership_type text, functional_status text,
    settlement_type text, nhfr_facility_code text, state text, lga text, ward_name text,
    ward_id text, latitude text, longitude text, has_coords text, ward_ear_2025_pct text,
    ear_join_method text, grid3_input_sources text, grid3_issues text
);

-- Ward population 2025 and electricity access rate (VIIRS night lights)
CREATE TABLE raw.ward_ear (
    ward_id text, ward_name text, lga text, state text, ward_pop_2025 text,
    ward_pop_lit_2025 text, ward_ear_2025_pct text, facilities text, primary_facilities text
);

-- NDHS 2023-24 state indicators (PR157 Tables 11, 12, 15)
CREATE TABLE raw.ndhs_state (
    state text, zone text, anc4_pct text, skilled_birth_pct text, facility_delivery_pct text,
    u5mr_10yr text, nmr_10yr text, imr_10yr text, basic_vacc_pct text, zero_dose_pct text
);
CREATE TABLE raw.ndhs_national (indicator text, value text, note text);

-- Published cost anchors (BHCPF PHC grants)
CREATE TABLE raw.cost_reference (
    item text, naira_per_quarter text, naira_per_year text, source text, source_url text, published text
);

-- Optional: NMIS 2014 facility census (staff, power, water, cold chain). Loaded by 02 if present.
CREATE TABLE raw.nmis_facility (payload jsonb);
