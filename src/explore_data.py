
import json
from pathlib import Path
from pprint import pprint

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

print("Loading Amazon route data...")

with open(DATA_DIR / "route_data.json", "r", encoding="utf-8") as file:
    routes = json.load(file)

print("\n" + "=" * 60)
print("ROUTEPULSE - DATA EXPLORATION")
print("=" * 60)

print("\nTotal routes:", len(routes))

first_route_id = next(iter(routes))
first_route = routes[first_route_id]

print("\nSample Route ID:", first_route_id)

print("\nAvailable Route Attributes:")
pprint(list(first_route.keys()))

print("\nSample Route Details:")

for key, value in first_route.items():
    if key != "stops":
        print(f"{key}: {value}")

stops = first_route.get("stops", {})

print("\nNumber of Stops in Sample Route:", len(stops))

if stops:
    first_stop_id = next(iter(stops))
    print("\nSample Stop ID:", first_stop_id)
    print("\nSample Stop Details:")
    pprint(stops[first_stop_id])

print("\nData exploration completed successfully.")
