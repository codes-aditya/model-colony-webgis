# Model Colony – Shivajinagar (Pune) 15-Minute Healthcare Accessibility WebGIS

End-to-end open-source spatial data engineering and WebGIS stack evaluating 15-minute pedestrian accessibility to healthcare facilities (`pharmacy`, `clinic`, `hospital`, `doctors`) in **Model Colony – Shivajinagar, Pune** (`EPSG:32643`, population `29,561`).

## Architecture
* **Spatial Database:** PostgreSQL 16 + PostGIS 3.4 (`postgis`) with GiST spatial indexing
* **OGC Services:** GeoServer 2.25.1 (`WMS 1.1.1/1.3.0`, `WFS 2.0.0`, `WCS` Copernicus 30m DEM)
* **Vector Tiles & OGC API Features:** `pg_tileserv` (`.pbf` MVT) & `pg_featureserv`
* **Network & Hexagonal Analytics:** Python (`OSMnx`, `NetworkX`, `H3` Res 8 & Res 9, `GeoPandas`)
* **Web Client:** MapLibre GL JS (`client/index.html`) with live PostGIS/MVT mode and automatic static GeoJSON fallback for GitHub Pages
* **Orchestration:** Docker Compose (local) & Kubernetes manifests (`k8s/`)

## Quick Start (Local Docker Stack)
1. Copy `.env.example` to `.env` and set passwords.
2. Start services: `docker compose up -d` (GeoServer exposed on `http://localhost:8081/geoserver`).
3. Load OSM & boundary data: `python analysis/phase1_data_loader.py`
4. Run SQL benchmarks (`Q1–Q3`): `make q1 && make q2 && make q3`
5. Publish GeoServer layers & DEM: `bash analysis/geoserver_setup.sh`
6. Run walking network & H3 accessibility (`Q6–Q8`): `python analysis/phase3_accessibility.py`
7. Launch web client: `python3 -m http.server 8000 --directory client`

## Debugging Log
* **Port `8080` Conflict on Host:** Remapped GeoServer host port to `8081:8080` in `docker-compose.yml`.
* **WFS 2.0.0 GML Output Format:** Omitted unencoded `+` in `application/gml+xml;version=3.2` to use WFS 2.0's default GML 3.2 response (`evidence/q5.gml`).
* **GeoPandas 1.x / OSMnx Dependencies:** Explicitly passed `geometry="geom"` when constructing H3 `GeoDataFrame`s and added `scikit-learn` + `psycopg[binary]` to `requirements.txt`.
