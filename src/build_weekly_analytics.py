
"""Build and validate RoutePulse weekly performance analytics."""

from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"
SQL_PATH = ROOT / "sql" / "weekly_metrics.sql"


def main():

    print("=" * 70)
    print("ROUTEPULSE - WEEKLY PERFORMANCE ANALYTICS")
    print("=" * 70)

    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    if not SQL_PATH.is_file():
        raise FileNotFoundError(f"SQL file not found: {SQL_PATH}")

    with duckdb.connect(str(DB_PATH)) as con:

        con.execute("BEGIN TRANSACTION")

        try:

            con.execute(SQL_PATH.read_text(encoding="utf-8"))

            print("\nWeekly metrics view created successfully.")

            checks = [
                (
                    "Reporting weeks",
                    "SELECT COUNT(DISTINCT week_start) FROM route_metrics",
                    "SELECT COUNT(*) FROM weekly_metrics"
                ),
                (
                    "Unique reporting weeks",
                    "SELECT COUNT(*) FROM weekly_metrics",
                    "SELECT COUNT(DISTINCT week_start) FROM weekly_metrics"
                ),
                (
                    "Total routes",
                    "SELECT COUNT(*) FROM route_metrics",
                    "SELECT SUM(total_routes) FROM weekly_metrics"
                ),
                (
                    "Total dropoffs",
                    "SELECT SUM(dropoff_stops) FROM route_metrics",
                    "SELECT SUM(total_dropoffs) FROM weekly_metrics"
                )
            ]

            for column in [
                "total_stops",
                "total_packages",
                "delivered_packages",
                "attempted_packages",
                "rejected_packages",
                "non_delivered_packages"
            ]:
                checks.append(
                    (
                        column,
                        f"SELECT SUM({column}) FROM route_metrics",
                        f"SELECT SUM({column}) FROM weekly_metrics"
                    )
                )

            failures = []

            print("\nWEEKLY KPI RECONCILIATION")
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

            invalid_weeks = con.execute("""
                SELECT COUNT(*)
                FROM weekly_metrics
                WHERE week_start IS NULL
                   OR observed_days NOT BETWEEN 1 AND 7
                   OR total_packages !=
                       delivered_packages
                       + attempted_packages
                       + rejected_packages
                   OR non_delivered_packages !=
                       attempted_packages + rejected_packages
                   OR delivery_success_rate_pct NOT BETWEEN 0 AND 100
                   OR exception_rate_pct NOT BETWEEN 0 AND 100
                   OR rolling_4week_delivery_rate_pct
                       NOT BETWEEN 0 AND 100
                   OR (
                       total_packages > 0
                       AND delivery_success_rate_pct IS NULL
                   )
            """).fetchone()[0]

            invalid_comparisons = con.execute("""
                SELECT COUNT(*)
                FROM weekly_metrics
                WHERE (
                    previous_week_start IS NULL
                    OR DATE_DIFF(
                        'day', previous_week_start, week_start
                    ) != 7
                )
                AND (
                    wow_package_growth_pct IS NOT NULL
                    OR wow_delivery_change_pp IS NOT NULL
                    OR wow_exception_growth_pct IS NOT NULL
                )
            """).fetchone()[0]

            invalid_rolling_rates = con.execute("""
                SELECT COUNT(*)
                FROM weekly_metrics w
                WHERE w.rolling_4week_delivery_rate_pct
                    IS DISTINCT FROM (
                        SELECT ROUND(
                            100.0 * SUM(h.delivered_packages)
                            / NULLIF(SUM(h.total_packages), 0), 2
                        )
                        FROM weekly_metrics h
                        WHERE h.week_start BETWEEN
                            w.week_start - INTERVAL '21 days'
                            AND w.week_start
                    )
            """).fetchone()[0]

            print(f"\nWeeks with invalid KPIs: {invalid_weeks}")
            print(f"Invalid WoW comparisons: {invalid_comparisons}")
            print(f"Invalid rolling rates: {invalid_rolling_rates}")

            if invalid_weeks:
                failures.append("Invalid weekly KPIs")

            if invalid_comparisons:
                failures.append("Invalid WoW comparisons")

            if invalid_rolling_rates:
                failures.append("Invalid rolling rates")

            if failures:
                raise RuntimeError(
                    "Weekly analytics validation failed: "
                    + ", ".join(failures)
                )

            date_summary = con.execute("""
                SELECT
                    MIN(route_date) AS first_route_date,
                    MAX(route_date) AS last_route_date,
                    COUNT(DISTINCT route_date) AS observed_dates,
                    COUNT(DISTINCT week_start) AS reporting_weeks
                FROM route_metrics
            """).df()

            weekly_summary = con.execute("""
                SELECT
                    week_start,
                    observed_days,
                    total_routes,
                    total_packages,
                    non_delivered_packages,
                    delivery_success_rate_pct,
                    wow_package_growth_pct,
                    wow_delivery_change_pp,
                    rolling_4week_delivery_rate_pct,
                    delivery_trend
                FROM weekly_metrics
                ORDER BY week_start
            """).df()

            coverage_summary = con.execute("""
                SELECT
                    week_coverage_status,
                    COUNT(*) AS reporting_weeks
                FROM weekly_metrics
                GROUP BY week_coverage_status
                ORDER BY reporting_weeks DESC
            """).df()

            trend_summary = con.execute("""
                SELECT
                    delivery_trend,
                    COUNT(*) AS reporting_weeks
                FROM weekly_metrics
                GROUP BY delivery_trend
                ORDER BY reporting_weeks DESC
            """).df()

            latest_observed_week = con.execute("""
                SELECT
                    week_start,
                    observed_days,
                    total_routes,
                    total_packages,
                    delivered_packages,
                    non_delivered_packages,
                    delivery_success_rate_pct,
                    wow_package_growth_pct,
                    wow_delivery_change_pp,
                    wow_exception_growth_pct,
                    rolling_4week_delivery_rate_pct,
                    week_coverage_status,
                    delivery_trend
                FROM weekly_metrics
                ORDER BY week_start DESC
                LIMIT 1
            """).df()

            con.execute("COMMIT")

        except Exception:
            con.execute("ROLLBACK")
            raise

        print("\n" + "=" * 70)
        print("DATASET REPORTING PERIOD")
        print("=" * 70)
        print(date_summary.to_string(index=False))

        print("\n" + "=" * 70)
        print("WEEKLY PERFORMANCE SCORECARD")
        print("=" * 70)
        print(weekly_summary.to_string(index=False))

        print("\n" + "=" * 70)
        print("WEEKLY COVERAGE SUMMARY")
        print("=" * 70)
        print(coverage_summary.to_string(index=False))

        print("\n" + "=" * 70)
        print("DELIVERY TREND SUMMARY")
        print("=" * 70)
        print(trend_summary.to_string(index=False))

        print("\n" + "=" * 70)
        print("LATEST OBSERVED WEEK - WBR PREVIEW")
        print("=" * 70)
        print(latest_observed_week.T.to_string(header=False))

        print("\n" + "=" * 70)
        print("WEEKLY ANALYTICS VALIDATION SUMMARY")
        print("=" * 70)

        print(f"Reconciliation checks passed: {len(checks)}/{len(checks)}")
        print("Validation failures: 0")
        print("Weekly analytics built successfully.")


if __name__ == "__main__":
    main()
