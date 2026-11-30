import os
import yaml
import geopandas as gpd
import osmnx as ox
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

with open("config.yaml", "r") as f:
    cfg = yaml.safe_load(f)

UTM_EPSG = cfg["utm_epsg"]
TAGS = cfg["tags"]
DB_URL = f"postgresql://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@localhost:5432/{os.getenv('POSTGRES_DB')}"
engine = create_engine(DB_URL)

print("1. Loading boundary...")
boundary_4326 = gpd.read_file("data/boundary.geojson").to_crs(4326)
boundary_4326 = boundary_4326[["geometry"]].dissolve().reset_index(drop=True)
boundary_utm = boundary_4326.to_crs(UTM_EPSG)

# 2 km buffer around boundary in 4326 for downloading OSM context & network
buffer_4326 = boundary_utm.buffer(2000).to_crs(4326).union_all()
study_poly_4326 = boundary_4326.union_all()

print("2. Downloading services from OpenStreetMap...")
services_raw = ox.features_from_polygon(study_poly_4326, tags=TAGS)
services_raw = services_raw[services_raw.intersects(study_poly_4326)].copy()

# Convert polygons/lines to centroids, deduplicate by name + proximity
services_utm = services_raw.to_crs(UTM_EPSG).copy()
services_utm["geometry"] = services_utm.geometry.centroid
services_utm["name"] = services_utm["name"].fillna("") if "name" in services_utm.columns else ""
services_utm["service_type"] = services_utm["amenity"].fillna("healthcare") if "amenity" in services_utm.columns else "healthcare"
services_utm = services_utm[["name", "service_type", "geometry"]].reset_index(drop=True)

# Drop exact duplicate geometries or identical named features within 15 m
keep_idx = []
for i, row in services_utm.iterrows():
    if not keep_idx:
        keep_idx.append(i)
        continue
    prev = services_utm.loc[keep_idx]
    dists = prev.distance(row.geometry)
    same_name_close = (dists < 15) & ((prev["name"] == row["name"]) | (row["name"] == ""))
    if not same_name_close.any():
        keep_idx.append(i)

services_utm = services_utm.loc[keep_idx].reset_index(drop=True)
services_utm["id"] = services_utm.index + 1
services_4326 = services_utm.to_crs(4326)
print(f"   Cleaned services count: {len(services_utm)}")

print("3. Downloading building footprints...")
buildings_raw = ox.features_from_polygon(study_poly_4326, tags={"building": True})
buildings_raw = buildings_raw[buildings_raw.geometry.type.isin(["Polygon", "MultiPolygon"])].copy()
buildings_4326 = buildings_raw[["geometry"]].reset_index(drop=True).to_crs(4326)
buildings_utm = buildings_4326.to_crs(UTM_EPSG)
print(f"   Buildings count: {len(buildings_utm)}")

print("4. Downloading walking network (+2 km margin)...")
G = ox.graph_from_polygon(buffer_4326, network_type="walk")
ox.save_graphml(G, "data/walk_network.graphml")
nodes, edges = ox.graph_to_gdfs(G)
edges_utm = edges[["geometry"]].reset_index(drop=True).to_crs(UTM_EPSG)
print(f"   Network edges count: {len(edges_utm)}")

print("5. Writing layers to PostGIS...")
boundary_4326.rename_geometry("geom").to_postgis("boundary_4326", engine, if_exists="replace", index=False)
boundary_utm.rename_geometry("geom").to_postgis("boundary_utm", engine, if_exists="replace", index=False)
boundary_utm.rename_geometry("geom").to_postgis("study_boundary", engine, if_exists="replace", index=False)

services_4326.rename_geometry("geom").to_postgis("services_4326", engine, if_exists="replace", index=False)
services_utm.rename_geometry("geom").to_postgis("services_utm", engine, if_exists="replace", index=False)

buildings_4326.rename_geometry("geom").to_postgis("buildings_4326", engine, if_exists="replace", index=False)
buildings_utm.rename_geometry("geom").to_postgis("buildings_utm", engine, if_exists="replace", index=False)

edges_utm.rename_geometry("geom").to_postgis("walk_edges_utm", engine, if_exists="replace", index=False)

with engine.begin() as conn:
    conn.execute(text("ALTER TABLE services_4326 ADD PRIMARY KEY (id);"))
    conn.execute(text("ALTER TABLE services_utm ADD PRIMARY KEY (id);"))

print("Done! All tables loaded into PostGIS.")
