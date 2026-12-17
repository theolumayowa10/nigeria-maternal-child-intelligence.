-- 02  Load raw CSVs (client-side \copy, so no server file access is needed)
\copy raw.grid3_facility  FROM 'data/raw/grid3_health_facilities_v4.csv' WITH (FORMAT csv, HEADER true)
\copy raw.ward_ear        FROM 'data/raw/ward_population_ear_2025.csv'   WITH (FORMAT csv, HEADER true)
\copy raw.ndhs_state      FROM 'data/raw/ndhs_2024_state.csv'            WITH (FORMAT csv, HEADER true)
\copy raw.ndhs_national   FROM 'data/raw/ndhs_2024_national.csv'         WITH (FORMAT csv, HEADER true)
\copy raw.cost_reference  FROM 'data/raw/bhcpf_cost_reference.csv'       WITH (FORMAT csv, HEADER true)

SELECT 'raw.grid3_facility' AS table_name, count(*) AS row_count FROM raw.grid3_facility
UNION ALL SELECT 'raw.ward_ear', count(*) FROM raw.ward_ear
UNION ALL SELECT 'raw.ndhs_state', count(*) FROM raw.ndhs_state
UNION ALL SELECT 'raw.cost_reference', count(*) FROM raw.cost_reference;
