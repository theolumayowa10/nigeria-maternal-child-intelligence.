-- =====================================================================
-- 04  Star schema (dw)
-- Grain:  dw.fact_facility      one row per GRID3 facility
--         dw.fact_ward_coverage one row per ward (population, PHC access)
--         dw.fact_state_outcome one row per state per NDHS round
-- =====================================================================

-- ---------- Dimensions ----------
CREATE TABLE dw.dim_state (
    state_key   smallserial PRIMARY KEY,
    state       text UNIQUE NOT NULL,
    zone        text NOT NULL
);
INSERT INTO dw.dim_state (state, zone)
SELECT state, zone FROM stg.ndhs_state ORDER BY zone, state;

CREATE TABLE dw.dim_lga (
    lga_key         serial PRIMARY KEY,
    state_key       smallint NOT NULL REFERENCES dw.dim_state,
    lga             text NOT NULL,
    lga_label       text NOT NULL,          -- "Lga, State" for unambiguous visuals
    ward_count      int,
    population_2025 numeric,
    centroid_lat    numeric(9,6),
    centroid_lon    numeric(9,6),
    UNIQUE (state_key, lga)
);
INSERT INTO dw.dim_lga (state_key, lga, lga_label, ward_count, population_2025)
SELECT s.state_key, w.lga, w.lga || ', ' || w.state, count(*), sum(w.population_2025)
FROM stg.ward w JOIN dw.dim_state s USING (state)
GROUP BY s.state_key, w.lga, w.state;

-- LGA centroid = median of verified facility points (robust to mis-geocoded outliers)
WITH pts AS (
    SELECT l.lga_key, f.latitude, f.longitude
    FROM stg.facility f
    JOIN dw.dim_state s ON s.state = f.state
    JOIN dw.dim_lga  l ON l.state_key = s.state_key AND l.lga = f.lga
    WHERE f.has_valid_coords AND NOT f.flag_outside_ward
)
UPDATE dw.dim_lga d
SET centroid_lat = c.lat, centroid_lon = c.lon
FROM (
    SELECT lga_key,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY latitude)  AS lat,
           percentile_cont(0.5) WITHIN GROUP (ORDER BY longitude) AS lon
    FROM pts GROUP BY lga_key
) c
WHERE d.lga_key = c.lga_key;

CREATE TABLE dw.dim_power_band (
    power_band_key smallint PRIMARY KEY,
    power_band     text NOT NULL,
    ear_min        numeric, ear_max numeric,
    readiness_pts  smallint NOT NULL
);
INSERT INTO dw.dim_power_band VALUES
 (1,'0-10% (dark)',      0, 10,  0),
 (2,'10-25%',           10, 25,  6),
 (3,'25-50%',           25, 50, 12),
 (4,'50-75%',           50, 75, 19),
 (5,'75-100% (lit)',    75, 100.0001, 25),
 (0,'No reading',     NULL, NULL, 0);

CREATE TABLE dw.dim_ward (
    ward_key        serial PRIMARY KEY,
    ward_id         text UNIQUE NOT NULL,
    ward_name       text,
    lga_key         int NOT NULL REFERENCES dw.dim_lga,
    population_2025 numeric,
    ear_pct         numeric,
    power_band_key  smallint REFERENCES dw.dim_power_band
);
INSERT INTO dw.dim_ward (ward_id, ward_name, lga_key, population_2025, ear_pct, power_band_key)
SELECT w.ward_id, w.ward_name, l.lga_key, w.population_2025, w.ear_pct,
       COALESCE((SELECT b.power_band_key FROM dw.dim_power_band b
                 WHERE w.ear_pct >= b.ear_min AND w.ear_pct < b.ear_max), 0)
FROM stg.ward w
JOIN dw.dim_state s ON s.state = w.state
JOIN dw.dim_lga  l ON l.state_key = s.state_key AND l.lga = w.lga;

CREATE TABLE dw.dim_facility_type AS
SELECT row_number() OVER (ORDER BY care_level, facility_type)::int AS facility_type_key,
       care_level, facility_type,
       CASE
         WHEN facility_type ~* 'primary health cent|health cent|comprehensive|maternity|hospital|medical cent'
              THEN 'Full MNCH package'
         WHEN facility_type ~* 'clinic' THEN 'Clinic services'
         WHEN facility_type ~* 'health post|dispensary' THEN 'Basic outreach'
         ELSE 'Unclassified'
       END AS service_scope
FROM (SELECT DISTINCT care_level, facility_type FROM stg.facility) d;
ALTER TABLE dw.dim_facility_type ADD PRIMARY KEY (facility_type_key);

CREATE TABLE dw.dim_ownership AS
SELECT row_number() OVER (ORDER BY ownership, ownership_type)::int AS ownership_key,
       ownership, ownership_type,
       (ownership = 'Public') AS bhcpf_eligible
FROM (SELECT DISTINCT ownership, ownership_type FROM stg.facility) d;
ALTER TABLE dw.dim_ownership ADD PRIMARY KEY (ownership_key);

-- ---------- Facts ----------
CREATE TABLE dw.fact_facility (
    facility_key      serial PRIMARY KEY,
    facility_uid      text UNIQUE NOT NULL,
    grid3_id          text,
    facility_name     text,
    state_key         smallint REFERENCES dw.dim_state,
    lga_key           int REFERENCES dw.dim_lga,
    ward_key          int REFERENCES dw.dim_ward,
    facility_type_key int REFERENCES dw.dim_facility_type,
    ownership_key     int REFERENCES dw.dim_ownership,
    power_band_key    smallint REFERENCES dw.dim_power_band,
    functional_status text,
    settlement_type   text,
    latitude          numeric(9,6),
    longitude         numeric(9,6),
    is_primary        boolean,
    is_operational    boolean,     -- not recorded as closed / non-functional
    is_locatable      boolean,     -- valid point, inside its ward, not a 50 m duplicate cluster
    geo_match_method  text         -- 'ward id' | 'lga name' | 'unmatched'
);

INSERT INTO dw.fact_facility (facility_uid, grid3_id, facility_name, state_key, lga_key, ward_key,
    facility_type_key, ownership_key, power_band_key, functional_status, settlement_type,
    latitude, longitude, is_primary, is_operational, is_locatable, geo_match_method)
SELECT f.facility_uid, f.grid3_id, f.facility_name,
       s.state_key,
       COALESCE(w.lga_key, l.lga_key),
       w.ward_key,
       ft.facility_type_key, o.ownership_key,
       COALESCE(w.power_band_key, 0),
       f.functional_status, f.settlement_type,
       f.latitude, f.longitude,
       f.is_primary,
       NOT f.is_closed_or_nonfunctional,
       COALESCE(f.has_valid_coords AND NOT f.flag_outside_ward AND NOT f.flag_cluster_50m, false),
       CASE WHEN w.ward_key IS NOT NULL THEN 'ward id'
            WHEN l.lga_key  IS NOT NULL THEN 'lga name'
            ELSE 'unmatched' END
FROM stg.facility f
LEFT JOIN dw.dim_state s   ON s.state = f.state
LEFT JOIN dw.dim_ward  w   ON w.ward_id = f.ward_id
LEFT JOIN dw.dim_lga   l   ON l.state_key = s.state_key AND l.lga = f.lga
LEFT JOIN dw.dim_facility_type ft ON ft.care_level = f.care_level AND ft.facility_type = f.facility_type
LEFT JOIN dw.dim_ownership o      ON o.ownership = f.ownership AND o.ownership_type = f.ownership_type;

CREATE INDEX ON dw.fact_facility (lga_key);
CREATE INDEX ON dw.fact_facility (ward_key);

-- Ward coverage: does every ward have an operational primary facility? (NPHCDA "one PHC per ward")
CREATE TABLE dw.fact_ward_coverage AS
SELECT
    w.ward_key, w.lga_key, w.population_2025, w.power_band_key,
    count(f.facility_key) FILTER (WHERE f.is_primary AND f.is_operational)         AS primary_facilities,
    count(f.facility_key) FILTER (WHERE f.is_primary AND f.is_operational
                                   AND o.ownership = 'Public')                      AS public_primary_facilities,
    count(f.facility_key) FILTER (WHERE f.is_operational)                          AS all_facilities
FROM dw.dim_ward w
LEFT JOIN dw.fact_facility f ON f.ward_key = w.ward_key
LEFT JOIN dw.dim_ownership o ON o.ownership_key = f.ownership_key
GROUP BY w.ward_key, w.lga_key, w.population_2025, w.power_band_key;
ALTER TABLE dw.fact_ward_coverage ADD PRIMARY KEY (ward_key);

CREATE TABLE dw.fact_state_outcome AS
SELECT s.state_key, 2024::smallint AS ndhs_round,
       n.anc4_pct, n.skilled_birth_pct, n.facility_delivery_pct,
       n.u5mr, n.nmr, n.imr, n.basic_vacc_pct, n.zero_dose_pct
FROM stg.ndhs_state n JOIN dw.dim_state s USING (state);
ALTER TABLE dw.fact_state_outcome ADD PRIMARY KEY (state_key, ndhs_round);
