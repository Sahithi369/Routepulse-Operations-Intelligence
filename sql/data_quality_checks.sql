
WITH quality_checks AS (

    SELECT
        'Duplicate route IDs' AS check_name,
        COUNT(*) - COUNT(DISTINCT route_id) AS failed_records
    FROM routes

    UNION ALL

    SELECT
        'Duplicate stop keys',
        COUNT(*)
    FROM (
        SELECT route_id, stop_id
        FROM stops
        GROUP BY route_id, stop_id
        HAVING COUNT(*) > 1
    )

    UNION ALL

    SELECT
        'Duplicate package keys',
        COUNT(*)
    FROM (
        SELECT route_id, stop_id, package_id
        FROM packages
        GROUP BY route_id, stop_id, package_id
        HAVING COUNT(*) > 1
    )

    UNION ALL

    SELECT
        'Stops without matching routes',
        COUNT(*)
    FROM stops s
    LEFT JOIN routes r
        ON s.route_id = r.route_id
    WHERE r.route_id IS NULL

    UNION ALL

    SELECT
        'Packages without matching stops',
        COUNT(*)
    FROM packages p
    LEFT JOIN stops s
        ON p.route_id = s.route_id
        AND p.stop_id = s.stop_id
    WHERE s.stop_id IS NULL

    UNION ALL

    SELECT
        'Missing route identifiers',
        COUNT(*)
    FROM routes
    WHERE route_id IS NULL

    UNION ALL

    SELECT
        'Missing stop identifiers',
        COUNT(*)
    FROM stops
    WHERE route_id IS NULL
       OR stop_id IS NULL

    UNION ALL

    SELECT
        'Missing package identifiers',
        COUNT(*)
    FROM packages
    WHERE route_id IS NULL
       OR stop_id IS NULL
       OR package_id IS NULL

    UNION ALL

    SELECT
        'Invalid vehicle capacity',
        COUNT(*)
    FROM routes
    WHERE vehicle_capacity_cm3 <= 0
       OR vehicle_capacity_cm3 IS NULL

    UNION ALL

    SELECT
        'Missing or invalid package dimensions',
        COUNT(*)
    FROM packages
    WHERE package_volume_cm3 IS NULL
       OR package_volume_cm3 <= 0

    UNION ALL

    SELECT
        'Invalid planned service time',
        COUNT(*)
    FROM packages
    WHERE planned_service_time_seconds < 0
       OR planned_service_time_seconds IS NULL

    UNION ALL

    SELECT
        'Invalid delivery status',
        COUNT(*)
    FROM packages
    WHERE scan_status NOT IN (
        'DELIVERED',
        'DELIVERY_ATTEMPTED',
        'REJECTED'
    )
    OR scan_status IS NULL

    UNION ALL

    SELECT
        'Routes without exactly one station stop',
        COUNT(*)
    FROM (
        SELECT r.route_id
        FROM routes r
        LEFT JOIN stops s
            ON r.route_id = s.route_id
        GROUP BY r.route_id
        HAVING COUNT(*) FILTER (
            WHERE s.stop_type = 'Station'
        ) <> 1
    )

)

SELECT
    check_name,
    failed_records,
    CASE
        WHEN failed_records = 0 THEN 'PASS'
        WHEN check_name =
            'Missing or invalid package dimensions'
            THEN 'WARNING'
        ELSE 'FAIL'
    END AS validation_status

FROM quality_checks;
