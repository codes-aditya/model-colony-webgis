\echo '=== 1. SHARE OF SERVICES WITH NO NAME ==='
SELECT
  COUNT(*) AS total_services,
  COUNT(*) FILTER (WHERE name IS NULL OR TRIM(name) = '') AS unnamed_count,
  ROUND(100.0 * COUNT(*) FILTER (WHERE name IS NULL OR TRIM(name) = '') / COUNT(*), 2) AS unnamed_pct
FROM services_utm;

\echo '=== 2. PAIRS WITHIN 25 METRES OF EACH OTHER ==='
SELECT
  a.id AS id_1, a.name AS name_1,
  b.id AS id_2, b.name AS name_2,
  ROUND(ST_Distance(a.geom, b.geom)::numeric, 2) AS dist_m
FROM services_utm a
JOIN services_utm b ON a.id < b.id AND ST_DWithin(a.geom, b.geom, 25);

\echo '=== 3. FIVE RANDOM SERVICES FOR FIELD/STREET VIEW VERIFICATION ==='
SELECT
  id,
  COALESCE(NULLIF(name, ''), '(unnamed)') AS name,
  service_type,
  ROUND(ST_Y(geom)::numeric, 6) || ',' || ROUND(ST_X(geom)::numeric, 6) AS lat_lon
FROM services_4326
ORDER BY random()
LIMIT 5;
