
"""Build and validate the RoutePulse analytics layer."""

from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"
SQL_PATH = ROOT / "sql" / "route_metrics.sql"


def main():

    print("=" * 70)
    print("ROUTEPULSE - ANALYTICS ENGINE")
    print("=" * 70)

    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    if not SQL_PATH.is_file():
        raise FileNotFoundError(f"SQL file not found: {SQL_PATH}")

    with duckdb.connect(str(DB_PATH)) as con:

        con.execute("BEGIN TRANSACTION")

        try:
            con.execute(SQL_PATH.read_text(encoding="utf-8"))

            print("\nRoute metrics view created successfully.")

            checks = [
                (
                    "Route count",
                    "SELECT COUNT(*) FROM routes",
                    "SELECT COUNT(*) FROM route_metrics"
                ),
                (
                    "Unique route count",
                    "SELECT COUNT(*) FROM routes",
                    "SELECT COUNT(DISTINCT route_id) FROM route_metrics"
                ),
                (
                    "Stop count",
                    "SELECT COUNT(*) FROM stops",
                    "SELECT SUM(total_stops) FROM route_metrics"
                ),
                (
                    "Dropoff count",
                    "SELECT COUNT(*) FROM stops WHERE stop_type = 'Dropoff'",
                    "SELECT SUM(dropoff_stops) FROM route_metrics"
                ),
                (
                    "Package count",
                    "SELECT COUNT(*) FROM packages",
                    "SELECT SUM(total_packages) FROM route_metrics"
                ),
                (
                    "Delivered packages",
                    "SELECT COUNT(*) FROM packages WHERE scan_status = 'DELIVERED'",
                    "SELECT SUM(delivered_packages) FROM route_metrics"
                ),
                (
                    "Attempted packages",
                    "SELECT COUNT(*) FROM packages WHERE scan_status = 'DELIVERY_ATTEMPTED'",
                    "SELECT SUM(attempted_packages) FROM route_metrics"
                ),
                (
                    "Rejected packages",
                    "SELECT COUNT(*) FROM packages WHERE scan_status = 'REJECTED'",
                    "SELECT SUM(rejected_packages) FROM route_metrics"
                ),
                (
                    "Missing package volumes",
                    "SELECT COUNT(*) FROM packages WHERE package_volume_cm3 IS NULL",
                    "SELECT SUM(missing_volume_packages) FROM route_metrics"
                )
            ]

            failures = []

            print("\nKPI RECONCILIATION")
            print("-" * 70)

            for name, source_sql, metrics_sql in checks:

                expected = con.execute(source_sql).fetchone()[0]
                actual = con.execute(metrics_sql).fetchone()[0]

                passed = expected == actual
                status = "PASS" if passed else "FAIL"

                print(
                    f"{name}: Expected={expected:,}, "
                    f"Actual={actual:,}, Status={status}"
                )

                if not passed:
                    failures.append(name)

            invalid_routes = con.execute("""
                SELECT COUNT(*)
                FROM route_metrics
                WHERE total_packages !=
                    delivered_packages
                    + attempted_packages
                    + rejected_packages
                OR delivery_success_rate_pct NOT BETWEEN 0 AND 100
                OR delivery_attempt_rate_pct NOT BETWEEN 0 AND 100
                OR rejection_rate_pct NOT BETWEEN 0 AND 100
                OR dropoff_stops > total_stops
                OR (
                    total_packages > 0
                    AND delivery_success_rate_pct IS NULL
                )
            """).fetchone()[0]

            print(f"\nRoutes with invalid KPIs: {invalid_routes:,}")

            if invalid_routes:
                failures.append("Invalid route KPIs")

            if failures:
                raise RuntimeError(
                    "Analytics validation failed: "
                    + ", ".join(failures)
                )

            summary = con.execute("""
                SELECT
                    COUNT(*) AS total_routes,
                    COUNT(DISTINCT station_code) AS total_stations,
                    SUM(total_stops) AS total_stops,
                    SUM(dropoff_stops) AS total_dropoffs,
                    SUM(total_packages) AS total_packages,
                    SUM(delivered_packages) AS delivered_packages,
                    SUM(non_delivered_packages) AS non_delivered_packages,

                    ROUND(
                        100.0 * SUM(delivered_packages)
                        / NULLIF(SUM(total_packages), 0), 2
                    ) AS delivery_success_rate_pct,

                    ROUND(
                        AVG(total_packages), 2
                    ) AS avg_packages_per_route,

                    ROUND(
                        AVG(dropoff_stops), 2
                    ) AS avg_dropoffs_per_route,

                    ROUND(
                        AVG(estimated_volume_utilization_pct), 2
                    ) AS avg_route_volume_utilization_pct,

                    ROUND(
                        AVG(planned_service_minutes), 2
                    ) AS avg_planned_service_minutes,

                    ROUND(
                        100.0 * SUM(packages_with_time_windows)
                        / NULLIF(SUM(total_packages), 0), 2
                    ) AS time_window_coverage_pct

                FROM route_metrics
            """).df()

            con.execute("COMMIT")

        except Exception:
            con.execute("ROLLBACK")
            raise

        print("\n" + "=" * 70)
        print("OPERATIONAL KPI SUMMARY")
        print("=" * 70)

        print(summary.T.to_string(header=False))

        print("\n" + "=" * 70)
        print("ANALYTICS VALIDATION SUMMARY")
        print("=" * 70)

        print(f"Reconciliation checks passed: {len(checks)}/{len(checks)}")
        print("Validation failures: 0")
        print("Analytics engine built successfully.")


if __name__ == "__main__":
    main()
