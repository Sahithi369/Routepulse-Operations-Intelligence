
"""Build and validate RoutePulse station-level analytics."""

from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"
SQL_PATH = ROOT / "sql" / "station_metrics.sql"


def main():

    print("=" * 70)
    print("ROUTEPULSE - STATION PERFORMANCE ANALYTICS")
    print("=" * 70)

    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    if not SQL_PATH.is_file():
        raise FileNotFoundError(f"SQL file not found: {SQL_PATH}")

    with duckdb.connect(str(DB_PATH)) as con:

        con.execute("BEGIN TRANSACTION")

        try:

            con.execute(SQL_PATH.read_text(encoding="utf-8"))

            print("\nStation metrics view created successfully.")

            checks = [
                (
                    "Station count",
                    "SELECT COUNT(DISTINCT station_code) FROM route_metrics",
                    "SELECT COUNT(*) FROM station_metrics"
                ),
                (
                    "Unique stations",
                    "SELECT COUNT(*) FROM station_metrics",
                    "SELECT COUNT(DISTINCT station_code) FROM station_metrics"
                ),
                (
                    "Total routes",
                    "SELECT COUNT(*) FROM route_metrics",
                    "SELECT SUM(total_routes) FROM station_metrics"
                )
            ]

            for column in [
                "total_stops",
                "total_packages",
                "delivered_packages",
                "attempted_packages",
                "rejected_packages",
                "non_delivered_packages",
                "missing_volume_packages"
            ]:
                checks.append(
                    (
                        column,
                        f"SELECT SUM({column}) FROM route_metrics",
                        f"SELECT SUM({column}) FROM station_metrics"
                    )
                )

            checks.append(
                (
                    "Total dropoffs",
                    "SELECT SUM(dropoff_stops) FROM route_metrics",
                    "SELECT SUM(total_dropoffs) FROM station_metrics"
                )
            )

            failures = []

            print("\nSTATION KPI RECONCILIATION")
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

            invalid_stations = con.execute("""
                SELECT COUNT(*)
                FROM station_metrics
                WHERE station_code IS NULL
                   OR total_packages !=
                       delivered_packages
                       + attempted_packages
                       + rejected_packages
                   OR non_delivered_packages !=
                       attempted_packages + rejected_packages
                   OR delivery_success_rate_pct NOT BETWEEN 0 AND 100
                   OR exception_rate_pct NOT BETWEEN 0 AND 100
                   OR (
                       total_packages > 0
                       AND (
                           delivery_success_rate_pct IS NULL
                           OR exception_rate_pct IS NULL
                       )
                   )
                   OR total_routes !=
                       high_score_routes
                       + medium_score_routes
                       + low_score_routes
            """).fetchone()[0]

            print(f"\nStations with invalid KPIs: {invalid_stations}")

            if invalid_stations:
                failures.append("Invalid station KPIs")

            volume_share, exception_share, station_count = con.execute("""
                SELECT
                    SUM(package_volume_share_pct),
                    SUM(exception_contribution_pct),
                    COUNT(*)
                FROM station_metrics
            """).fetchone()

            print(f"Total package volume share: {volume_share:.2f}%")
            print(f"Total exception contribution: {exception_share:.2f}%")

            # Each station percentage is rounded to two decimals.
            tolerance = station_count * 0.005 + 0.000001

            if abs(volume_share - 100) > tolerance:
                failures.append("Package volume share")

            if abs(exception_share - 100) > tolerance:
                failures.append("Exception contribution")

            if failures:
                raise RuntimeError(
                    "Station analytics validation failed: "
                    + ", ".join(failures)
                )

            station_summary = con.execute("""
                SELECT
                    station_code,
                    total_routes,
                    total_packages,
                    delivery_success_rate_pct,
                    non_delivered_packages,
                    exception_contribution_pct,
                    avg_volume_utilization_pct,
                    delivery_performance_rank,
                    benchmark_status
                FROM station_metrics
                ORDER BY delivery_performance_rank, station_code
            """).df()

            top_volume = con.execute("""
                SELECT
                    station_code,
                    total_packages,
                    package_volume_share_pct
                FROM station_metrics
                ORDER BY total_packages DESC, station_code
                LIMIT 5
            """).df()

            top_exceptions = con.execute("""
                SELECT
                    station_code,
                    non_delivered_packages,
                    exception_rate_pct,
                    exception_contribution_pct
                FROM station_metrics
                ORDER BY non_delivered_packages DESC, station_code
                LIMIT 5
            """).df()

            benchmark_summary = con.execute("""
                SELECT
                    benchmark_status,
                    COUNT(*) AS station_count
                FROM station_metrics
                GROUP BY benchmark_status
                ORDER BY station_count DESC, benchmark_status
            """).df()

            con.execute("COMMIT")

        except Exception:
            con.execute("ROLLBACK")
            raise

        print("\n" + "=" * 70)
        print("STATION PERFORMANCE SCORECARD")
        print("=" * 70)
        print(station_summary.to_string(index=False))

        print("\n" + "=" * 70)
        print("TOP 5 STATIONS BY PACKAGE VOLUME")
        print("=" * 70)
        print(top_volume.to_string(index=False))

        print("\n" + "=" * 70)
        print("TOP 5 STATIONS BY NON-DELIVERED PACKAGES")
        print("=" * 70)
        print(top_exceptions.to_string(index=False))

        print("\n" + "=" * 70)
        print("NETWORK BENCHMARK SUMMARY")
        print("=" * 70)
        print(benchmark_summary.to_string(index=False))

        print("\n" + "=" * 70)
        print("STATION ANALYTICS VALIDATION SUMMARY")
        print("=" * 70)

        print(f"Reconciliation checks passed: {len(checks)}/{len(checks)}")
        print("Validation failures: 0")
        print("Station analytics built successfully.")


if __name__ == "__main__":
    main()
