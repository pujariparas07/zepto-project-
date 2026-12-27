-- ============================================================================
-- M3 – THE 12 BUSINESS QUESTIONS (Zippto Night Owl v1.1)
-- Database: data/processed/zippto_night_owl.db (SQLite)
-- All 12 queries execute directly against the SQLite database built from raw data.
-- Definitions:
--   - Night        : 00:00-03:59 IST (order_hour_ist IN (0, 1, 2, 3))
--   - Day          : All other hours (06:00-23:59 IST)
--   - Since Launch : created_at >= '2026-09-28 00:00:00' IST (Weeks 9-16, 56 days)
--   - Cleaned Data : Delivered orders only, duplicates & test orders removed,
--                    city spellings standardized, timestamps converted to IST.
--   - Refunds      : Negative-GMV rows linked via base_order_id to parent order_id.
-- ============================================================================

-- [Q1] How many delivered orders are there after cleaning across all 16 weeks?
SELECT
    COUNT(*) AS delivered_orders_all_16_weeks
FROM orders_delivered;


-- [Q2] What is Net GMV (GMV minus refunds) by city since launch, ranked highest to lowest?
WITH parent_refunds AS (
    SELECT
        base_order_id AS order_id,
        SUM(-gmv) AS refunded_gmv
    FROM refunds_cleaned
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
WHERE od.since_launch = 1
GROUP BY od.city
ORDER BY net_gmv_inr DESC;


-- [Q3] What percentage of orders since launch are night orders?
SELECT
    SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) AS night_orders_since_launch,
    COUNT(*) AS total_orders_since_launch,
    ROUND(100.0 * SUM(CASE WHEN is_night = 1 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_order_share_pct
FROM orders_delivered
WHERE since_launch = 1;


-- [Q4] What is the average order value (GMV) of night orders and day orders since launch?
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS order_period,
    COUNT(*) AS delivered_orders,
    ROUND(SUM(gmv), 2) AS total_gmv_inr,
    ROUND(AVG(gmv), 2) AS aov_gmv_inr
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- [Q5] What is the on-time delivery percentage for night and day orders since launch?
-- An order is on time if delivered_minutes <= promised_minutes.
SELECT
    CASE WHEN is_night = 1 THEN 'Night' ELSE 'Day' END AS order_period,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN delivered_minutes <= promised_minutes THEN 1 ELSE 0 END) AS on_time_orders,
    ROUND(100.0 * AVG(CASE WHEN delivered_minutes <= promised_minutes THEN 1.0 ELSE 0.0 END), 2) AS on_time_pct
FROM orders_delivered
WHERE since_launch = 1
GROUP BY is_night
ORDER BY is_night DESC;


-- [Q6] What is contribution margin per order for night and day orders since launch,
-- after discounts, rider costs, packaging costs and night store costs?
-- Explicitly builds the full 16 night-enabled stores x 56 nights calendar grid to capture zero-order store-nights.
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
        SUM(cs.night_store_cost_per_store_per_night_inr) AS total_night_store_cost_inr
    FROM stores s
    CROSS JOIN launch_dates d
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
),
period_economics AS (
    SELECT
        od.is_night,
        COUNT(*) AS orders,
        SUM(cs.gross_margin_on_goods * (od.gmv - od.discount) + od.delivery_fee) AS net_revenue,
        SUM(rc.rider_cost_per_order) AS rider_cost,
        SUM(cs.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered od
    JOIN cost_rider_by_hour rc ON od.order_hour_ist = rc.hour
    CROSS JOIN cost_sheet cs
    WHERE od.since_launch = 1
    GROUP BY od.is_night
)
SELECT
    CASE WHEN pe.is_night = 1 THEN 'Night' ELSE 'Day' END AS order_period,
    pe.orders,
    ROUND(pe.net_revenue, 2) AS net_revenue_inr,
    ROUND(pe.rider_cost, 2) AS rider_cost_inr,
    ROUND(pe.packaging_cost, 2) AS packaging_cost_inr,
    ROUND(CASE WHEN pe.is_night = 1 THEN fn.total_night_store_cost_inr ELSE 0.0 END, 2) AS night_store_cost_inr,
    ROUND(
        pe.net_revenue - pe.rider_cost - pe.packaging_cost
        - CASE WHEN pe.is_night = 1 THEN fn.total_night_store_cost_inr ELSE 0.0 END, 2
    ) AS total_cm_inr,
    ROUND(
        (pe.net_revenue - pe.rider_cost - pe.packaging_cost
         - CASE WHEN pe.is_night = 1 THEN fn.total_night_store_cost_inr ELSE 0.0 END) / pe.orders, 2
    ) AS cm_per_order_inr
FROM period_economics pe
CROSS JOIN fixed_night_store_cost fn
ORDER BY pe.is_night DESC;


-- [Q7] Which city has the most negative contribution margin per night order?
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
        SUM(cs.night_store_cost_per_store_per_night_inr) AS night_store_cost_inr
    FROM stores s
    CROSS JOIN launch_dates d
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
    GROUP BY s.city
),
city_night_orders AS (
    SELECT
        od.city,
        COUNT(*) AS night_orders,
        SUM(cs.gross_margin_on_goods * (od.gmv - od.discount) + od.delivery_fee) AS net_revenue,
        SUM(rc.rider_cost_per_order) AS rider_cost,
        SUM(cs.packaging_cost_per_order) AS packaging_cost
    FROM orders_delivered od
    JOIN cost_rider_by_hour rc ON od.order_hour_ist = rc.hour
    CROSS JOIN cost_sheet cs
    WHERE od.since_launch = 1 AND od.is_night = 1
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
    ROUND((cno.net_revenue - cno.rider_cost - cno.packaging_cost - cfc.night_store_cost_inr) / cno.night_orders, 2) AS night_cm_per_order_inr
FROM city_night_orders cno
JOIN city_fixed_cost cfc ON cno.city = cfc.city
ORDER BY night_cm_per_order_inr ASC;


-- [Q8] Night repeat rate: Among customers who placed >=1 night order since launch,
-- what percentage placed 2 or more night orders?
WITH customer_night_counts AS (
    SELECT
        customer_id,
        COUNT(*) AS night_order_count
    FROM orders_delivered
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY customer_id
)
SELECT
    COUNT(*) AS customers_with_night_orders,
    SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) AS repeat_night_customers,
    ROUND(100.0 * SUM(CASE WHEN night_order_count >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS night_repeat_rate_pct
FROM customer_night_counts;


-- [Q9] What is the refund rate (refunded GMV as % of GMV) for night and day orders since launch?
-- Refunds are linked via base_order_id to their parent delivered order to avoid the +6h refund timestamp offset.
WITH parent_refunds AS (
    SELECT
        base_order_id AS order_id,
        SUM(-gmv) AS refunded_gmv
    FROM refunds_cleaned
    GROUP BY base_order_id
)
SELECT
    CASE WHEN od.is_night = 1 THEN 'Night' ELSE 'Day' END AS order_period,
    COUNT(*) AS delivered_orders,
    SUM(CASE WHEN COALESCE(pr.refunded_gmv, 0.0) > 0 THEN 1 ELSE 0 END) AS refunded_orders,
    ROUND(SUM(od.gmv), 2) AS gross_gmv_inr,
    ROUND(SUM(COALESCE(pr.refunded_gmv, 0.0)), 2) AS refunded_gmv_inr,
    ROUND(100.0 * SUM(COALESCE(pr.refunded_gmv, 0.0)) / SUM(od.gmv), 2) AS refund_rate_gmv_pct
FROM orders_delivered od
LEFT JOIN parent_refunds pr ON od.order_id = pr.order_id
WHERE od.since_launch = 1
GROUP BY od.is_night
ORDER BY od.is_night DESC;


-- [Q10] How many duplicate order rows were removed?
SELECT
    COUNT(*) AS raw_total_rows,
    COUNT(DISTINCT order_id) AS unique_order_ids,
    COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows_removed
FROM raw_orders;


-- [Q11] How many raw rows have timestamps stamped in UTC?
SELECT
    COUNT(*) AS raw_total_rows,
    SUM(CASE WHEN TRIM(created_at) LIKE '%Z' THEN 1 ELSE 0 END) AS utc_timestamp_rows,
    ROUND(100.0 * SUM(CASE WHEN TRIM(created_at) LIKE '%Z' THEN 1 ELSE 0 END) / COUNT(*), 2) AS utc_share_pct
FROM raw_orders;


-- [Q12] Experiment: Calculate night orders per assigned user in the free-delivery and control groups
-- since launch, and calculate the percentage lift.
WITH user_night_orders AS (
    SELECT
        ea.customer_id,
        ea.experiment_group,
        COALESCE(n.night_orders, 0) AS night_orders
    FROM experiment_assignment ea
    LEFT JOIN (
        SELECT customer_id, COUNT(*) AS night_orders
        FROM orders_delivered
        WHERE since_launch = 1 AND is_night = 1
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
