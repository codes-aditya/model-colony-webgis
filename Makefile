q1:
	docker exec -i postgis psql -U gisuser -d webgis < sql/q1.sql | tee evidence/q1.txt

q2:
	docker exec -i postgis psql -U gisuser -d webgis < sql/q2.sql | tee evidence/q2.txt

q3:
	docker exec -i postgis psql -U gisuser -d webgis < sql/q3.sql | tee evidence/q3.txt
