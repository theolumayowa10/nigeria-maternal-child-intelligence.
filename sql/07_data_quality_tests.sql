-- =====================================================================
-- 07  Data-quality tests. Each test returns the number of offending rows.
-- severity 'error' must be 0 for the build to pass; 'warn' is reported.
-- =====================================================================
DROP TABLE IF EXISTS dq.test_result CASCADE;
CREATE TABLE dq.test_result (
    test_id serial, layer text, test_name text, severity text,
    failed_rows bigint, total_rows bigint, status text, run_at timestamptz DEFAULT now()
);

INSERT INTO dq.test_result (layer, test_name, severity, failed_rows, total_rows)
SELECT * FROM (VALUES
 ('stg','facility_uid is unique', 'error',
    (SELECT count(*) - count(DISTINCT facility_uid) FROM stg.facility), (SELECT count(*) FROM stg.facility)),
 ('stg','every facility has a recognised state', 'error',
    (SELECT count(*) FROM stg.facility f WHERE NOT EXISTS (SELECT 1 FROM stg.ndhs_state n WHERE n.state = f.state)),
    (SELECT count(*) FROM stg.facility)),
 ('stg','state names harmonised (no FCT variants left)', 'error',
    (SELECT count(*) FROM stg.facility WHERE state ILIKE '%capital%' OR state ILIKE '%abuja%'), (SELECT count(*) FROM stg.facility)),
 ('stg','facilities without coordinates', 'warn',
    (SELECT count(*) FROM stg.facility WHERE latitude IS NULL), (SELECT count(*) FROM stg.facility)),
 ('stg','coordinates outside Nigeria bounding box', 'warn',
    (SELECT count(*) FROM stg.facility WHERE latitude IS NOT NULL AND NOT has_valid_coords), (SELECT count(*) FROM stg.facility)),
 ('stg','GRID3 point lies outside its own ward', 'warn',
    (SELECT count(*) FROM stg.facility WHERE flag_outside_ward), (SELECT count(*) FROM stg.facility)),
 ('stg','possible duplicate (another point within 50 m)', 'warn',
    (SELECT count(*) FROM stg.facility WHERE flag_cluster_50m), (SELECT count(*) FROM stg.facility)),
 ('stg','functional status not reported', 'warn',
    (SELECT count(*) FROM stg.facility WHERE functional_status = 'Not reported'), (SELECT count(*) FROM stg.facility)),
 ('stg','ward rows repaired (columns shifted in source)', 'warn',
    (SELECT count(*) FROM stg.ward WHERE repaired_shifted_row), (SELECT count(*) FROM stg.ward)),
 ('stg','ward population is present and not negative', 'error',
    (SELECT count(*) FROM stg.ward WHERE population_2025 IS NULL OR population_2025 < 0), (SELECT count(*) FROM stg.ward)),
 ('stg','wards with zero settled population', 'warn',
    (SELECT count(*) FROM stg.ward WHERE population_2025 = 0), (SELECT count(*) FROM stg.ward)),
 ('stg','ward state inferred from its LGA', 'warn',
    (SELECT count(*) FROM raw.ward_ear r JOIN stg.ward w USING (ward_id)
     WHERE NULLIF(btrim(r.state),'') IS NULL AND NOT w.repaired_shifted_row), (SELECT count(*) FROM stg.ward)),
 ('stg','electricity access within 0-100%', 'error',
    (SELECT count(*) FROM stg.ward WHERE ear_pct < 0 OR ear_pct > 100), (SELECT count(*) FROM stg.ward)),
 ('stg','NDHS percentages within 0-100', 'error',
    (SELECT count(*) FROM stg.ndhs_state WHERE least(anc4_pct, skilled_birth_pct, facility_delivery_pct) < 0
        OR greatest(anc4_pct, skilled_birth_pct, facility_delivery_pct, basic_vacc_pct, zero_dose_pct) > 100), 37),
 ('stg','NDHS covers 36 states + FCT', 'error', (SELECT 37 - count(*) FROM stg.ndhs_state), 37),
 ('stg','NDHS zero-dose missing (refresh from DHS API)', 'warn',
    (SELECT count(*) FROM stg.ndhs_state WHERE zero_dose_pct IS NULL), 37),
 ('dw','wards that did not join to an LGA', 'warn',
    (SELECT count(*) FROM stg.ward w WHERE NOT EXISTS (SELECT 1 FROM dw.dim_ward d WHERE d.ward_id = w.ward_id)),
    (SELECT count(*) FROM stg.ward)),
 ('dw','LGA count equals 774', 'error', (SELECT abs(774 - count(*)) FROM dw.dim_lga), 774),
 ('dw','every facility has an LGA key', 'error',
    (SELECT count(*) FROM dw.fact_facility WHERE lga_key IS NULL), (SELECT count(*) FROM dw.fact_facility)),
 ('dw','facility rows preserved from staging', 'error',
    (SELECT abs((SELECT count(*) FROM stg.facility) - (SELECT count(*) FROM dw.fact_facility))), (SELECT count(*) FROM stg.facility)),
 ('dw','population preserved (dim_lga vs ward facts)', 'error',
    (SELECT CASE WHEN abs((SELECT sum(population_2025) FROM dw.dim_lga) - (SELECT sum(population_2025) FROM dw.fact_ward_coverage)) < 1 THEN 0 ELSE 1 END), 1),
 ('dw','readiness score within 0-100', 'error',
    (SELECT count(*) FROM dw.fact_facility_readiness WHERE readiness_score NOT BETWEEN 0 AND 100),
    (SELECT count(*) FROM dw.fact_facility_readiness)),
 ('dw','LGAs with no LGA centroid', 'error', (SELECT count(*) FROM dw.dim_lga WHERE centroid_lat IS NULL), 774),
 ('dw','allocation never exceeds budget', 'error',
    (SELECT count(*) FROM (SELECT scenario, max(budget_naira) b, sum(unit_cost) s FROM dw.allocation
                           WHERE is_funded GROUP BY scenario) x WHERE s > b), 3)
) t(layer, test_name, severity, failed_rows, total_rows);

UPDATE dq.test_result
SET status = CASE WHEN failed_rows = 0 THEN 'PASS' WHEN severity = 'warn' THEN 'WARN' ELSE 'FAIL' END;

SELECT layer, test_name, severity, failed_rows, total_rows,
       round(100.0 * failed_rows / NULLIF(total_rows,0), 1) AS pct, status
FROM dq.test_result ORDER BY test_id;
