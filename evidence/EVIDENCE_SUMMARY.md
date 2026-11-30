# WebGIS Technical Assessment Evidence Summary
**Study Area:** Model Colony – Shivajinagar, Pune (UTM Zone 43N / `EPSG:32643`, Population: 29,561)  
**Target Service:** Healthcare (`pharmacy`, `clinic`, `hospital`, `doctors`)

---

## Phase 1: Spatial Database & Indexing
* **Q1 (CRS & Web Mercator Distortion):**
  * `EPSG:4326` planar area: `0.00022821 deg²` (non-metric)
  * `GEOGRAPHY` spheroidal area: `2,667,014.94 m²`
  * `EPSG:32643` (UTM 43N) area: `2,665,876.82 m²`
  * `EPSG:3857` (Web Mercator) area: `2,982,497.93 m²`
  * Measured inflation ratio: `1.11877` vs. theoretical $\sec^2(18.527^\circ) = 1.11231$ (`0.5809%` difference).
* **Q2 (GiST Spatial Index Benchmark):**
  * `ST_DWithin` **without** GiST index: `197.047 ms` (`Seq Scan` on `buildings_utm`).
  * `ST_DWithin` **with** GiST index (`idx_buildings_utm_geom`): `29.648 ms` (**6.6x speedup** via bounding-box `&&` index scan).
  * `ST_Distance(a, b) < 500` **with** GiST index present: `147.170 ms` (reverts to `Seq Scan` because `ST_Distance` does not invoke the `&&` bounding-box operator).
* **Q3 (OSM Data Quality Audit):**
  * Total deduplicated healthcare features: `30`; unnamed features: `1` (`3.33%`).
  * Seven feature pairs lie within `25 m`, including a case-sensitivity duplicate (`DEENDAYAL MEMORIAL HOSPITAL` vs. `Deendayal Memorial Hospital` at `9.30 m`) and multi-specialty clinics co-located inside medical complexes (`0.39 m – 2.84 m`).

## Phase 2: OGC Web Services (GeoServer)
* **Q4 (WMS 1.1.1 vs. 1.3.0 Axis-Order Trap):**
  * WMS `1.1.1` with `SRS=EPSG:4326` expects `lon,lat` (`73.825275,18.521719,73.846584,18.532617`) and renders the ward.
  * WMS `1.3.0` with `CRS=EPSG:4326` enforces official EPSG axis order (`lat,lon`). Passing `lon,lat` returns a blank map; swapping to `18.521719,73.825275,18.532617,73.846584` renders properly.
* **Q5 (WFS 2.0.0 Filter & Formats):**
  * FES 2.0 filter excluding null/empty `name` returned `numberMatched="29"` features in both GML 3.2 (`evidence/q5.gml`, `lat lon` `<gml:pos>` order) and GeoJSON (`evidence/q5.geojson`, `[lon, lat]` RFC 7946 order).

## Phase 3: Network Routing & H3 Accessibility
* **Q6 (Euclidean vs. Street-Network Distance):**
  * Across 30 random origins, **12 / 30 (`40%`)** changed their nearest healthcare facility on the walking graph.
  * Median detour ratio: `1.508`; worst detour ratio: `2.637` at `18.523722,73.835302` (`596.29 m` straight-line to *Z Y - Vision* vs. `1,572.18 m` walking to *Neo Clinic* due to non-through campus/institutional blocks).
* **Q7 (15-Minute Coverage & MAUP Across Aggregation Units):**
  * Straight-line buffer (`1,200 m`): `0.00%` beyond threshold (`100.00%` covered — overestimates access).
  * Building-level street network (`1,200 m` at `4.8 km/h`): `2.31%` beyond threshold (`97.69%` covered).
  * H3 Resolution 8 (`network`): `10.93%` beyond threshold (`89.07%` covered — coarse hex centroids distort boundary blocks).
  * H3 Resolution 9 (`network`): `0.62%` beyond threshold (`99.38%` covered; worst populated cell `89608850e23ffff` at `1,572.18 m`, `est_pop = 163.0`).
* **Q8 (Elderly Mobility Sensitivity — `3.6 km/h` / `900 m`):**
  * Reducing walking speed from `4.8 km/h` (`1,200 m`) to `3.6 km/h` (`900 m`) drops H3 Res-9 coverage from `99.38%` to `98.25%` (**`1.14` percentage points drop**, newly excluding cell `89608850e27ffff` exported in `evidence/q8_newly_excluded.geojson`).

## Phase 4 & 5: Vector Tiles & Kubernetes Architecture
* **Q9 (MVT `.pbf` vs. GeoJSON Delivery):**
  * `pg_tileserv` serves compact binary Mapbox Vector Tiles (`public.hex_res9/{z}/{x}/{y}.pbf`) clipped to tile extent with quantized coordinates, eliminating full-collection JSON parsing overhead compared to `pg_featureserv` GeoJSON (`evidence/q9_benchmark.png`).
* **Q10 (Stateful vs. Stateless Tier Separation):**
  * `postgis` runs as a `StatefulSet` (`replicas: 1`) with a `PersistentVolumeClaim` (`pgdata`) and headless service because relational WAL/data files require stable storage identity; `pg_tileserv` and `pg_featureserv` run as stateless `Deployment`s (`replicas: 2`, HPA-scalable) reading from PostGIS.
* **Q11 (Tile & WMS Caching Strategy):**
  * Place **GeoWebCache** (for GeoServer WMS/WMTS) and an **NGINX / Varnish HTTP reverse-proxy cache** (with `Cache-Control` headers and `ETag`s keyed by `{z}/{x}/{y}`) in front of `pg_tileserv`; invalidate cache tiles upon PostGIS table updates.
* **Q12 (Production Security & Hardening):**
  * Externalize credentials into Kubernetes `Secret`s / cloud secret managers, restrict CORS (`TS_CORSORIGINS`) to the production domain instead of `*`, enforce TLS via Ingress (`cert-manager`), run containers as non-root with read-only root filesystems, and connect tile/feature services via a read-only PostgreSQL role.
