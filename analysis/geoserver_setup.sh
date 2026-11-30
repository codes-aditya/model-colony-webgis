#!/usr/bin/env bash
set -e

GS="http://localhost:8081/geoserver/rest"
AUTH="admin:myawesomegeoserver"

echo "1. Creating workspace 'webgis'..."
curl -s -u $AUTH -XPOST -H "Content-type: text/xml" \
  -d "<workspace><name>webgis</name></workspace>" "$GS/workspaces" || true

echo "2. Creating PostGIS datastore 'postgis_webgis'..."
curl -s -u $AUTH -XPOST -H "Content-type: text/xml" \
  -d "<dataStore>
        <name>postgis_webgis</name>
        <connectionParameters>
          <host>postgis</host>
          <port>5432</port>
          <database>webgis</database>
          <user>gisuser</user>
          <passwd>gispass</passwd>
          <dbtype>postgis</dbtype>
        </connectionParameters>
      </dataStore>" "$GS/workspaces/webgis/datastores" || true

echo "3. Publishing PostGIS layers..."
for LAYER in boundary_4326 services_4326 buildings_4326; do
  curl -s -u $AUTH -XPOST -H "Content-type: text/xml" \
    -d "<featureType><name>${LAYER}</name></featureType>" \
    "$GS/workspaces/webgis/datastores/postgis_webgis/featuretypes" || true
done

echo "4. Uploading and applying SLD style..."
curl -s -u $AUTH -XPOST -H "Content-type: text/xml" \
  -d "<style><name>services_style</name><filename>services_style.sld</filename></style>" \
  "$GS/styles" || true

curl -s -u $AUTH -XPUT -H "Content-type: application/vnd.ogc.sld+xml" \
  --data-binary @sld/services_style.sld "$GS/styles/services_style"

curl -s -u $AUTH -XPUT -H "Content-type: text/xml" \
  -d "<layer><defaultStyle><name>services_style</name></defaultStyle></layer>" \
  "$GS/layers/webgis:services_4326"

echo "5. Clipping Copernicus 30m DEM and uploading to GeoServer..."
BASE="/vsicurl/https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N18_00_E073_00_DEM/Copernicus_DSM_COG_10_N18_00_E073_00_DEM.tif"
gdalwarp -overwrite -cutline data/boundary.geojson -crop_to_cutline -dstnodata -9999 "$BASE" data/dem_clipped.tif

curl -s -u $AUTH -XPUT -H "Content-type: image/tiff" \
  --data-binary @data/dem_clipped.tif \
  "$GS/workspaces/webgis/coveragestores/dem/file.geotiff"

echo "Done! Check http://localhost:8081/geoserver Layer Preview."
