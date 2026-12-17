-- =====================================================================
-- 10  Analytics layer: the evidence behind the recommendations.
--   A  dw.state_panel            37 states: outcomes 2013 -> 2024 + current PHC supply
--   B  dw.association            does PHC supply track outcomes? r, 95% CI, p, slope,
--                                and partial r after controlling for North/South
--   C  dw.access_lorenz          how unequally are PHCs spread? Lorenz curve + Gini
--   D  dw.lga_rank_uncertainty   Monte Carlo: are the priority LGAs robust to the weights?
--   E  dw.strategy_comparison    does the allocation rule matter? 4 rules x 3 budgets
--   F  dw.lga_action             what should each priority LGA get? action archetypes
-- Everything is computed from observed data. Nothing here is modelled or simulated
-- except D, which perturbs our own index weights to test the ranking (a sensitivity test).
-- =====================================================================

DROP TABLE IF EXISTS dw.state_panel, dw.association, dw.access_lorenz, dw.access_inequality,
     dw.mc_draw_rank, dw.lga_rank_uncertainty, dw.mc_summary, dw.strategy_allocation,
     dw.strategy_comparison, dw.lga_action CASCADE;

-- ---------------------------------------------------------------------
-- A. State panel
-- ---------------------------------------------------------------------
CREATE TABLE dw.state_panel AS
WITH supply AS (               -- current PHC supply per state (GRID3 + 2025 ward population)
    SELECT state_key,
           sum(population)                                              AS population,
           sum(population) / NULLIF(sum(primary_facilities), 0)          AS pop_per_phc,
           sum(avg_readiness * primary_facilities) / NULLIF(sum(primary_facilities), 0) AS avg_readiness,
           sum(pct_phc_dark * primary_facilities) / NULLIF(sum(primary_facilities), 0)  AS pct_phc_dark,
           100 * sum(pop_without_phc) / NULLIF(sum(population), 0)       AS pct_pop_unserved
    FROM dw.lga_gap GROUP BY state_key
), o AS (
    SELECT state_key AS o_state_key,
           max(skilled_birth_pct) FILTER (WHERE ndhs_round = 2013) AS sba_2013,
           max(skilled_birth_pct) FILTER (WHERE ndhs_round = 2018) AS sba_2018,
           max(skilled_birth_pct) FILTER (WHERE ndhs_round = 2024) AS sba_2024,
           max(zero_dose_pct)     FILTER (WHERE ndhs_round = 2013) AS zd_2013,
           max(zero_dose_pct)     FILTER (WHERE ndhs_round = 2024) AS zd_2024,
           max(basic_vacc_pct)    FILTER (WHERE ndhs_round = 2013) AS vac_2013,
           max(basic_vacc_pct)    FILTER (WHERE ndhs_round = 2024) AS vac_2024,
           max(anc4_pct)          FILTER (WHERE ndhs_round = 2024) AS anc4_2024,
           max(facility_delivery_pct) FILTER (WHERE ndhs_round = 2024) AS fd_2024,
           max(u5mr_10yr)         FILTER (WHERE ndhs_round = 2013) AS u5mr_2013,
           max(u5mr_10yr)         FILTER (WHERE ndhs_round = 2024) AS u5mr_2024
    FROM dw.fact_state_outcome_round GROUP BY state_key
)
SELECT s.state_key, s.state, s.zone, (s.zone LIKE 'North%')::int AS is_north,
       sp.population, round(sp.pop_per_phc) AS pop_per_phc, round(sp.avg_readiness, 1) AS avg_readiness,
       round(sp.pct_phc_dark, 1) AS pct_phc_dark, round(sp.pct_pop_unserved, 2) AS pct_pop_unserved,
       o.*,
       o.sba_2024 - o.sba_2013   AS sba_change,
       o.zd_2024  - o.zd_2013    AS zd_change,
       o.u5mr_2024 - o.u5mr_2013 AS u5mr_change,
       -- state DHS estimates carry several points of sampling error (CIs are not in the API),
       -- so only moves larger than 10 points are called a change
       CASE WHEN o.sba_2024 - o.sba_2013 <= -10 THEN 'Clear decline'
            WHEN o.sba_2024 - o.sba_2013 <   10 THEN 'No clear change'
            ELSE 'Clear gain' END AS sba_trend,
       rank() OVER (ORDER BY o.sba_2024 - o.sba_2013) AS sba_change_rank   -- 1 = worst change
FROM dw.dim_state s JOIN supply sp USING (state_key) JOIN o ON o.o_state_key = s.state_key;
ALTER TABLE dw.state_panel DROP COLUMN o_state_key;
ALTER TABLE dw.state_panel ADD PRIMARY KEY (state_key);

-- ---------------------------------------------------------------------
-- B. Associations across the 37 states (cross-sectional, ecological)
--    r with a Fisher-z 95% CI and two-sided p; OLS slope; partial r given is_north.
-- ---------------------------------------------------------------------
CREATE TABLE dw.association AS
WITH long AS (
    SELECT p.state_key, p.is_north, o.outcome, o.y, d.driver, d.x
    FROM dw.state_panel p
    CROSS JOIN LATERAL (VALUES ('Skilled birth %', p.sba_2024), ('Zero-dose %', p.zd_2024),
                               ('Basic vaccination %', p.vac_2024), ('Under-5 mortality', p.u5mr_2024)) o(outcome, y)
    CROSS JOIN LATERAL (VALUES ('People per PHC (000s)', p.pop_per_phc / 1000.0),
                               ('Avg PHC readiness', p.avg_readiness),
                               ('PHCs in dark wards %', p.pct_phc_dark),
                               ('People without a PHC %', p.pct_pop_unserved)) d(driver, x)
    WHERE o.y IS NOT NULL AND d.x IS NOT NULL
), stats AS (
    SELECT outcome, driver, count(*) AS n,
           corr(y, x) AS r_xy, corr(x, is_north) AS r_xz, corr(y, is_north) AS r_yz,
           regr_slope(y, x) AS slope, regr_intercept(y, x) AS intercept, regr_r2(y, x) AS r2
    FROM long GROUP BY outcome, driver
), z AS (
    SELECT s.*,
           (r_xy - r_xz * r_yz) / sqrt((1 - r_xz ^ 2) * (1 - r_yz ^ 2)) AS r_partial,
           atanh(r_xy) AS fz, 1 / sqrt(n - 3) AS se
    FROM stats s
)
SELECT outcome, driver, n,
       round(r_xy::numeric, 3)                          AS r,
       round(tanh(fz - 1.96 * se)::numeric, 3)          AS r_ci_low,
       round(tanh(fz + 1.96 * se)::numeric, 3)          AS r_ci_high,
       round(erfc(abs(fz) / se / sqrt(2))::numeric, 4)  AS p_value,
       round(r2::numeric, 3)                            AS r2,
       round(slope::numeric, 3)                         AS slope,
       round(intercept::numeric, 2)                     AS intercept,
       round(r_partial::numeric, 3)                     AS r_partial_north,
       round(erfc(abs(atanh(r_partial)) * sqrt(n - 4) / sqrt(2))::numeric, 4) AS p_partial,
       CASE WHEN erfc(abs(fz) / se / sqrt(2)) < 0.05 THEN 'Significant (p<0.05)' ELSE 'Not significant' END AS verdict
FROM z;

-- ---------------------------------------------------------------------
-- C. Access inequality: LGAs ordered from fewest PHCs per person to most.
--    Lorenz point k = (cumulative population share, cumulative PHC share).
--    Gini = 1 - sum((X_k - X_{k-1}) * (Y_k + Y_{k-1})).
-- ---------------------------------------------------------------------
CREATE TABLE dw.access_lorenz AS
WITH o AS (
    SELECT lga_key, population, primary_facilities,
           row_number() OVER (ORDER BY primary_facilities / NULLIF(population, 0) NULLS FIRST, lga_key) AS k
    FROM dw.lga_gap WHERE population > 0
), c AS (
    SELECT o.*,
           sum(population)         OVER (ORDER BY k) / sum(population)         OVER () AS cum_pop,
           sum(primary_facilities) OVER (ORDER BY k) / sum(primary_facilities) OVER () AS cum_phc
    FROM o
)
SELECT k, lga_key, round(cum_pop, 5) AS cum_pop_share, round(cum_phc, 5) AS cum_phc_share,
       coalesce(lag(cum_pop) OVER (ORDER BY k), 0) AS prev_pop, coalesce(lag(cum_phc) OVER (ORDER BY k), 0) AS prev_phc
FROM c;

CREATE TABLE dw.access_inequality AS
SELECT round(1 - sum((cum_pop_share - prev_pop) * (cum_phc_share + prev_phc)), 3) AS gini_phc_access,
       -- share of PHCs held by the worst-served 20% / 50% of people
       round(100 * max(cum_phc_share) FILTER (WHERE cum_pop_share <= 0.20), 1) AS phc_share_worst20_pop,
       round(100 * max(cum_phc_share) FILTER (WHERE cum_pop_share <= 0.50), 1) AS phc_share_worst50_pop
FROM dw.access_lorenz;

-- ---------------------------------------------------------------------
-- D. Monte Carlo sensitivity of the LGA gap ranking (1,000 draws)
--    Each draw multiplies every base weight by a log-normal factor (sigma 0.5)
--    and renormalises to 1, then re-ranks all 774 LGAs.
-- ---------------------------------------------------------------------
SELECT setseed(0.2024);
CREATE TEMP TABLE mc_weights AS
WITH g AS (
    SELECT d, c, base,
           sqrt(-2 * ln(1 - random())) * cos(2 * pi() * random()) AS z      -- Box-Muller N(0,1)
    FROM generate_series(1, 1000) d
    CROSS JOIN (VALUES (1, 0.30), (2, 0.20), (3, 0.25), (4, 0.15), (5, 0.10)) b(c, base)
), w AS (
    SELECT d, c, base * exp(0.5 * z) AS w FROM g
)
SELECT d,
       max(w) FILTER (WHERE c = 1) / sum(w) AS w_density,
       max(w) FILTER (WHERE c = 2) / sum(w) AS w_unserved,
       max(w) FILTER (WHERE c = 3) / sum(w) AS w_readiness,
       max(w) FILTER (WHERE c = 4) / sum(w) AS w_birth,
       max(w) FILTER (WHERE c = 5) / sum(w) AS w_u5mr
FROM w GROUP BY d;

CREATE TABLE dw.mc_draw_rank AS
SELECT m.d, g.lga_key, g.national_rank AS base_rank,
       rank() OVER (PARTITION BY m.d ORDER BY
            m.w_density * g.pr_density + m.w_unserved * g.pr_unserved + m.w_readiness * g.pr_readiness
          + m.w_birth * g.pr_birth_gap + m.w_u5mr * g.pr_u5mr DESC) AS draw_rank
FROM mc_weights m CROSS JOIN dw.lga_gap g;

CREATE TABLE dw.lga_rank_uncertainty AS
SELECT lga_key, min(base_rank) AS base_rank,
       percentile_cont(0.5)  WITHIN GROUP (ORDER BY draw_rank) AS median_rank,
       percentile_cont(0.05) WITHIN GROUP (ORDER BY draw_rank) AS rank_p05,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY draw_rank) AS rank_p95,
       round(100 * avg((draw_rank <= 50)::int), 1)  AS pct_draws_top50,
       round(100 * avg((draw_rank <= 155)::int), 1) AS pct_draws_worst_fifth,
       CASE WHEN avg((draw_rank <= 155)::int) >= 0.9 THEN 'Robust priority'
            WHEN avg((draw_rank <= 155)::int) >= 0.5 THEN 'Likely priority'
            WHEN avg((draw_rank <= 155)::int) >  0   THEN 'Borderline'
            ELSE 'Not priority' END AS robustness
FROM dw.mc_draw_rank GROUP BY lga_key;
ALTER TABLE dw.lga_rank_uncertainty ADD PRIMARY KEY (lga_key);

CREATE TABLE dw.mc_summary AS
WITH per_draw AS (
    SELECT d, corr(base_rank, draw_rank) AS spearman,                    -- ranks in, so Pearson = Spearman
           avg(((base_rank <= 155) = (draw_rank <= 155))::int) AS agree_fifth
    FROM dw.mc_draw_rank GROUP BY d
)
SELECT count(*) AS draws,
       round(percentile_cont(0.5)  WITHIN GROUP (ORDER BY spearman)::numeric, 3) AS median_spearman,
       round(percentile_cont(0.05) WITHIN GROUP (ORDER BY spearman)::numeric, 3) AS p05_spearman,
       round(100 * avg(agree_fifth)::numeric, 1)                                AS pct_lgas_same_fifth,
       (SELECT count(*) FROM dw.lga_rank_uncertainty WHERE robustness = 'Robust priority') AS robust_priority_lgas
FROM per_draw;
DROP TABLE dw.mc_draw_rank;           -- 774k rows; the summaries above are what we keep

-- ---------------------------------------------------------------------
-- E. Does the allocation rule matter? Same candidates, same ₦3.2m unit cost.
--    need      : current rule (LGA need 60% / facility weakness 25% / reach 15%)
--    reach     : most people per naira first (pure efficiency)
--    pop_share : each state gets budget x its population share, need order inside it
--    equal     : each state gets budget / 37, need order inside it
-- ---------------------------------------------------------------------
CREATE TABLE dw.strategy_allocation AS
WITH c AS (
    SELECT p.*, s.state_pop_share
    FROM dw.facility_priority p
    JOIN (SELECT state_key, population / sum(population) OVER () AS state_pop_share FROM dw.state_panel) s USING (state_key)
), b AS (SELECT scenario, budget_naira FROM dw.budget_scenario),
need AS (
    SELECT b.scenario, 'Need-ranked (chosen)'::text AS strategy, c.facility_key, c.lga_key, c.state_key, c.catchment_pop,
           sum(unit_cost) OVER (PARTITION BY b.scenario ORDER BY priority_score DESC, catchment_pop DESC, facility_key) <= b.budget_naira AS funded
    FROM c CROSS JOIN b
), reach AS (
    SELECT b.scenario, 'Reach-maximising' AS strategy, c.facility_key, c.lga_key, c.state_key, c.catchment_pop,
           sum(unit_cost) OVER (PARTITION BY b.scenario ORDER BY catchment_pop DESC, facility_key) <= b.budget_naira AS funded
    FROM c CROSS JOIN b
), popshare AS (
    SELECT b.scenario, 'Population share by state' AS strategy, c.facility_key, c.lga_key, c.state_key, c.catchment_pop,
           sum(unit_cost) OVER (PARTITION BY b.scenario, c.state_key ORDER BY priority_score DESC, facility_key)
             <= b.budget_naira * c.state_pop_share AS funded
    FROM c CROSS JOIN b
), equal AS (
    SELECT b.scenario, 'Equal split by state' AS strategy, c.facility_key, c.lga_key, c.state_key, c.catchment_pop,
           sum(unit_cost) OVER (PARTITION BY b.scenario, c.state_key ORDER BY priority_score DESC, facility_key)
             <= b.budget_naira / 37 AS funded
    FROM c CROSS JOIN b
)
SELECT * FROM need WHERE funded UNION ALL SELECT * FROM reach WHERE funded
UNION ALL SELECT * FROM popshare WHERE funded UNION ALL SELECT * FROM equal WHERE funded;

CREATE TABLE dw.strategy_comparison AS
SELECT a.scenario, a.strategy, count(*) AS phcs_funded,
       round(sum(a.catchment_pop)) AS people_reached,
       round(100.0 * sum(a.catchment_pop) FILTER (WHERE g.gap_quintile = 1) / sum(a.catchment_pop), 1) AS pct_reach_worst_fifth,
       round(100.0 * sum(a.catchment_pop) FILTER (WHERE u.robustness = 'Robust priority') / sum(a.catchment_pop), 1) AS pct_reach_robust_priority,
       round(sum(a.catchment_pop * g.gap_index) / sum(a.catchment_pop), 1) AS reach_weighted_gap_index,
       round(sum(a.catchment_pop * p.zd_2024) / NULLIF(sum(a.catchment_pop) FILTER (WHERE p.zd_2024 IS NOT NULL), 0), 1) AS reach_weighted_zero_dose,
       count(DISTINCT a.lga_key) AS lgas, count(DISTINCT a.state_key) AS states
FROM dw.strategy_allocation a
JOIN dw.lga_gap g USING (lga_key)
JOIN dw.lga_rank_uncertainty u USING (lga_key)
JOIN dw.state_panel p ON p.state_key = a.state_key
GROUP BY a.scenario, a.strategy;

-- ---------------------------------------------------------------------
-- F. Action archetypes: what kind of fix each LGA needs (transparent rules).
--    Thresholds are stated, not tuned: coverage = >10,000 people per PHC or >10% of
--    people in wards with no PHC; power = >=60% of PHCs in dark wards; readiness =
--    average score <55 or >=10% critical PHCs; demand = supply adequate but the state's
--    skilled-birth rate <35%. Primary action = the flag with the worst percentile.
-- ---------------------------------------------------------------------
CREATE TABLE dw.lga_action AS
WITH f AS (
    SELECT g.*, u.median_rank, u.rank_p05, u.rank_p95, u.pct_draws_worst_fifth, u.robustness,
           (g.pop_per_phc > 10000 OR g.pop_without_phc > 0.10 * g.population)  AS flag_coverage,
           (g.pct_phc_dark >= 60)                                             AS flag_power,
           (g.avg_readiness < 55 OR g.pct_critical >= 10)                     AS flag_readiness,
           p.zd_2024
    FROM dw.lga_gap g JOIN dw.lga_rank_uncertainty u USING (lga_key)
    JOIN dw.state_panel p USING (state_key)
)
SELECT f.lga_key, f.state_key, f.population, f.pop_per_phc, f.avg_readiness, f.pct_phc_dark, f.pct_critical,
       f.pop_without_phc, f.skilled_birth_pct, f.zd_2024 AS zero_dose_pct, f.u5mr, f.gap_index, f.national_rank,
       f.gap_quintile, f.median_rank, f.rank_p05, f.rank_p95, f.pct_draws_worst_fifth, f.robustness,
       f.flag_coverage, f.flag_power, f.flag_readiness,
       (NOT (f.flag_coverage OR f.flag_power OR f.flag_readiness) AND f.skilled_birth_pct < 35) AS flag_demand,
       CASE
         WHEN NOT (f.flag_coverage OR f.flag_power OR f.flag_readiness)
              THEN CASE WHEN f.skilled_birth_pct < 35 THEN 'Demand-side outreach' ELSE 'Maintain' END
         ELSE (SELECT a FROM (VALUES ('Extend coverage',  CASE WHEN f.flag_coverage  THEN greatest(f.pr_density, f.pr_unserved) END),
                                     ('Power the PHCs',   CASE WHEN f.flag_power     THEN f.pct_phc_dark / 100 END),
                                     ('Upgrade readiness',CASE WHEN f.flag_readiness THEN f.pr_readiness END)) v(a, s)
               WHERE s IS NOT NULL ORDER BY s DESC LIMIT 1)
       END AS primary_action,
       (f.flag_coverage::int + f.flag_power::int + f.flag_readiness::int) AS gap_count
FROM f;
ALTER TABLE dw.lga_action ADD PRIMARY KEY (lga_key);

-- ---------------------------------------------------------------------
-- marts
-- ---------------------------------------------------------------------
CREATE OR REPLACE VIEW mart.state_panel        AS SELECT * FROM dw.state_panel;
CREATE OR REPLACE VIEW mart.association        AS SELECT * FROM dw.association;
CREATE OR REPLACE VIEW mart.access_lorenz      AS SELECT k, lga_key, cum_pop_share, cum_phc_share FROM dw.access_lorenz;
CREATE OR REPLACE VIEW mart.access_inequality  AS SELECT * FROM dw.access_inequality;
CREATE OR REPLACE VIEW mart.lga_rank_uncertainty AS SELECT * FROM dw.lga_rank_uncertainty;
CREATE OR REPLACE VIEW mart.mc_summary         AS SELECT * FROM dw.mc_summary;
CREATE OR REPLACE VIEW mart.strategy_comparison AS SELECT * FROM dw.strategy_comparison;
CREATE OR REPLACE VIEW mart.lga_action         AS SELECT * FROM dw.lga_action;
CREATE OR REPLACE VIEW mart.priority_action_list AS
SELECT a.national_rank, l.lga_label AS lga, s.state, s.zone, a.primary_action,
       round(a.population) AS population, round(a.pop_per_phc) AS pop_per_phc,
       round(a.avg_readiness, 1) AS avg_readiness, round(a.pct_phc_dark, 1) AS pct_phc_dark,
       round(a.pop_without_phc) AS pop_without_phc, a.skilled_birth_pct, a.zero_dose_pct,
       a.gap_index, a.rank_p05, a.median_rank, a.rank_p95, a.pct_draws_worst_fifth, a.robustness,
       EXISTS (SELECT 1 FROM dw.allocation x WHERE x.lga_key = a.lga_key AND x.scenario = '₦1bn' AND x.is_funded) AS funded_at_1bn
FROM dw.lga_action a JOIN dw.dim_lga l USING (lga_key) JOIN dw.dim_state s ON s.state_key = a.state_key
WHERE a.gap_quintile = 1
ORDER BY a.median_rank;

-- ---------------------------------------------------------------------
-- tests
-- ---------------------------------------------------------------------
INSERT INTO dq.test_result (layer, test_name, severity, failed_rows, total_rows)
SELECT * FROM (VALUES
 ('analytics','state panel has 37 states', 'error', (SELECT 37 - count(*) FROM dw.state_panel), 37),
 ('analytics','correlations within [-1, 1] and CI brackets r', 'error',
    (SELECT count(*) FROM dw.association WHERE NOT (r BETWEEN r_ci_low AND r_ci_high) OR abs(r) > 1),
    (SELECT count(*) FROM dw.association)),
 ('analytics','Lorenz curve ends at (1, 1)', 'error',
    (SELECT count(*) FROM dw.access_lorenz WHERE k = (SELECT max(k) FROM dw.access_lorenz)
       AND (abs(cum_pop_share - 1) > 1e-4 OR abs(cum_phc_share - 1) > 1e-4)), 1),
 ('analytics','Gini within [0, 1]', 'error', (SELECT count(*) FROM dw.access_inequality WHERE gini_phc_access NOT BETWEEN 0 AND 1), 1),
 ('analytics','Monte Carlo: every LGA has a rank interval', 'error', (SELECT 774 - count(*) FROM dw.lga_rank_uncertainty), 774),
 ('analytics','strategies never exceed budget', 'error',
    (SELECT count(*) FROM (SELECT a.scenario, a.strategy, count(*) * 3.2e6 AS spent, max(b.budget_naira) AS budget
       FROM dw.strategy_allocation a JOIN dw.budget_scenario b USING (scenario) GROUP BY 1, 2) x WHERE spent > budget), 12),
 ('analytics','need-ranked strategy reproduces dw.allocation', 'error',
    (SELECT abs((SELECT count(*) FROM dw.strategy_allocation WHERE strategy = 'Need-ranked (chosen)')
              - (SELECT count(*) FROM dw.allocation WHERE is_funded))), 3),
 ('analytics','every LGA has an action', 'error', (SELECT count(*) FROM dw.lga_action WHERE primary_action IS NULL), 774)
) t(layer, test_name, severity, failed_rows, total_rows);
UPDATE dq.test_result SET status = CASE WHEN failed_rows = 0 THEN 'PASS' WHEN severity = 'warn' THEN 'WARN' ELSE 'FAIL' END
WHERE status IS NULL;
SELECT test_name, failed_rows, status FROM dq.test_result WHERE layer = 'analytics' ORDER BY test_id;
