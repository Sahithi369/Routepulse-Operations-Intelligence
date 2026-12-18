
-- RoutePulse Operations Intelligence
-- Weekly performance and trend analytics
-- Grain: One record per observed reporting week

CREATE OR REPLACE VIEW weekly_metrics AS

WITH weekly_summary AS (

    SELECT
        week_start,

        COUNT(*) AS total_routes,

        COUNT(DISTINCT station_code)
            AS active_stations,

        COUNT(DISTINCT route_date)
            AS observed_days,

        SUM(total_stops) AS total_stops,

        SUM(dropoff_stops) AS total_dropoffs,

        SUM(total_packages) AS total_packages,

        SUM(delivered_packages)
            AS delivered_packages,

        SUM(attempted_packages)
            AS attempted_packages,

        SUM(rejected_packages)
            AS rejected_packages,

        SUM(non_delivered_packages)
            AS non_delivered_packages,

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
            AVG(estimated_volume_utilization_pct), 2
        ) AS avg_volume_utilization_pct,

        ROUND(
            AVG(planned_service_minutes), 2
        ) AS avg_planned_service_minutes

    FROM route_metrics

    GROUP BY week_start

),

weekly_comparison AS (

    SELECT
        *,

        LAG(week_start) OVER (
            ORDER BY week_start
        ) AS previous_week_start,

        LAG(total_routes) OVER (
            ORDER BY week_start
        ) AS previous_week_routes,

        LAG(total_packages) OVER (
            ORDER BY week_start
        ) AS previous_week_packages,

        LAG(delivery_success_rate_pct) OVER (
            ORDER BY week_start
        ) AS previous_week_delivery_rate_pct,

        LAG(non_delivered_packages) OVER (
            ORDER BY week_start
        ) AS previous_week_exceptions,

        ROUND(
            100.0 * SUM(delivered_packages) OVER (
                ORDER BY week_start
                RANGE BETWEEN INTERVAL '21 days'
                PRECEDING AND CURRENT ROW
            )
            / NULLIF(
                SUM(total_packages) OVER (
                    ORDER BY week_start
                    RANGE BETWEEN INTERVAL '21 days'
                    PRECEDING AND CURRENT ROW
                ), 0
            ), 2
        ) AS rolling_4week_delivery_rate_pct

    FROM weekly_summary

)

SELECT
    *,

    CASE
        WHEN DATE_DIFF(
            'day', previous_week_start, week_start
        ) = 7

        THEN ROUND(
            100.0 * (
                total_packages - previous_week_packages
            )
            / NULLIF(previous_week_packages, 0), 2
        )
    END AS wow_package_growth_pct,

    CASE
        WHEN DATE_DIFF(
            'day', previous_week_start, week_start
        ) = 7

        THEN ROUND(
            delivery_success_rate_pct
            - previous_week_delivery_rate_pct, 2
        )
    END AS wow_delivery_change_pp,

    CASE
        WHEN DATE_DIFF(
            'day', previous_week_start, week_start
        ) = 7

        THEN ROUND(
            100.0 * (
                non_delivered_packages
                - previous_week_exceptions
            )
            / NULLIF(previous_week_exceptions, 0), 2
        )
    END AS wow_exception_growth_pct,

    CASE
        WHEN previous_week_start IS NULL
            THEN 'No Previous Week'

        WHEN DATE_DIFF(
            'day', previous_week_start, week_start
        ) != 7
            THEN 'Non-Consecutive Week'

        WHEN delivery_success_rate_pct IS NULL
          OR previous_week_delivery_rate_pct IS NULL
            THEN 'Insufficient Data'

        WHEN delivery_success_rate_pct
            > previous_week_delivery_rate_pct
            THEN 'Improving'

        WHEN delivery_success_rate_pct
            < previous_week_delivery_rate_pct
            THEN 'Declining'

        ELSE 'Stable'

    END AS delivery_trend,

    CASE
        WHEN observed_days = 7
            THEN 'Seven Observed Days'

        ELSE 'Fewer Than Seven Observed Days'

    END AS week_coverage_status

FROM weekly_comparison;
