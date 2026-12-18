
-- RoutePulse Operations Intelligence
-- Route-level KPI engine
-- Grain: One record per delivery route

CREATE OR REPLACE VIEW route_metrics AS

WITH stop_summary AS (

    SELECT
        route_id,
        COUNT(*) AS total_stops,

        COUNT(*) FILTER (
            WHERE stop_type = 'Dropoff'
        ) AS dropoff_stops

    FROM stops
    GROUP BY route_id

),

package_summary AS (

    SELECT
        route_id,
        COUNT(*) AS total_packages,

        COUNT(*) FILTER (
            WHERE scan_status = 'DELIVERED'
        ) AS delivered_packages,

        COUNT(*) FILTER (
            WHERE scan_status = 'DELIVERY_ATTEMPTED'
        ) AS attempted_packages,

        COUNT(*) FILTER (
            WHERE scan_status = 'REJECTED'
        ) AS rejected_packages,

        SUM(package_volume_cm3) AS known_package_volume_cm3,

        COUNT(*) FILTER (
            WHERE package_volume_cm3 IS NULL
        ) AS missing_volume_packages,

        SUM(planned_service_time_seconds)
            AS total_planned_service_seconds,

        COUNT(*) FILTER (
            WHERE window_start_utc IS NOT NULL
              AND window_end_utc IS NOT NULL
        ) AS packages_with_time_windows

    FROM packages
    GROUP BY route_id

)

SELECT
    r.route_id,
    r.station_code,
    r.route_date,

    CAST(DATE_TRUNC('week', r.route_date) AS DATE)
        AS week_start,

    r.route_score,
    r.vehicle_capacity_cm3,

    COALESCE(s.total_stops, 0) AS total_stops,
    COALESCE(s.dropoff_stops, 0) AS dropoff_stops,

    COALESCE(p.total_packages, 0) AS total_packages,
    COALESCE(p.delivered_packages, 0) AS delivered_packages,
    COALESCE(p.attempted_packages, 0) AS attempted_packages,
    COALESCE(p.rejected_packages, 0) AS rejected_packages,

    COALESCE(p.attempted_packages, 0)
        + COALESCE(p.rejected_packages, 0)
        AS non_delivered_packages,

    ROUND(
        100.0 * p.delivered_packages
        / NULLIF(p.total_packages, 0), 2
    ) AS delivery_success_rate_pct,

    ROUND(
        100.0 * p.attempted_packages
        / NULLIF(p.total_packages, 0), 2
    ) AS delivery_attempt_rate_pct,

    ROUND(
        100.0 * p.rejected_packages
        / NULLIF(p.total_packages, 0), 2
    ) AS rejection_rate_pct,

    ROUND(
        1.0 * p.total_packages
        / NULLIF(s.dropoff_stops, 0), 2
    ) AS packages_per_dropoff,

    p.known_package_volume_cm3,

    COALESCE(p.missing_volume_packages, 0)
        AS missing_volume_packages,

    ROUND(
        100.0 * p.known_package_volume_cm3
        / NULLIF(r.vehicle_capacity_cm3, 0), 2
    ) AS estimated_volume_utilization_pct,

    ROUND(
        p.total_planned_service_seconds / 60.0, 2
    ) AS planned_service_minutes,

    COALESCE(p.packages_with_time_windows, 0)
        AS packages_with_time_windows,

    ROUND(
        100.0 * p.packages_with_time_windows
        / NULLIF(p.total_packages, 0), 2
    ) AS time_window_coverage_pct

FROM routes r

LEFT JOIN stop_summary s
    ON r.route_id = s.route_id

LEFT JOIN package_summary p
    ON r.route_id = p.route_id;
