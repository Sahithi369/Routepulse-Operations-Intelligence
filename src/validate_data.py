
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]

DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"
SQL_PATH = ROOT / "sql" / "data_quality_checks.sql"

print("=" * 70)
print("ROUTEPULSE - DATA QUALITY VALIDATION")
print("=" * 70)

with duckdb.connect(str(DB_PATH), read_only=True) as con:

    query = SQL_PATH.read_text(encoding="utf-8")
    results = con.execute(query).df()

    print("\nValidation Results:\n")
    print(results.to_string(index=False))

    print("\n" + "=" * 70)
    print("RECORD COUNT RECONCILIATION")
    print("=" * 70)

    expected_counts = {
        "routes": 6112,
        "stops": 904527,
        "packages": 1457175
    }

    reconciliation_failures = 0

    for table, expected in expected_counts.items():

        actual = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        status = "PASS" if actual == expected else "FAIL"

        if status == "FAIL":
            reconciliation_failures += 1

        print(
            f"{table}: Expected={expected:,}, "
            f"Actual={actual:,}, Status={status}"
        )

    passed = (results["validation_status"] == "PASS").sum()
    warnings = (results["validation_status"] == "WARNING").sum()
    failed = (results["validation_status"] == "FAIL").sum()

    print("\n" + "=" * 70)
    print("VALIDATION SUMMARY")
    print("=" * 70)

    print("Checks passed:", passed)
    print("Warnings:", warnings)
    print("Checks failed:", failed)
    print("Reconciliation failures:", reconciliation_failures)

    if failed == 0 and reconciliation_failures == 0:
        print("\nDatabase validation successful.")
    else:
        print("\nData quality issues require investigation.")
        raise SystemExit(1)
