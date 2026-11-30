SELECT
  ROUND(ST_Area(b4.geom)::numeric, 8) AS area_4326_deg2,
  ROUND(ST_Area(b4.geom::geography)::numeric, 2) AS area_geog_m2,
  ROUND(ST_Area(bu.geom)::numeric, 2) AS area_utm_32643_m2,
  ROUND(ST_Area(ST_Transform(b4.geom, 3857))::numeric, 2) AS area_3857_m2,
  ROUND((ST_Area(ST_Transform(b4.geom, 3857)) / ST_Area(bu.geom))::numeric, 5) AS measured_ratio,
  ROUND((1.0 / POWER(COS(RADIANS(ST_Y(ST_Centroid(b4.geom)))), 2))::numeric, 5) AS theoretical_factor,
  ROUND((ABS((ST_Area(ST_Transform(b4.geom, 3857)) / ST_Area(bu.geom)) - (1.0 / POWER(COS(RADIANS(ST_Y(ST_Centroid(b4.geom)))), 2))) / (1.0 / POWER(COS(RADIANS(ST_Y(ST_Centroid(b4.geom)))), 2)) * 100)::numeric, 4) AS pct_diff
FROM boundary_4326 b4, boundary_utm bu;
