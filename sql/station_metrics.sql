
-- RoutePulse Operations Intelligence
-- Station-level performance analytics
-- Grain: One record per delivery station

CREATE OR REPLACE VIEW station_metrics AS

WITH station_summary AS (

    SELECT
        station_code,

        COUNT(*) AS total_routes,
        SUM(total_stops) AS total_stops,
        SUM(dropoff_stops) AS total_dropoffs,
        SUM(total_packages) AS total_packages,
        SUM(delivered_packages) AS delivered_packages,
        SUM(attempted_packages) AS attempted_packages,
        SUM(rejected_packages) AS rejected_packages,
        SUM(non_delivered_packages) AS non_delivered_packages,

        ROUND(
            100.0 * SUM(delivered_packages)
            / NULLIF(SUM(total_packages), 0), 2
        ) AS delivery_success_rate_pct,

        ROUND(
            100.0 * SUM(non_delivered_packages)
            / NULLIF(SUM(total_packages), 0), 2
        ) AS exception_rate_pct,

        ROUND(
            AVG(total_packages), 2
        ) AS avg_packages_per_route,

        ROUND(
            AVG(dropoff_stops), 2
        ) AS avg_dropoffs_per_route,

        ROUND(
            AVG(estimated_volume_utilization_pct), 2
        ) AS avg_volume_utilization_pct,

        ROUND(
            AVG(planned_service_minutes), 2
        ) AS avg_planned_service_minutes,

        SUM(missing_volume_packages)
            AS missing_volume_packages,

        COUNT(*) FILTER (
            WHERE route_score = 'High'
        ) AS high_score_routes,

        COUNT(*) FILTER (
            WHERE route_score = 'Medium'
        ) AS medium_score_routes,

        COUNT(*) FILTER (
            WHERE route_score = 'Low'
        ) AS low_score_routes,

        ROUND(
            QUANTILE_CONT(total_packages, 0.90), 2
        ) AS p90_packages_per_route

    FROM route_metrics

    GROUP BY station_code

),

station_benchmarks AS (

    SELECT
        *,

        ROUND(
            100.0 * total_packages
            / NULLIF(SUM(total_packages) OVER (), 0), 2
        ) AS package_volume_share_pct,

        ROUND(
            100.0 * non_delivered_packages
            / NULLIF(SUM(non_delivered_packages) OVER (), 0), 2
        ) AS exception_contribution_pct,

        ROUND(
            100.0 * SUM(delivered_packages) OVER ()
            / NULLIF(SUM(total_packages) OVER (), 0), 2
        ) AS network_delivery_success_rate_pct,

        DENSE_RANK() OVER (
            ORDER BY total_packages DESC
        ) AS volume_rank,

        DENSE_RANK() OVER (
            ORDER BY
                delivered_packages::DOUBLE
                / NULLIF(total_packages, 0) DESC
                NULLS LAST
        ) AS delivery_performance_rank,

        DENSE_RANK() OVER (
            ORDER BY non_delivered_packages DESC
        ) AS exception_volume_rank

    FROM station_summary

)

SELECT
    *,

    ROUND(
        delivery_success_rate_pct
        - network_delivery_success_rate_pct, 2
    ) AS performance_gap_pp,

    CASE
        WHEN delivery_success_rate_pct IS NULL
            THEN 'Insufficient Data'

        WHEN delivery_success_rate_pct
            < network_delivery_success_rate_pct
            THEN 'Below Network Benchmark'

        WHEN delivery_success_rate_pct
            = network_delivery_success_rate_pct
            THEN 'At Network Benchmark'

        ELSE 'Above Network Benchmark'

    END AS benchmark_status

FROM station_benchmarks;
