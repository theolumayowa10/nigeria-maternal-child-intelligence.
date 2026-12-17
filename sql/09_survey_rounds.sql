-- =====================================================================
-- 09  Survey rounds and annual series (drives the NDHS round toggle and
--     the "by year" area charts on the Overview page).
--   raw  : NDHS 2013 / 2018 / 2023-24 at state, zone and national level
--          (DHS Program API, IsPreferred = 1) and World Bank WDI 2000-2024
--          (UN IGME mortality, WHO/UNICEF WUENIC coverage).
--   dw   : dim_round, fact_state_outcome_round, fact_zone_outcome,
--          fact_national_outcome, fact_annual_indicator
--   mart : views of the above + zone readiness and state-by-ownership
--          readiness for the matrix visual.
-- =====================================================================

DROP TABLE IF EXISTS raw.ndhs_state_rounds, raw.ndhs_zone_rounds, raw.ndhs_national_rounds, raw.wdi_annual CASCADE;
CREATE TABLE raw.ndhs_state_rounds (round text, state text, anc4_pct text, facility_delivery_pct text,
    skilled_birth_pct text, basic_vacc_pct text, zero_dose_pct text, u5mr_10yr text);
CREATE TABLE raw.ndhs_zone_rounds  (round text, zone text, anc4_pct text, facility_delivery_pct text,
    skilled_birth_pct text, basic_vacc_pct text, zero_dose_pct text, u5mr_10yr text);
CREATE TABLE raw.ndhs_national_rounds (round text, anc4_pct text, facility_delivery_pct text, skilled_birth_pct text,
    basic_vacc_pct text, zero_dose_pct text, u5mr_5yr text, nmr_5yr text, imr_5yr text);
CREATE TABLE raw.wdi_annual (year text, u5mr text, nmr text, dtp3_pct text, mcv1_pct text, mmr text);

\copy raw.ndhs_state_rounds    FROM 'data/raw/ndhs_state_rounds.csv'    WITH (FORMAT csv, HEADER true)
\copy raw.ndhs_zone_rounds     FROM 'data/raw/ndhs_zone_rounds.csv'     WITH (FORMAT csv, HEADER true)
\copy raw.ndhs_national_rounds FROM 'data/raw/ndhs_national_rounds.csv' WITH (FORMAT csv, HEADER true)
\copy raw.wdi_annual           FROM 'data/raw/wdi_annual_2000_2024.csv' WITH (FORMAT csv, HEADER true)

-- ---------- dw ----------
DROP TABLE IF EXISTS dw.dim_round, dw.fact_state_outcome_round, dw.fact_zone_outcome,
                     dw.fact_national_outcome, dw.fact_annual_indicator CASCADE;

CREATE TABLE dw.dim_round AS
SELECT round::smallint AS ndhs_round,
       CASE round WHEN '2024' THEN '2023/24' ELSE round END AS round_label,
       lag(round::smallint) OVER (ORDER BY round::smallint) AS previous_round,
       round::smallint IN (2013, 2018, 2024) AS has_state_data
FROM raw.ndhs_national_rounds;
ALTER TABLE dw.dim_round ADD PRIMARY KEY (ndhs_round);

CREATE TABLE dw.fact_state_outcome_round AS
SELECT s.state_key, r.round::smallint AS ndhs_round,
       NULLIF(r.anc4_pct,'')::numeric              AS anc4_pct,
       NULLIF(r.facility_delivery_pct,'')::numeric AS facility_delivery_pct,
       NULLIF(r.skilled_birth_pct,'')::numeric     AS skilled_birth_pct,
       NULLIF(r.basic_vacc_pct,'')::numeric        AS basic_vacc_pct,
       NULLIF(r.zero_dose_pct,'')::numeric         AS zero_dose_pct,
       NULLIF(r.u5mr_10yr,'')::numeric             AS u5mr_10yr
FROM raw.ndhs_state_rounds r
JOIN dw.dim_state s ON s.state = stg.norm_state(r.state);
ALTER TABLE dw.fact_state_outcome_round ADD PRIMARY KEY (state_key, ndhs_round);

CREATE TABLE dw.fact_zone_outcome AS
SELECT zone, round::smallint AS ndhs_round, anc4_pct::numeric AS anc4_pct,
       facility_delivery_pct::numeric AS facility_delivery_pct, skilled_birth_pct::numeric AS skilled_birth_pct,
       basic_vacc_pct::numeric AS basic_vacc_pct, zero_dose_pct::numeric AS zero_dose_pct,
       u5mr_10yr::numeric AS u5mr_10yr
FROM raw.ndhs_zone_rounds;
ALTER TABLE dw.fact_zone_outcome ADD PRIMARY KEY (zone, ndhs_round);

CREATE TABLE dw.fact_national_outcome AS
SELECT round::smallint AS ndhs_round, anc4_pct::numeric AS anc4_pct,
       facility_delivery_pct::numeric AS facility_delivery_pct, skilled_birth_pct::numeric AS skilled_birth_pct,
       basic_vacc_pct::numeric AS basic_vacc_pct, zero_dose_pct::numeric AS zero_dose_pct,
       u5mr_5yr::numeric AS u5mr, nmr_5yr::numeric AS nmr, imr_5yr::numeric AS imr,
       -- deaths-by-age split used by the Overview donut (per 1,000 live births)
       nmr_5yr::numeric                          AS deaths_neonatal,
       imr_5yr::numeric - nmr_5yr::numeric       AS deaths_postneonatal,
       u5mr_5yr::numeric - imr_5yr::numeric      AS deaths_age_1_4,
       100 - basic_vacc_pct::numeric - zero_dose_pct::numeric AS partial_vacc_pct
FROM raw.ndhs_national_rounds;
ALTER TABLE dw.fact_national_outcome ADD PRIMARY KEY (ndhs_round);

CREATE TABLE dw.fact_annual_indicator AS
SELECT year::smallint AS year, NULLIF(u5mr,'')::numeric AS u5mr, NULLIF(nmr,'')::numeric AS nmr,
       NULLIF(dtp3_pct,'')::numeric AS dtp3_pct, NULLIF(mcv1_pct,'')::numeric AS mcv1_pct,
       NULLIF(mmr,'')::numeric AS mmr
FROM raw.wdi_annual;
ALTER TABLE dw.fact_annual_indicator ADD PRIMARY KEY (year);

-- ---------- marts ----------
CREATE OR REPLACE VIEW mart.dim_round              AS SELECT * FROM dw.dim_round;
CREATE OR REPLACE VIEW mart.fact_state_outcome_round AS SELECT * FROM dw.fact_state_outcome_round;
CREATE OR REPLACE VIEW mart.fact_zone_outcome      AS SELECT * FROM dw.fact_zone_outcome;
CREATE OR REPLACE VIEW mart.fact_national_outcome  AS SELECT * FROM dw.fact_national_outcome;
CREATE OR REPLACE VIEW mart.fact_annual_indicator  AS SELECT * FROM dw.fact_annual_indicator;

-- Zone readiness profile (Readiness page bars, map bubbles, Overview people-per-PHC bars)
CREATE OR REPLACE VIEW mart.zone_readiness AS
WITH f AS (
    SELECT s.zone, r.readiness_score, r.readiness_band, f.functional_status, f.power_band_key
    FROM dw.fact_facility f
    JOIN dw.fact_facility_readiness r USING (facility_key)
    JOIN dw.dim_state s USING (state_key)
    WHERE f.is_primary AND f.is_operational
), p AS (
    SELECT s.zone, sum(g.population) AS population, sum(g.primary_facilities) AS ward_phc,
           sum(g.wards_without_phc) AS wards_without_phc, sum(g.pop_without_phc) AS pop_without_phc
    FROM dw.lga_gap g JOIN dw.dim_state s USING (state_key) GROUP BY s.zone
)
SELECT f.zone, count(*) AS phc,
       round(avg(readiness_score), 2) AS avg_readiness,
       round(100.0 * avg((functional_status = 'Functional')::int), 2) AS pct_functional,
       round(100.0 * avg((power_band_key IN (0, 1))::int), 2) AS pct_phc_dark,
       count(*) FILTER (WHERE readiness_band = '80-100 Ready')  AS band_ready,
       count(*) FILTER (WHERE readiness_band = '60-79 Basic')   AS band_basic,
       count(*) FILTER (WHERE readiness_band = '40-59 Low')     AS band_low,
       count(*) FILTER (WHERE readiness_band = '0-39 Critical') AS band_critical,
       p.population, p.wards_without_phc, p.pop_without_phc,
       round(p.population / NULLIF(p.ward_phc, 0)) AS pop_per_phc
FROM f JOIN p USING (zone)
GROUP BY f.zone, p.population, p.ward_phc, p.wards_without_phc, p.pop_without_phc;

-- State x ownership readiness (matrix: red = below the zone average)
CREATE OR REPLACE VIEW mart.state_ownership_readiness AS
WITH b AS (
    SELECT s.zone, s.state, o.ownership,
           count(*) AS phc, avg(r.readiness_score) AS avg_readiness,
           100.0 * avg((f.power_band_key IN (0, 1))::int) AS pct_phc_dark
    FROM dw.fact_facility f
    JOIN dw.fact_facility_readiness r USING (facility_key)
    JOIN dw.dim_state s USING (state_key)
    JOIN dw.dim_ownership o USING (ownership_key)
    WHERE f.is_primary AND f.is_operational AND o.ownership IN ('Public', 'Private')
    GROUP BY s.zone, s.state, o.ownership
)
SELECT zone, state, ownership, phc, round(avg_readiness, 1) AS avg_readiness, round(pct_phc_dark, 1) AS pct_phc_dark,
       round(sum(avg_readiness * phc) OVER w / sum(phc) OVER w, 1) AS zone_avg_readiness,
       avg_readiness < sum(avg_readiness * phc) OVER w / sum(phc) OVER w AS below_zone_avg
FROM b
WINDOW w AS (PARTITION BY zone, ownership);

-- ---------- data-quality tests for this layer ----------
INSERT INTO dq.test_result (layer, test_name, severity, failed_rows, total_rows)
SELECT * FROM (VALUES
 ('dw','every survey state maps to dim_state', 'error',
    (SELECT count(*) FROM raw.ndhs_state_rounds r WHERE NOT EXISTS
        (SELECT 1 FROM dw.dim_state s WHERE s.state = stg.norm_state(r.state))),
    (SELECT count(*) FROM raw.ndhs_state_rounds)),
 ('dw','37 states in each NDHS round (2013, 2018, 2024)', 'error',
    (SELECT count(*) FROM (SELECT ndhs_round FROM dw.fact_state_outcome_round GROUP BY 1 HAVING count(*) <> 37) x), 3),
 ('dw','6 zones in each NDHS round', 'error',
    (SELECT count(*) FROM (SELECT ndhs_round FROM dw.fact_zone_outcome GROUP BY 1 HAVING count(*) <> 6) x), 3),
 ('dw','survey percentages within 0-100', 'error',
    (SELECT count(*) FROM dw.fact_state_outcome_round
      WHERE least(anc4_pct, facility_delivery_pct, skilled_birth_pct, basic_vacc_pct, zero_dose_pct) < 0
         OR greatest(anc4_pct, facility_delivery_pct, skilled_birth_pct, basic_vacc_pct, zero_dose_pct) > 100),
    (SELECT count(*) FROM dw.fact_state_outcome_round)),
 ('dw','skilled birth >= facility delivery - 5pp (survey consistency)', 'warn',
    (SELECT count(*) FROM dw.fact_state_outcome_round WHERE skilled_birth_pct < facility_delivery_pct - 5),
    (SELECT count(*) FROM dw.fact_state_outcome_round)),
 ('dw','national U5MR >= IMR >= NMR', 'error',
    (SELECT count(*) FROM dw.fact_national_outcome WHERE NOT (u5mr >= imr AND imr >= nmr)),
    (SELECT count(*) FROM dw.fact_national_outcome)),
 ('dw','annual series covers 2000-2024 without gaps', 'error',
    (SELECT 25 - count(*) FROM dw.fact_annual_indicator WHERE year BETWEEN 2000 AND 2024), 25),
 ('dw','2024 survey matches the 2024 state fact (skilled birth)', 'error',
    (SELECT count(*) FROM dw.fact_state_outcome o JOIN dw.fact_state_outcome_round r
        ON r.state_key = o.state_key AND r.ndhs_round = 2024
      WHERE abs(o.skilled_birth_pct - r.skilled_birth_pct) > 0.15), 37)
) t(layer, test_name, severity, failed_rows, total_rows);

UPDATE dq.test_result
SET status = CASE WHEN failed_rows = 0 THEN 'PASS' WHEN severity = 'warn' THEN 'WARN' ELSE 'FAIL' END
WHERE status IS NULL;

SELECT layer, test_name, failed_rows, total_rows, status FROM dq.test_result
WHERE test_id > (SELECT max(test_id) - 8 FROM dq.test_result) ORDER BY test_id;
