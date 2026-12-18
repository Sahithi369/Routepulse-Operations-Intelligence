
import json
from pathlib import Path

import pandas as pd
import duckdb

# Project paths
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"

PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = PROCESSED_DIR / "routepulse.duckdb"


def load_json(filename):
    with open(RAW_DIR / filename, "r", encoding="utf-8") as file:
        return json.load(
            file,
            parse_constant=lambda value: None
        )


print("Starting RoutePulse ETL pipeline...")

# Extract route data
print("Loading route data...")
route_data = load_json("route_data.json")

route_rows = []
stop_rows = []

# Transform routes and stops
for route_id, route in route_data.items():

    route_rows.append({
        "route_id": route_id,
        "station_code": route.get("station_code"),
        "route_date": route.get("date_YYYY_MM_DD"),
        "departure_time_utc": route.get("departure_time_utc"),
        "vehicle_capacity_cm3": route.get("executor_capacity_cm3"),
        "route_score": route.get("route_score")
    })

    for stop_id, stop in route.get("stops", {}).items():

        stop_rows.append({
            "route_id": route_id,
            "stop_id": stop_id,
            "stop_type": stop.get("type"),
            "latitude": stop.get("lat"),
            "longitude": stop.get("lng"),
            "zone_id": stop.get("zone_id")
        })

routes_df = pd.DataFrame(route_rows)
stops_df = pd.DataFrame(stop_rows)

routes_df["route_date"] = pd.to_datetime(
    routes_df["route_date"],
    errors="coerce"
).dt.date

print("Routes extracted:", len(routes_df))
print("Stops extracted:", len(stops_df))

# Load routes and stops into DuckDB
with duckdb.connect(str(DB_PATH)) as con:

    con.execute("""
        CREATE OR REPLACE TABLE routes AS
        SELECT * FROM routes_df
    """)

    con.execute("""
        CREATE OR REPLACE TABLE stops AS
        SELECT * FROM stops_df
    """)

    print("\nDatabase tables created successfully.")

    print("\nRoute score distribution:")
    print(con.execute("""
        SELECT
            route_score,
            COUNT(*) AS total_routes
        FROM routes
        GROUP BY route_score
        ORDER BY total_routes DESC
    """).df())

    print("\nStop type distribution:")
    print(con.execute("""
        SELECT
            stop_type,
            COUNT(*) AS total_stops
        FROM stops
        GROUP BY stop_type
        ORDER BY total_stops DESC
    """).df())

    print("\nTotal unique stations:")
    print(con.execute("""
        SELECT COUNT(DISTINCT station_code)
        FROM routes
    """).fetchone()[0])

print("\nDatabase location:", DB_PATH)
print("Route and stop ETL completed successfully.")
