-- =====================================================================
-- 05  Facility readiness score and LGA coverage gap
-- All inputs are observed fields. The weights are analyst choices, listed in
-- dw.readiness_weight so they can be changed in one place and audited.
-- =====================================================================

CREATE TABLE dw.readiness_weight (component text PRIMARY KEY, max_points int, rule text);
INSERT INTO dw.readiness_weight VALUES
 ('Operating status', 35, 'Functional 35, partially functional 20, not reported 15, non-functional/closed 0 (GRID3 functional_status)'),
 ('Power',            25, 'Ward electricity access 2025 (VIIRS): 75%+ 25, 50-75 19, 25-50 12, 10-25 6, <10 0'),
 ('Service scope',    20, 'Facility type: PHC/health centre/maternity/hospital 20, clinic 14, health post/dispensary 8, unclassified 10'),
 ('Verified location',10, 'Valid coordinates, inside its ward, not in a 50 m duplicate cluster'),
 ('Public & BHCPF-eligible', 10, 'Public ownership');

CREATE TABLE dw.fact_facility_readiness AS
SELECT
    f.facility_key,
    CASE f.functional_status
        WHEN 'Functional' THEN 35 WHEN 'Partially functional' THEN 20
        WHEN 'Not reported' THEN 15 ELSE 0 END                     AS pts_status,
    pb.readiness_pts                                               AS pts_power,
    CASE ft.service_scope
        WHEN 'Full MNCH package' THEN 20 WHEN 'Clinic services' THEN 14
        WHEN 'Basic outreach' THEN 8 ELSE 10 END                   AS pts_scope,
    CASE WHEN f.is_locatable THEN 10 ELSE 0 END                    AS pts_location,
    CASE WHEN o.bhcpf_eligible THEN 10 ELSE 0 END                  AS pts_public
FROM dw.fact_facility f
JOIN dw.dim_power_band   pb ON pb.power_band_key   = f.power_band_key
JOIN dw.dim_facility_type ft ON ft.facility_type_key = f.facility_type_key
JOIN dw.dim_ownership     o  ON o.ownership_key     = f.ownership_key;

ALTER TABLE dw.fact_facility_readiness
    ADD COLUMN readiness_score int GENERATED ALWAYS AS
        (pts_status + pts_power + pts_scope + pts_location + pts_public) STORED,
    ADD PRIMARY KEY (facility_key);

ALTER TABLE dw.fact_facility_readiness
    ADD COLUMN readiness_band text GENERATED ALWAYS AS (
        CASE WHEN pts_status + pts_power + pts_scope + pts_location + pts_public >= 80 THEN '80-100 Ready'
             WHEN pts_status + pts_power + pts_scope + pts_location + pts_public >= 60 THEN '60-79 Basic'
             WHEN pts_status + pts_power + pts_scope + pts_location + pts_public >= 40 THEN '40-59 Low'
             ELSE '0-39 Critical' END) STORED;

-- ---------------------------------------------------------------------
-- LGA coverage gap: CTE pipeline + window functions
-- ---------------------------------------------------------------------
CREATE TABLE dw.lga_gap AS
WITH ward_cov AS (                       -- 1. ward-level access
    SELECT lga_key, ward_key, population_2025, primary_facilities, power_band_key,
           (primary_facilities = 0) AS ward_without_phc
    FROM dw.fact_ward_coverage
),
lga_access AS (                          -- 2. roll up to LGA
    SELECT lga_key,
           sum(population_2025)                                              AS population,
           count(*)                                                          AS wards,
           count(*) FILTER (WHERE ward_without_phc)                          AS wards_without_phc,
           COALESCE(sum(population_2025) FILTER (WHERE ward_without_phc), 0) AS pop_without_phc,
           sum(primary_facilities)                                           AS primary_facilities
    FROM ward_cov GROUP BY lga_key
),
lga_ready AS (                           -- 3. readiness of operational primary facilities
    SELECT f.lga_key,
           avg(r.readiness_score)                                            AS avg_readiness,
           avg((r.readiness_score < 40)::int) * 100                          AS pct_critical,
           avg((f.power_band_key IN (0,1))::int) * 100                       AS pct_phc_dark
    FROM dw.fact_facility f
    JOIN dw.fact_facility_readiness r USING (facility_key)
    WHERE f.is_primary AND f.is_operational
    GROUP BY f.lga_key
),
joined AS (                              -- 4. add state outcome burden (NDHS 2024)
    SELECT l.lga_key, l.state_key, a.population, a.wards, a.wards_without_phc, a.pop_without_phc,
           a.primary_facilities,
           a.population / NULLIF(a.primary_facilities, 0)                    AS pop_per_phc,
           COALESCE(r.avg_readiness, 0)                                      AS avg_readiness,
           COALESCE(r.pct_critical, 100)                                     AS pct_critical,
           COALESCE(r.pct_phc_dark, 100)                                     AS pct_phc_dark,
           o.skilled_birth_pct, o.u5mr, o.zero_dose_pct
    FROM dw.dim_lga l
    JOIN lga_access a USING (lga_key)
    LEFT JOIN lga_ready r USING (lga_key)
    LEFT JOIN dw.fact_state_outcome o ON o.state_key = l.state_key AND o.ndhs_round = 2024
),
ranked AS (                              -- 5. percentile ranks (0 = best, 1 = worst)
    SELECT j.*,
           percent_rank() OVER (ORDER BY COALESCE(pop_per_phc, 1e9))           AS pr_density,
           percent_rank() OVER (ORDER BY pop_without_phc / NULLIF(population,0)) AS pr_unserved,
           percent_rank() OVER (ORDER BY avg_readiness DESC)                   AS pr_readiness,
           percent_rank() OVER (ORDER BY (100 - skilled_birth_pct))            AS pr_birth_gap,
           percent_rank() OVER (ORDER BY u5mr)                                 AS pr_u5mr
    FROM joined j
)
SELECT r.*,
       round((0.30 * pr_density + 0.20 * pr_unserved + 0.25 * pr_readiness
            + 0.15 * pr_birth_gap + 0.10 * pr_u5mr)::numeric * 100, 1)           AS gap_index,
       rank()  OVER (ORDER BY 0.30*pr_density + 0.20*pr_unserved + 0.25*pr_readiness
                            + 0.15*pr_birth_gap + 0.10*pr_u5mr DESC)             AS national_rank,
       rank()  OVER (PARTITION BY state_key ORDER BY 0.30*pr_density + 0.20*pr_unserved
                            + 0.25*pr_readiness + 0.15*pr_birth_gap + 0.10*pr_u5mr DESC) AS rank_in_state,
       ntile(5) OVER (ORDER BY 0.30*pr_density + 0.20*pr_unserved + 0.25*pr_readiness
                            + 0.15*pr_birth_gap + 0.10*pr_u5mr DESC)             AS gap_quintile  -- 1 = worst fifth
FROM ranked r;
ALTER TABLE dw.lga_gap ADD PRIMARY KEY (lga_key);
