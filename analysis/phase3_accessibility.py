import os
import yaml
import h3
import numpy as np
import pandas as pd
import geopandas as gpd
import networkx as nx
import osmnx as ox
from shapely.geometry import Polygon, Point
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

with open("config.yaml", "r") as f:
    cfg = yaml.safe_load(f)

UTM_EPSG = cfg["utm_epsg"]
TOTAL_POP = float(cfg["total_population"])
THRESH_48 = 1200.0   # 15 min at 4.8 km/h
THRESH_36 = 900.0    # 15 min at 3.6 km/h (elderly speed)

DB_URL = f"postgresql://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}@localhost:5432/{os.getenv('POSTGRES_DB')}"
engine = create_engine(DB_URL)

print("1. Loading graph and PostGIS layers...")
G = ox.load_graphml("data/walk_network.graphml")
G_undir = G.to_undirected()

boundary_4326 = gpd.read_postgis("SELECT * FROM boundary_4326", engine, geom_col="geom")
boundary_utm = gpd.read_postgis("SELECT * FROM boundary_utm", engine, geom_col="geom")
services_4326 = gpd.read_postgis("SELECT * FROM services_4326", engine, geom_col="geom")
services_utm = gpd.read_postgis("SELECT * FROM services_utm", engine, geom_col="geom")
buildings_utm = gpd.read_postgis("SELECT * FROM buildings_utm", engine, geom_col="geom")

study_poly_4326 = boundary_4326.union_all()
study_poly_utm = boundary_utm.union_all()

# Snap services to nearest network nodes
svc_nodes = ox.nearest_nodes(G_undir, X=services_4326.geom.x.values, Y=services_4326.geom.y.values)
services_utm["nearest_node"] = svc_nodes

print("2. Computing multi-source Dijkstra walking distances across street network...")
unique_svc_nodes = list(set(svc_nodes))
net_dist_to_any = nx.multi_source_dijkstra_path_length(G_undir, unique_svc_nodes, weight="length")

dist_per_service = {}
for idx, row in services_utm.iterrows():
    dist_per_service[row["id"]] = nx.single_source_dijkstra_path_length(G_undir, row["nearest_node"], weight="length")

# Estimate population per building using building footprint area as proxy
buildings_utm["bldg_area"] = buildings_utm.geometry.area
total_bldg_area = buildings_utm["bldg_area"].sum()
buildings_utm["est_pop"] = (buildings_utm["bldg_area"] / total_bldg_area) * TOTAL_POP
buildings_utm["centroid"] = buildings_utm.geometry.centroid
bldg_centroids_4326 = gpd.GeoSeries(buildings_utm["centroid"], crs=UTM_EPSG).to_crs(4326)
buildings_utm["node"] = ox.nearest_nodes(G_undir, X=bldg_centroids_4326.x.values, Y=bldg_centroids_4326.y.values)
buildings_utm["net_dist_m"] = buildings_utm["node"].map(net_dist_to_any).fillna(99999.0)

svc_union_utm = services_utm.union_all()
buildings_utm["euclid_dist_m"] = buildings_utm["centroid"].distance(svc_union_utm)

# --- Q6: 30 random points straight-line vs network ---
print("3. Running Q6 (30 random origins: straight-line vs network)...")
rng = np.random.default_rng(42)
minx, miny, maxx, maxy = study_poly_utm.bounds
rand_pts = []
while len(rand_pts) < 30:
    rx = rng.uniform(minx, maxx)
    ry = rng.uniform(miny, maxy)
    pt = Point(rx, ry)
    if study_poly_utm.contains(pt):
        rand_pts.append(pt)

rand_gdf_utm = gpd.GeoDataFrame(geometry=rand_pts, crs=UTM_EPSG)
rand_gdf_4326 = rand_gdf_utm.to_crs(4326)
rand_nodes = ox.nearest_nodes(G_undir, X=rand_gdf_4326.geometry.x.values, Y=rand_gdf_4326.geometry.y.values)

q6_rows = []
for i, (pt_utm, pt_4326, r_node) in enumerate(zip(rand_pts, rand_gdf_4326.geometry, rand_nodes), start=1):
    euclid_dists = services_utm.geometry.distance(pt_utm)
    euclid_idx = euclid_dists.idxmin()
    euclid_svc_id = int(services_utm.loc[euclid_idx, "id"])
    euclid_svc_name = services_utm.loc[euclid_idx, "name"]
    euclid_d = float(euclid_dists.min())

    best_net_id = None
    best_net_d = float("inf")
    for sid, dmap in dist_per_service.items():
        d = dmap.get(r_node, float("inf"))
        if d < best_net_d:
            best_net_d = d
            best_net_id = int(sid)
    net_svc_name = services_utm.loc[services_utm["id"] == best_net_id, "name"].values[0]
    ratio = best_net_d / max(euclid_d, 1.0)
    q6_rows.append({
        "point_id": i,
        "lat": round(pt_4326.y, 6),
        "lon": round(pt_4326.x, 6),
        "euclid_svc_id": euclid_svc_id,
        "euclid_svc_name": euclid_svc_name,
        "euclid_dist_m": round(euclid_d, 2),
        "net_svc_id": best_net_id,
        "net_svc_name": net_svc_name,
        "net_dist_m": round(best_net_d, 2),
        "different_service": euclid_svc_id != best_net_id,
        "detour_ratio": round(ratio, 3)
    })

q6_df = pd.DataFrame(q6_rows)
q6_df.to_csv("evidence/q6.csv", index=False)
worst_q6 = q6_df.loc[q6_df["detour_ratio"].idxmax()]
print(f"   Q6 different nearest service count: {q6_df['different_service'].sum()} / 30")
print(f"   Q6 median detour ratio: {q6_df['detour_ratio'].median():.3f}, max ratio: {worst_q6['detour_ratio']:.3f}")
print(f"   Q6 worst origin lat,lon: {worst_q6['lat']},{worst_q6['lon']} (Euclid: {worst_q6['euclid_svc_name']} {worst_q6['euclid_dist_m']}m vs Net: {worst_q6['net_svc_name']} {worst_q6['net_dist_m']}m)")

def build_h3_grid(res):
    outer_coords = [(lat, lon) for lon, lat in study_poly_4326.exterior.coords]
    poly_h3 = h3.LatLngPoly(outer_coords)
    cells = h3.polygon_to_cells(poly_h3, res)
    records = []
    for c in cells:
        b = h3.cell_to_boundary(c)
        poly = Polygon([(lon, lat) for lat, lon in b])
        clat, clon = h3.cell_to_latlng(c)
        records.append({"h3_index": c, "clat": clat, "clon": clon, "geom": poly})
    gdf_4326 = gpd.GeoDataFrame(records, geometry="geom", crs=4326)
    gdf_utm = gdf_4326.to_crs(UTM_EPSG)

    c_nodes = ox.nearest_nodes(G_undir, X=gdf_4326["clon"].values, Y=gdf_4326["clat"].values)
    gdf_4326["net_dist_m"] = [round(net_dist_to_any.get(n, 99999.0), 2) for n in c_nodes]
    gdf_4326["euclid_dist_m"] = round(gdf_utm.geometry.centroid.distance(svc_union_utm), 2)

    bldg_pts = gpd.GeoDataFrame(buildings_utm[["est_pop"]], geometry=buildings_utm["centroid"], crs=UTM_EPSG)
    joined = gpd.sjoin(bldg_pts, gdf_utm[["h3_index", "geom"]], how="inner", predicate="within")
    pop_by_hex = joined.groupby("h3_index")["est_pop"].sum()
    gdf_4326["est_pop"] = gdf_4326["h3_index"].map(pop_by_hex).fillna(0.0).round(1)
    gdf_4326["accessible_flag"] = gdf_4326["net_dist_m"] <= THRESH_48
    gdf_4326["accessible_elderly"] = gdf_4326["net_dist_m"] <= THRESH_36
    return gdf_4326

print("4. Building H3 grids (res 8 and res 9)...")
hex8 = build_h3_grid(8)
hex9 = build_h3_grid(9)

ward_net_beyond_pct = 100.0 * buildings_utm.loc[buildings_utm["net_dist_m"] > THRESH_48, "est_pop"].sum() / TOTAL_POP
ward_buf_beyond_pct = 100.0 * buildings_utm.loc[buildings_utm["euclid_dist_m"] > THRESH_48, "est_pop"].sum() / TOTAL_POP

h8_pop_total = hex8["est_pop"].sum()
h8_beyond_pct = 100.0 * hex8.loc[hex8["net_dist_m"] > THRESH_48, "est_pop"].sum() / max(h8_pop_total, 1.0)

h9_pop_total = hex9["est_pop"].sum()
h9_beyond_pct = 100.0 * hex9.loc[hex9["net_dist_m"] > THRESH_48, "est_pop"].sum() / max(h9_pop_total, 1.0)

pop_hex9 = hex9[hex9["est_pop"] > 0]
worst_cell = pop_hex9.loc[pop_hex9["net_dist_m"].idxmax()]

q7_df = pd.DataFrame([
    {"unit": "Ward (building-level network)", "beyond_threshold_pct": round(ward_net_beyond_pct, 2), "covered_pct": round(100 - ward_net_beyond_pct, 2)},
    {"unit": "Ward (straight-line buffer)", "beyond_threshold_pct": round(ward_buf_beyond_pct, 2), "covered_pct": round(100 - ward_buf_beyond_pct, 2)},
    {"unit": "H3 Resolution 8 (network)", "beyond_threshold_pct": round(h8_beyond_pct, 2), "covered_pct": round(100 - h8_beyond_pct, 2)},
    {"unit": "H3 Resolution 9 (network)", "beyond_threshold_pct": round(h9_beyond_pct, 2), "covered_pct": round(100 - h9_beyond_pct, 2)},
])
q7_df.to_csv("evidence/q7.csv", index=False)
print("\n=== Q7 COVERAGE & MAUP TABLE ===")
print(q7_df.to_string(index=False))
print(f"Worst-served populated H3 res-9 cell: {worst_cell['h3_index']} (net_dist_m={worst_cell['net_dist_m']}m, est_pop={worst_cell['est_pop']})")

cov_48_pct = 100.0 * hex9.loc[hex9["accessible_flag"], "est_pop"].sum() / max(h9_pop_total, 1.0)
cov_36_pct = 100.0 * hex9.loc[hex9["accessible_elderly"], "est_pop"].sum() / max(h9_pop_total, 1.0)
drop_pp = cov_48_pct - cov_36_pct

newly_excluded = hex9[(hex9["accessible_flag"]) & (~hex9["accessible_elderly"])].copy()
newly_excluded.to_file("evidence/q8_newly_excluded.geojson", driver="GeoJSON")
print(f"\n=== Q8 ELDERLY SPEED (3.6 km/h) ===")
print(f"Coverage at 4.8 km/h (1200m): {cov_48_pct:.2f}% | Coverage at 3.6 km/h (900m): {cov_36_pct:.2f}% | Drop: {drop_pp:.2f} percentage points ({len(newly_excluded)} hexes newly excluded)")

hex9["id"] = hex9.index + 1
hex8["id"] = hex8.index + 1
hex9.to_postgis("hex_res9", engine, if_exists="replace", index=False)
hex8.to_postgis("hex_res8", engine, if_exists="replace", index=False)

with engine.begin() as conn:
    conn.execute(text("ALTER TABLE hex_res9 ADD PRIMARY KEY (id);"))
    conn.execute(text("CREATE INDEX idx_hex_res9_geom ON hex_res9 USING GIST (geom);"))

print("\nDone! hex_res9 and hex_res8 written to PostGIS.")
