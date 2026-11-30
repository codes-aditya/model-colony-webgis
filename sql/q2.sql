-- 1. Drop any auto-created GiST spatial indexes so the baseline is truly unindexed
DROP INDEX IF EXISTS idx_buildings_utm_geom;
DROP INDEX IF EXISTS buildings_utm_geom_idx;
DROP INDEX IF EXISTS idx_services_utm_geom;
DROP INDEX IF EXISTS services_utm_geom_idx;
ANALYZE buildings_utm;
ANALYZE services_utm;

\echo '=== RUN 1: ST_DWithin WITHOUT GiST INDEX ==='
EXPLAIN ANALYZE
SELECT s.id, s.name, COUNT(b.*) AS bldg_count
FROM services_utm s
LEFT JOIN buildings_utm b ON ST_DWithin(s.geom, b.geom, 500)
GROUP BY s.id, s.name;

-- 2. Create GiST spatial indexes
CREATE INDEX idx_buildings_utm_geom ON buildings_utm USING GIST (geom);
CREATE INDEX idx_services_utm_geom ON services_utm USING GIST (geom);
ANALYZE buildings_utm;
ANALYZE services_utm;

\echo '=== RUN 2: ST_DWithin WITH GiST INDEX ==='
EXPLAIN ANALYZE
SELECT s.id, s.name, COUNT(b.*) AS bldg_count
FROM services_utm s
LEFT JOIN buildings_utm b ON ST_DWithin(s.geom, b.geom, 500)
GROUP BY s.id, s.name;

\echo '=== RUN 3: ST_Distance(a, b) < 500 WITH GiST INDEX PRESENT ==='
EXPLAIN ANALYZE
SELECT s.id, s.name, COUNT(b.*) AS bldg_count
FROM services_utm s
LEFT JOIN buildings_utm b ON ST_Distance(s.geom, b.geom) < 500
GROUP BY s.id, s.name;
