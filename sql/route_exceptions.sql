
-- RoutePulse Operations Intelligence
-- Rule-based operational exception detection
-- Grain: One record per route
-- Thresholds are illustrative, not official Amazon targets

CREATE OR REPLACE VIEW route_exceptions AS

WITH network_thresholds AS (

    SELECT
        QUANTILE_CONT(
            total_packages, 0.90
        ) AS p90_package_workload,

        QUANTILE_CONT(
            planned_service_minutes, 0.90
        ) AS p90_service_workload,

        95.0 AS delivery_rate_threshold,

        100.0 AS volume_utilization_threshold

    FROM route_metrics

),

exception_flags AS (

    SELECT
        r.*,

        t.p90_package_workload,
        t.p90_service_workload,
        t.delivery_rate_threshold,
        t.volume_utilization_threshold,

        CASE
            WHEN r.delivery_success_rate_pct
                < t.delivery_rate_threshold
            THEN 1 ELSE 0
        END AS low_delivery_flag,

        CASE
            WHEN r.estimated_volume_utilization_pct
                > t.volume_utilization_threshold
            THEN 1 ELSE 0
        END AS capacity_exception_flag,

        CASE
            WHEN r.total_packages
                > t.p90_package_workload
            THEN 1 ELSE 0
        END AS high_package_workload_flag,

        CASE
            WHEN r.planned_service_minutes
                > t.p90_service_workload
            THEN 1 ELSE 0
        END AS high_service_workload_flag,

        CASE
            WHEN r.route_score = 'Low'
            THEN 1 ELSE 0
        END AS low_route_score_flag,

        CASE
            WHEN r.missing_volume_packages > 0
            THEN 1 ELSE 0
        END AS missing_dimensions_flag,

        CASE
            WHEN r.delivery_success_rate_pct IS NULL
              OR r.estimated_volume_utilization_pct IS NULL
              OR r.planned_service_minutes IS NULL
              OR r.route_score IS NULL
            THEN 1 ELSE 0
        END AS insufficient_data_flag

    FROM route_metrics r

    CROSS JOIN network_thresholds t

),

exception_scoring AS (

    SELECT
        *,

        low_delivery_flag
        + capacity_exception_flag
        + high_package_workload_flag
        + high_service_workload_flag
        + low_route_score_flag
        + missing_dimensions_flag
            AS exception_count,

        3 * low_delivery_flag
        + 3 * capacity_exception_flag
        + high_package_workload_flag
        + high_service_workload_flag
        + 2 * low_route_score_flag
        + missing_dimensions_flag
            AS priority_score

    FROM exception_flags

),

exception_classification AS (

    SELECT
        *,

        CASE
            WHEN priority_score >= 6
                THEN 'Critical'

            WHEN priority_score >= 3
                THEN 'High'

            WHEN priority_score >= 1
                THEN 'Medium'

            WHEN insufficient_data_flag = 1
                THEN 'Insufficient Data'

            ELSE 'Normal'

        END AS exception_severity,

        CASE
            WHEN exception_count > 0
            THEN 1 ELSE 0
        END AS is_flagged_route

    FROM exception_scoring

)

SELECT
    *,

    CONCAT_WS(
        '; ',

        CASE
            WHEN low_delivery_flag = 1
            THEN 'Review non-delivered package records'
        END,

        CASE
            WHEN capacity_exception_flag = 1
            THEN 'Validate package dimensions and vehicle capacity'
        END,

        CASE
            WHEN high_package_workload_flag = 1
            THEN 'Review package workload allocation'
        END,

        CASE
            WHEN high_service_workload_flag = 1
            THEN 'Review planned service workload'
        END,

        CASE
            WHEN low_route_score_flag = 1
            THEN 'Investigate low dataset route score'
        END,

        CASE
            WHEN missing_dimensions_flag = 1
            THEN 'Review missing package dimensions'
        END,

        CASE
            WHEN insufficient_data_flag = 1
            THEN 'Review incomplete route KPI data'
        END,

        CASE
            WHEN exception_count = 0
             AND insufficient_data_flag = 0
            THEN 'No exception detected by current rules'
        END

    ) AS recommended_action,

    DENSE_RANK() OVER (
        ORDER BY
            priority_score DESC,
            non_delivered_packages DESC
    ) AS investigation_rank

FROM exception_classification;
