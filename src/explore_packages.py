
import json
from pathlib import Path
from pprint import pprint

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

print("=" * 60)
print("ROUTEPULSE - PACKAGE DATA EXPLORATION")
print("=" * 60)

print("\nLoading package data...")

# Convert non-standard JSON constants into missing values
with open(DATA_DIR / "package_data.json", "r", encoding="utf-8") as file:
    package_data = json.load(
        file,
        parse_constant=lambda value: None
    )

print("\nTotal routes:", len(package_data))

route_id, stops = next(iter(package_data.items()))

print("\nSample Route ID:", route_id)
print("Number of Stops:", len(stops))

for stop_id, packages in stops.items():

    if not packages:
        continue

    print("\nSample Stop ID:", stop_id)
    print("Number of Packages:", len(packages))

    package_id, package = next(iter(packages.items()))

    print("\nSample Package ID:", package_id)

    print("\nAvailable Package Attributes:")
    pprint(list(package.keys()))

    print("\nSample Package Details:")
    pprint(package)

    break

print("\nPackage data exploration completed successfully.")
