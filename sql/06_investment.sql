-- =====================================================================
-- 06  Investment prioritisation: where does a budget reach the most people?
-- Unit cost anchor: BHCPF grant for a high-volume PHC, ₦800k per quarter = ₦3.2m a year
-- (Federal Government / NPHCDA, April 2025). Budgets: ₦0.5bn, ₦1bn, ₦2bn.
-- Candidates: public, operational primary facilities scoring below 60 (Low or Critical).
-- Greedy allocation: fund the highest-priority facilities until the budget runs out
-- (running total with SUM() OVER).
-- =====================================================================
CREATE TABLE dw.budget_scenario (scenario text PRIMARY KEY, budget_naira numeric, sort_order int);
INSERT INTO dw.budget_scenario VALUES ('₦0.5bn', 5e8, 1), ('₦1bn', 1e9, 2), ('₦2bn', 2e9, 3);

CREATE TABLE dw.facility_priority AS
WITH unit AS (
    SELECT naira_per_year AS unit_cost FROM stg.cost_reference WHERE item ILIKE '%high-volume%'
),
candidates AS (
    SELECT f.facility_key, f.lga_key, f.state_key, f.ward_key, r.readiness_score,
           -- people this facility serves: its ward's population shared across the ward's PHCs
           w.population_2025 / NULLIF(c.primary_facilities, 0)       AS catchment_pop,
           g.gap_index
    FROM dw.fact_facility f
    JOIN dw.fact_facility_readiness r USING (facility_key)
    JOIN dw.dim_ownership o           ON o.ownership_key = f.ownership_key
    JOIN dw.dim_ward w                ON w.ward_key = f.ward_key
    JOIN dw.fact_ward_coverage c      ON c.ward_key = f.ward_key
    JOIN dw.lga_gap g                 ON g.lga_key = f.lga_key
    WHERE f.is_primary AND f.is_operational AND o.bhcpf_eligible AND r.readiness_score < 60
)
SELECT c.*,
       u.unit_cost,
       -- priority: LGA need (60%), facility weakness (25%), people served (15%)
       round((0.60 * gap_index / 100
            + 0.25 * (1 - readiness_score / 100.0)
            + 0.15 * percent_rank() OVER (ORDER BY catchment_pop))::numeric, 4) AS priority_score
FROM candidates c CROSS JOIN unit u;

CREATE TABLE dw.allocation AS
WITH ordered AS (
    SELECT p.*,
           row_number() OVER (ORDER BY priority_score DESC, catchment_pop DESC, facility_key) AS priority_rank,
           sum(unit_cost) OVER (ORDER BY priority_score DESC, catchment_pop DESC, facility_key
                                ROWS UNBOUNDED PRECEDING)                                    AS cumulative_cost
    FROM dw.facility_priority p
)
SELECT b.scenario, b.budget_naira, o.*,
       (o.cumulative_cost <= b.budget_naira) AS is_funded
FROM ordered o CROSS JOIN dw.budget_scenario b;
CREATE INDEX ON dw.allocation (scenario, is_funded);
