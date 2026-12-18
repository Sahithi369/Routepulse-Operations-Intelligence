
import json
from pathlib import Path

import pandas as pd
import duckdb

ROOT = Path(__file__).resolve().parents[1]

RAW_DIR = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"

BATCH_SIZE = 50000

print("=" * 60)
print("ROUTEPULSE - PACKAGE ETL PIPELINE")
print("=" * 60)

print("\nLoading Amazon package data...")

with open(
    RAW_DIR / "package_data.json",
    "r",
    encoding="utf-8"
) as file:

    package_data = json.load(
        file,
        parse_constant=lambda value: None
    )

print("Routes found:", len(package_data))

rows = []
total_packages = 0


def insert_batch(con, records):

    if not records:
        return

    batch_df = pd.DataFrame(records)

    con.register("package_batch", batch_df)

    con.execute("""
        INSERT INTO packages BY NAME
        SELECT * FROM package_batch
    """)

    con.unregister("package_batch")


with duckdb.connect(str(DB_PATH)) as con:

    con.execute("BEGIN TRANSACTION")

    con.execute("""
        CREATE OR REPLACE TABLE packages (
            route_id VARCHAR,
            stop_id VARCHAR,
            package_id VARCHAR,
            scan_status VARCHAR,
            planned_service_time_seconds DOUBLE,
            depth_cm DOUBLE,
            height_cm DOUBLE,
            width_cm DOUBLE,
            package_volume_cm3 DOUBLE,
            window_start_utc VARCHAR,
            window_end_utc VARCHAR
        )
    """)

    for route_id, stops in package_data.items():

        for stop_id, packages in stops.items():

            for package_id, package in packages.items():

                dimensions = package.get("dimensions") or {}
                time_window = package.get("time_window") or {}

                depth = dimensions.get("depth_cm")
                height = dimensions.get("height_cm")
                width = dimensions.get("width_cm")

                volume = None

                if all(
                    value is not None and value > 0
                    for value in [depth, height, width]
                ):
                    volume = depth * height * width

                rows.append({
                    "route_id": route_id,
                    "stop_id": stop_id,
                    "package_id": package_id,
                    "scan_status": package.get("scan_status"),
                    "planned_service_time_seconds":
                        package.get("planned_service_time_seconds"),
                    "depth_cm": depth,
                    "height_cm": height,
                    "width_cm": width,
                    "package_volume_cm3": volume,
                    "window_start_utc":
                        time_window.get("start_time_utc"),
                    "window_end_utc":
                        time_window.get("end_time_utc")
                })

                total_packages += 1

                if len(rows) >= BATCH_SIZE:

                    insert_batch(con, rows)
                    rows.clear()

                    print(
                        f"Packages processed: {total_packages:,}"
                    )

    # Insert remaining records
    insert_batch(con, rows)

    con.execute("COMMIT")

    print("\nTotal packages loaded:", total_packages)

    print("\nPackage delivery status distribution:")

    print(con.execute("""
        SELECT
            scan_status,
            COUNT(*) AS total_packages
        FROM packages
        GROUP BY scan_status
        ORDER BY total_packages DESC
    """).df())

    print("\nPackage data quality summary:")

    print(con.execute("""
        SELECT
            COUNT(*) AS total_packages,

            COUNT(*) FILTER (
                WHERE package_volume_cm3 IS NULL
            ) AS missing_volume,

            COUNT(*) FILTER (
                WHERE planned_service_time_seconds IS NULL
            ) AS missing_service_time,

            COUNT(*) FILTER (
                WHERE window_start_utc IS NULL
            ) AS missing_time_window_start

        FROM packages
    """).df())

print("\nPackage ETL completed successfully.")
