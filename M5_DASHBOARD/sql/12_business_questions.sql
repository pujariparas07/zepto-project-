-- ============================================================================
-- ZIPTTO INTELLIGENCE — 12 Business Questions (Dashboard In-Memory SQLite)
-- Schema matches M5_DASHBOARD/data_engine.py tables built from data/CLEAN/*.csv
-- ============================================================================

-- Q1: How many delivered orders are there after cleaning across all 16 weeks?
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered;

-- Q2: What is Net GMV (GMV minus refunds) by city since launch, ranked highest to lowest?
WITH parent_refunds AS (
    SELECT
        base_order_id AS order_id,
        SUM(-gmv) AS refunded_gmv
    FROM refunds
    GROUP BY base_order_id
)
SELECT
    RANK() OVER (ORDER BY SUM(od.gmv - COALESCE(pr.refunded_gmv, 0.0)) DESC) AS city_rank,
    od.city,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(od.gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(COALESCE(pr.refunded_gmv, 0.0)), 2) AS refunded_gmv_inr,
    ROUND(SUM(od.gmv - COALESCE(pr.refunded_gmv, 0.0)), 2) AS net_gmv_inr
FROM orders_delivered od
LEFT JOIN parent_refunds pr ON od.order_id = pr.order_id
WHERE od.since_launch = 'True'
GROUP BY od.city
ORDER BY net_gmv_inr DESC;

-- Q3: What percentage of orders since launch are night orders?
SELECT
    SUM(CASE WHEN is_night = 'True' THEN 1 ELSE 0 END) AS night_orders_since_launch,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night = 'True' THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM orders_delivered
WHERE since_launch = 'True';

-- Q4: What is the average order value (GMV) of night orders and day orders since launch?
SELECT
    CASE WHEN is_night = 'True' THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM orders_delivered
WHERE since_launch = 'True'
GROUP BY is_night
ORDER BY is_night DESC;

-- Q5: What is the on-time delivery percentage for night and day orders since launch?
SELECT
    CASE WHEN is_night = 'True' THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM orders_delivered
WHERE since_launch = 'True'
GROUP BY is_night
ORDER BY is_night DESC;

-- Q6: Contribution margin per order for night and day orders since launch
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
fixed_night_store_cost AS (
    SELECT
        COUNT(*) AS total_store_nights,
        COUNT(*) * 2300.0 AS total_night_store_cost_inr
    FROM stores s
    CROSS JOIN launch_dates d
    WHERE s.night_enabled = 'True'
),
period_economics AS (
    SELECT
        od.is_night,
        COUNT(*) AS orders,
        SUM(0.22 * (od.gmv - od.discount) + od.delivery_fee) AS net_revenue,
        SUM(rc.rider_cost_per_order) AS rider_cost,
        SUM(7.0) AS packaging_cost
    FROM orders_delivered od
    JOIN cost_rider_by_hour rc ON od.order_hour_ist = rc.hour
    WHERE od.since_launch = 'True'
    GROUP BY od.is_night
)
SELECT
    CASE WHEN pe.is_night = 'True' THEN 'Night' ELSE 'Day' END AS daypart,
    pe.orders,
    ROUND(pe.net_revenue, 2) AS net_revenue_inr,
    ROUND(pe.rider_cost, 2) AS rider_cost_inr,
    ROUND(pe.packaging_cost, 2) AS packaging_cost_inr,
    ROUND(CASE WHEN pe.is_night = 'True' THEN fn.total_night_store_cost_inr ELSE 0.0 END, 2) AS night_store_cost_inr,
    ROUND(
        pe.net_revenue - pe.rider_cost - pe.packaging_cost
        - CASE WHEN pe.is_night = 'True' THEN fn.total_night_store_cost_inr ELSE 0.0 END, 2
    ) AS total_cm_inr,
    ROUND(
        (pe.net_revenue - pe.rider_cost - pe.packaging_cost
         - CASE WHEN pe.is_night = 'True' THEN fn.total_night_store_cost_inr ELSE 0.0 END) / pe.orders, 2
    ) AS contribution_margin_per_order_inr
FROM period_economics pe
CROSS JOIN fixed_night_store_cost fn
ORDER BY pe.is_night DESC;

-- Q7: Which city has the most negative contribution margin per night order?
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
city_fixed_cost AS (
    SELECT
        s.city,
        COUNT(*) AS store_nights,
        COUNT(*) * 2300.0 AS night_store_cost_inr
    FROM stores s
    CROSS JOIN launch_dates d
    WHERE s.night_enabled = 'True'
    GROUP BY s.city
),
city_night_orders AS (
    SELECT
        od.city,
        COUNT(*) AS night_orders,
        SUM(0.22 * (od.gmv - od.discount) + od.delivery_fee) AS net_revenue,
        SUM(rc.rider_cost_per_order) AS rider_cost,
        SUM(7.0) AS packaging_cost
    FROM orders_delivered od
    JOIN cost_rider_by_hour rc ON od.order_hour_ist = rc.hour
    WHERE od.since_launch = 'True' AND od.is_night = 'True'
    GROUP BY od.city
)
SELECT
    cno.city,
    cno.night_orders,
    cfc.store_nights,
    ROUND(cno.net_revenue, 2) AS net_revenue_inr,
    ROUND(cno.rider_cost + cno.packaging_cost, 2) AS variable_costs_inr,
    ROUND(cfc.night_store_cost_inr, 2) AS night_store_cost_inr,
    ROUND(cno.net_revenue - cno.rider_cost - cno.packaging_cost - cfc.night_store_cost_inr, 2) AS total_night_cm_inr,
    ROUND((cno.net_revenue - cno.rider_cost - cno.packaging_cost - cfc.night_store_cost_inr) / cno.night_orders, 2) AS contribution_margin_per_order_inr
FROM city_night_orders cno
JOIN city_fixed_cost cfc ON cno.city = cfc.city
ORDER BY contribution_margin_per_order_inr ASC;

-- Q8: Night repeat rate among customers with >=1 night order since launch
WITH customer_night_counts AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM orders_delivered
    WHERE since_launch = 'True' AND is_night = 'True'
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_night_orders,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM customer_night_counts;

-- Q9: Refund rate (refunded GMV as % of GMV) for night and day orders since launch
WITH parent_refunds AS (
    SELECT
        base_order_id AS order_id,
        SUM(-gmv) AS refunded_gmv
    FROM refunds
    GROUP BY base_order_id
)
SELECT
    CASE WHEN od.is_night = 'True' THEN 'Night' ELSE 'Day' END AS daypart,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN COALESCE(pr.refunded_gmv, 0.0) > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(od.gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(COALESCE(pr.refunded_gmv, 0.0)), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(COALESCE(pr.refunded_gmv, 0.0)) / SUM(od.gmv), 2) AS refund_rate_gmv_pct
FROM orders_delivered od
LEFT JOIN parent_refunds pr ON od.order_id = pr.order_id
WHERE od.since_launch = 'True'
GROUP BY od.is_night
ORDER BY od.is_night DESC;

-- Q10: How many duplicate order rows were removed?
SELECT
    COUNT(*) AS raw_total_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;

-- Q11: How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_total_rows,
    SUM(CASE WHEN TRIM(created_at) LIKE '%Z' THEN 1 ELSE 0 END) AS utc_timestamp_rows,
    ROUND(100.0 * SUM(CASE WHEN TRIM(created_at) LIKE '%Z' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders;

-- Q12: Experiment: Night orders per assigned user in free_delivery vs control since launch
WITH user_night_orders AS (
    SELECT
        ea.customer_id,
        ea.experiment_group,
        COALESCE(n.night_orders, 0) AS night_orders
    FROM experiment_assignment ea
    LEFT JOIN (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_delivered
        WHERE since_launch = 'True' AND is_night = 'True'
        GROUP BY customer_id
    ) n ON ea.customer_id = n.customer_id
),
group_summary AS (
    SELECT
        experiment_group,
        COUNT(*) AS assigned_users,
        SUM(night_orders) AS total_night_orders,
        1.0 * SUM(night_orders) / COUNT(*) AS night_orders_per_user
    FROM user_night_orders
    GROUP BY experiment_group
)
SELECT
    t.assigned_users AS free_delivery_users,
    t.total_night_orders AS free_delivery_night_orders,
    ROUND(t.night_orders_per_user, 4) AS free_delivery_orders_per_user,
    c.assigned_users AS control_users,
    c.total_night_orders AS control_night_orders,
    ROUND(c.night_orders_per_user, 4) AS control_orders_per_user,
    ROUND(t.night_orders_per_user - c.night_orders_per_user, 4) AS absolute_diff,
    ROUND(100.0 * (t.night_orders_per_user - c.night_orders_per_user) / c.night_orders_per_user, 2) AS pct_lift
FROM group_summary t
JOIN group_summary c
  ON t.experiment_group = 'free_delivery' AND c.experiment_group = 'control';
