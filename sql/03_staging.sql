-- =====================================================================
-- 03  Staging: type casting, name harmonisation, standard categories
-- Every cleaning rule lives here so it is reviewable in one place.
-- =====================================================================

-- 3.1 State name harmonisation ("FCT, Abuja" and "Federal Capital Territory" -> "FCT")
CREATE OR REPLACE FUNCTION stg.norm_state(s text) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE
        WHEN s IS NULL OR btrim(s) = '' THEN NULL
        WHEN lower(s) IN ('fct, abuja','federal capital territory','fct','fct-abuja','abuja') THEN 'FCT'
        ELSE initcap(btrim(regexp_replace(s, '\s+', ' ', 'g')))
    END $$;

-- 3.2 Facilities
CREATE TABLE stg.facility AS
WITH typed AS (
    SELECT
        uid                                             AS facility_uid,
        source_id                                       AS grid3_id,
        NULLIF(btrim(facility_name), '')                AS facility_name,
        COALESCE(NULLIF(btrim(facility_type), ''), 'Not recorded') AS facility_type,
        COALESCE(NULLIF(level_harmonized, ''), 'Unknown')          AS care_level,
        CASE WHEN ownership IN ('Public','Private') THEN ownership ELSE 'Not recorded' END AS ownership,
        CASE
            WHEN ownership_type IN ('State Government','Local Government','Federal Government',
                                    'Military & Paramilitary Formations') THEN ownership_type
            WHEN ownership_type IN ('For Profit','Not For Profit') THEN 'Private ' || lower(ownership_type)
            ELSE 'Not recorded'
        END                                             AS ownership_type,
        CASE functional_status
            WHEN 'Functional'           THEN 'Functional'
            WHEN 'Partially Functional' THEN 'Partially functional'
            WHEN 'Not-Functional'       THEN 'Not functional'
            WHEN 'Closed'               THEN 'Closed'
            ELSE 'Not reported'
        END                                             AS functional_status,
        COALESCE(NULLIF(settlement_type, ''), 'Not recorded') AS settlement_type,
        NULLIF(nhfr_facility_code, '')                  AS nhfr_code,
        stg.norm_state(state)                           AS state,
        initcap(btrim(lga))                             AS lga,
        NULLIF(ward_id, '')                             AS ward_id,
        NULLIF(ward_name, '')                           AS ward_name,
        NULLIF(latitude, '')::numeric(9,6)              AS latitude,
        NULLIF(longitude, '')::numeric(9,6)             AS longitude,
        NULLIF(ward_ear_2025_pct, '')::numeric          AS ward_ear_pct,
        COALESCE(grid3_issues, '')                      AS grid3_issues,
        grid3_input_sources
    FROM raw.grid3_facility
)
SELECT
    t.*,
    -- coordinates inside Nigeria's bounding box (lat 4.2-13.9, lon 2.6-14.7)
    COALESCE(latitude BETWEEN 4.2 AND 13.9 AND longitude BETWEEN 2.6 AND 14.7, false) AS has_valid_coords,
    (grid3_issues ILIKE '%outside of ward boundary%')                  AS flag_outside_ward,
    (grid3_issues ILIKE '%cluster with another point in 50m%')         AS flag_cluster_50m,
    (care_level = 'Primary')                                           AS is_primary,
    -- Facilities that cannot deliver care today
    (functional_status IN ('Not functional','Closed'))                 AS is_closed_or_nonfunctional
FROM typed t;

ALTER TABLE stg.facility ADD PRIMARY KEY (facility_uid);
CREATE INDEX ON stg.facility (state, lga);
CREATE INDEX ON stg.facility (ward_id);

-- 3.3 Wards (population and electricity are measured, not modelled)
-- DQ finding: 168 source rows are shifted one column left (state blank, the state name sits in
-- "lga" and the LGA name sits in "ward_name"). Repair them when "lga" is a known state name.
CREATE TABLE stg.ward AS
SELECT
    ward_id,
    ward_name,
    CASE WHEN shifted THEN stg.norm_state(lga) ELSE stg.norm_state(state) END AS state,
    CASE WHEN shifted THEN initcap(btrim(ward_name)) ELSE initcap(btrim(lga)) END AS lga,
    shifted                                   AS repaired_shifted_row,
    ward_pop_2025::numeric                    AS population_2025,
    ward_pop_lit_2025::numeric                AS population_lit_2025,
    NULLIF(ward_ear_2025_pct, '')::numeric    AS ear_pct
FROM (
    SELECT r.*,
           (NULLIF(btrim(r.state), '') IS NULL
            AND stg.norm_state(r.lga) IN (SELECT stg.norm_state(state) FROM raw.ndhs_state)) AS shifted
    FROM raw.ward_ear r
) x;
-- DQ finding: one ward (Babura LGA) has a blank state and is not shifted.
-- Infer the state from the other wards of the same LGA when that LGA name belongs to exactly one state.
UPDATE stg.ward w
SET state = x.state
FROM (SELECT lga, min(state) AS state FROM stg.ward WHERE state IS NOT NULL
      GROUP BY lga HAVING count(DISTINCT state) = 1) x
WHERE w.state IS NULL AND w.lga = x.lga;
ALTER TABLE stg.ward ADD PRIMARY KEY (ward_id);

-- 3.4 NDHS state outcomes
CREATE TABLE stg.ndhs_state AS
SELECT
    stg.norm_state(state)                   AS state,
    zone,
    anc4_pct::numeric                       AS anc4_pct,
    skilled_birth_pct::numeric              AS skilled_birth_pct,
    facility_delivery_pct::numeric          AS facility_delivery_pct,
    u5mr_10yr::numeric                      AS u5mr,
    nmr_10yr::numeric                       AS nmr,
    imr_10yr::numeric                       AS imr,
    NULLIF(basic_vacc_pct, '')::numeric     AS basic_vacc_pct,
    NULLIF(zero_dose_pct, '')::numeric      AS zero_dose_pct
FROM raw.ndhs_state;
ALTER TABLE stg.ndhs_state ADD PRIMARY KEY (state);

CREATE TABLE stg.ndhs_national AS
SELECT indicator, value::numeric AS value, note FROM raw.ndhs_national;

CREATE TABLE stg.cost_reference AS
SELECT item, naira_per_year::numeric AS naira_per_year, source, source_url, published::date AS published
FROM raw.cost_reference;
