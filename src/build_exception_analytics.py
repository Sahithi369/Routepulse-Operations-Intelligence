
"""Build and validate RoutePulse operational exception intelligence."""

from pathlib import Path

import duckdb


ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "routepulse.duckdb"
SQL_PATH = ROOT / "sql" / "route_exceptions.sql"


def main():

    print("=" * 70)
    print("ROUTEPULSE - OPERATIONAL EXCEPTION INTELLIGENCE")
    print("=" * 70)

    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    if not SQL_PATH.is_file():
        raise FileNotFoundError(f"SQL file not found: {SQL_PATH}")

    with duckdb.connect(str(DB_PATH)) as con:

        con.execute("BEGIN TRANSACTION")

        try:

            con.execute(SQL_PATH.read_text(encoding="utf-8"))

            print("\nRoute exceptions view created successfully.")

            checks = [
                (
                    "Total routes",
                    "SELECT COUNT(*) FROM route_metrics",
                    "SELECT COUNT(*) FROM route_exceptions"
                ),
                (
                    "Unique routes",
                    "SELECT COUNT(*) FROM route_metrics",
                    "SELECT COUNT(DISTINCT route_id) FROM route_exceptions"
                ),
                (
                    "Total packages",
                    "SELECT SUM(total_packages) FROM route_metrics",
                    "SELECT SUM(total_packages) FROM route_exceptions"
                ),
                (
                    "Non-delivered packages",
                    "SELECT SUM(non_delivered_packages) FROM route_metrics",
                    "SELECT SUM(non_delivered_packages) FROM route_exceptions"
                ),
                (
                    "Low delivery routes",
                    """SELECT COUNT(*) FROM route_metrics
                       WHERE delivery_success_rate_pct < 95""",
                    "SELECT SUM(low_delivery_flag) FROM route_exceptions"
                ),
                (
                    "Capacity exception routes",
                    """SELECT COUNT(*) FROM route_metrics
                       WHERE estimated_volume_utilization_pct > 100""",
                    "SELECT SUM(capacity_exception_flag) FROM route_exceptions"
                ),
                (
                    "Low score routes",
                    """SELECT COUNT(*) FROM route_metrics
                       WHERE route_score = 'Low'""",
                    "SELECT SUM(low_route_score_flag) FROM route_exceptions"
                ),
                (
                    "Routes with missing dimensions",
                    """SELECT COUNT(*) FROM route_metrics
                       WHERE missing_volume_packages > 0""",
                    "SELECT SUM(missing_dimensions_flag) FROM route_exceptions"
                ),
                (
                    "High package workload routes",
                    """SELECT COUNT(*) FROM route_metrics
                       WHERE total_packages > (
                           SELECT QUANTILE_CONT(total_packages, 0.90)
                           FROM route_metrics
                       )""",
                    "SELECT SUM(high_package_workload_flag) FROM route_exceptions"
                ),
                (
                    "High service workload routes",
                    """SELECT COUNT(*) FROM route_metrics
                       WHERE planned_service_minutes > (
                           SELECT QUANTILE_CONT(planned_service_minutes, 0.90)
                           FROM route_metrics
                       )""",
                    "SELECT SUM(high_service_workload_flag) FROM route_exceptions"
                )
            ]

            failures = []

            print("\nEXCEPTION KPI RECONCILIATION")
            print("-" * 70)

            for name, source_sql, exception_sql in checks:

                expected = con.execute(source_sql).fetchone()[0]
                actual = con.execute(exception_sql).fetchone()[0]

                passed = expected == actual
                status = "PASS" if passed else "FAIL"

                print(
                    f"{name}: Expected={expected:,}, "
                    f"Actual={actual:,}, Status={status}"
                )

                if not passed:
                    failures.append(name)

            validation_queries = {

                "Invalid priority scores": """
                    SELECT COUNT(*)
                    FROM route_exceptions
                    WHERE priority_score IS NULL
                       OR priority_score NOT BETWEEN 0 AND 11
                       OR priority_score != (
                           3 * low_delivery_flag
                           + 3 * capacity_exception_flag
                           + high_package_workload_flag
                           + high_service_workload_flag
                           + 2 * low_route_score_flag
                           + missing_dimensions_flag
                       )
                """,

                "Invalid exception counts": """
                    SELECT COUNT(*)
                    FROM route_exceptions
                    WHERE exception_count IS NULL
                       OR exception_count NOT BETWEEN 0 AND 6
                       OR exception_count != (
                           low_delivery_flag
                           + capacity_exception_flag
                           + high_package_workload_flag
                           + high_service_workload_flag
                           + low_route_score_flag
                           + missing_dimensions_flag
                       )
                """,

                "Invalid severity classifications": """
                    SELECT COUNT(*)
                    FROM route_exceptions
                    WHERE exception_severity IS DISTINCT FROM
                        CASE
                            WHEN priority_score >= 6 THEN 'Critical'
                            WHEN priority_score >= 3 THEN 'High'
                            WHEN priority_score >= 1 THEN 'Medium'
                            WHEN insufficient_data_flag = 1
                                THEN 'Insufficient Data'
                            ELSE 'Normal'
                        END
                """,

                "Invalid flagged route indicators": """
                    SELECT COUNT(*)
                    FROM route_exceptions
                    WHERE is_flagged_route IS DISTINCT FROM
                        CASE
                            WHEN exception_count > 0 THEN 1
                            ELSE 0
                        END
                """,

                "Missing recommendations": """
                    SELECT COUNT(*)
                    FROM route_exceptions
                    WHERE recommended_action IS NULL
                       OR TRIM(recommended_action) = ''
                """,

                "Invalid investigation ranks": """
                    WITH expected_ranks AS (
                        SELECT
                            investigation_rank,
                            DENSE_RANK() OVER (
                                ORDER BY
                                    priority_score DESC,
                                    non_delivered_packages DESC
                            ) AS expected_rank
                        FROM route_exceptions
                    )
                    SELECT COUNT(*)
                    FROM expected_ranks
                    WHERE investigation_rank
                        IS DISTINCT FROM expected_rank
                """
            }

            print("\nEXCEPTION LOGIC VALIDATION")
            print("-" * 70)

            for name, query in validation_queries.items():

                invalid_count = con.execute(query).fetchone()[0]

                status = "PASS" if invalid_count == 0 else "FAIL"

                print(
                    f"{name}: {invalid_count:,}, Status={status}"
                )

                if invalid_count:
                    failures.append(name)

            if failures:
                raise RuntimeError(
                    "Exception analytics validation failed: "
                    + ", ".join(failures)
                )

            thresholds = con.execute("""
                SELECT DISTINCT
                    p90_package_workload,
                    p90_service_workload,
                    delivery_rate_threshold,
                    volume_utilization_threshold
                FROM route_exceptions
            """).df()

            summary = con.execute("""
                SELECT
                    COUNT(*) AS total_routes,
                    SUM(is_flagged_route) AS flagged_routes,
                    COUNT(*) FILTER (
                        WHERE exception_severity = 'Normal'
                    ) AS normal_routes,
                    SUM(insufficient_data_flag)
                        AS insufficient_data_routes,
                    ROUND(
                        100.0 * SUM(is_flagged_route)
                        / NULLIF(COUNT(*), 0), 2
                    ) AS flagged_route_rate_pct,
                    SUM(low_delivery_flag)
                        AS low_delivery_routes,
                    SUM(capacity_exception_flag)
                        AS capacity_exception_routes,
                    SUM(high_package_workload_flag)
                        AS high_package_workload_routes,
                    SUM(high_service_workload_flag)
                        AS high_service_workload_routes,
                    SUM(low_route_score_flag)
                        AS low_score_routes,
                    SUM(missing_dimensions_flag)
                        AS missing_dimension_routes
                FROM route_exceptions
            """).df()

            severity_summary = con.execute("""
                SELECT
                    exception_severity,
                    COUNT(*) AS route_count,
                    SUM(total_packages) AS total_packages,
                    SUM(non_delivered_packages)
                        AS non_delivered_packages,
                    ROUND(
                        100.0 * COUNT(*)
                        / NULLIF(SUM(COUNT(*)) OVER (), 0), 2
                    ) AS route_share_pct
                FROM route_exceptions
                GROUP BY exception_severity
                ORDER BY
                    CASE exception_severity
                        WHEN 'Critical' THEN 1
                        WHEN 'High' THEN 2
                        WHEN 'Medium' THEN 3
                        WHEN 'Insufficient Data' THEN 4
                        ELSE 5
                    END
            """).df()

            station_summary = con.execute("""
                SELECT
                    station_code,
                    COUNT(*) AS total_routes,
                    SUM(is_flagged_route) AS flagged_routes,
                    COUNT(*) FILTER (
                        WHERE exception_severity = 'Critical'
                    ) AS critical_routes,
                    COUNT(*) FILTER (
                        WHERE exception_severity = 'High'
                    ) AS high_priority_routes,
                    ROUND(
                        100.0 * SUM(is_flagged_route)
                        / NULLIF(COUNT(*), 0), 2
                    ) AS flagged_route_rate_pct
                FROM route_exceptions
                GROUP BY station_code
                ORDER BY
                    critical_routes DESC,
                    high_priority_routes DESC,
                    station_code
            """).df()

            priority_routes = con.execute("""
                SELECT
                    investigation_rank,
                    route_id,
                    station_code,
                    exception_severity,
                    priority_score,
                    exception_count,
                    non_delivered_packages,
                    recommended_action
                FROM route_exceptions
                WHERE is_flagged_route = 1
                ORDER BY investigation_rank, route_id
                LIMIT 10
            """).df()

            con.execute("COMMIT")

        except Exception:
            con.execute("ROLLBACK")
            raise

        sections = [
            ("NETWORK EXCEPTION THRESHOLDS", thresholds),
            ("OPERATIONAL EXCEPTION SUMMARY", summary.T),
            ("EXCEPTION SEVERITY BREAKDOWN", severity_summary),
            ("STATION EXCEPTION SCORECARD", station_summary),
            ("TOP 10 ROUTES FOR INVESTIGATION", priority_routes)
        ]

        for heading, dataframe in sections:

            print("\n" + "=" * 70)
            print(heading)
            print("=" * 70)

            if heading == "OPERATIONAL EXCEPTION SUMMARY":
                print(dataframe.to_string(header=False))
            else:
                print(dataframe.to_string(index=False))

        print("\n" + "=" * 70)
        print("EXCEPTION ANALYTICS VALIDATION SUMMARY")
        print("=" * 70)

        print(f"Reconciliation checks passed: {len(checks)}/{len(checks)}")
        print(
            f"Logic checks passed: "
            f"{len(validation_queries)}/{len(validation_queries)}"
        )
        print("Validation failures: 0")
        print("Exception intelligence built successfully.")


if __name__ == "__main__":
    main()
