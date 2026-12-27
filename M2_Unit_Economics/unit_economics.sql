-- ============================================================================
-- M2 – UNIT ECONOMICS ANALYSIS (Zippto Night Owl v1.1)
-- Database: data/processed/zippto_night_owl.db (SQLite)
-- Scope: Cleaned, delivered orders since launch (>= 2026-09-28 00:00:00 IST)
-- Cost Sheet:
--   Net Revenue       = 0.22 * (GMV - Discount) + Delivery Fee
--   Rider Cost        = Hourly rate from cost_rider_by_hour (Rs 58 night, Rs 34-42 day)
--   Packaging Cost    = Rs 7.00 / order
--   Night Store Cost  = Rs 2,300 / night-enabled store / night (16 stores x 56 nights)
--                       computed via full calendar cross-join to capture zero-order store-nights.
-- ============================================================================

-- [M2_1_night_vs_day_margin]
-- Full contribution margin waterfall: Night (00:00-04:00 IST) vs Day (all other hours) since launch
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
all_store_nights AS (
    SELECT
        s.store_id,
        s.city,
        d.order_date_ist,
        cs.night_store_cost_per_store_per_night_inr AS store_night_cost
    FROM stores s
    CROSS JOIN launch_dates d
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
),
total_fixed_night_cost AS (
    SELECT
        COUNT(*) AS total_store_nights,
        SUM(store_night_cost) AS total_night_store_cost
    FROM all_store_nights
),
zero_order_audit AS (
    SELECT
        COUNT(*) AS total_store_nights,
        SUM(CASE WHEN COALESCE(o.ord_cnt, 0) = 0 THEN 1 ELSE 0 END) AS zero_order_store_nights
    FROM all_store_nights asn
    LEFT JOIN (
        SELECT store_id, order_date_ist, COUNT(*) AS ord_cnt
        FROM orders_delivered
        WHERE since_launch = 1 AND is_night = 1
        GROUP BY store_id, order_date_ist
    ) o
      ON asn.store_id = o.store_id AND asn.order_date_ist = o.order_date_ist
),
period_agg AS (
    SELECT
        CASE WHEN od.is_night = 1 THEN 'Night (00:00-04:00 IST)' ELSE 'Day (06:00-24:00 IST)' END AS period,
        od.is_night,
        COUNT(*) AS orders,
        ROUND(SUM(od.gmv), 2) AS total_gmv,
        ROUND(SUM(od.refund_gmv), 2) AS total_refund_gmv,
        ROUND(SUM(od.net_gmv), 2) AS total_net_gmv,
        ROUND(SUM(od.discount), 2) AS total_discounts,
        ROUND(SUM(od.gmv - od.discount), 2) AS gmv_after_discounts,
        ROUND(SUM(cs.gross_margin_on_goods * (od.gmv - od.discount)), 2) AS gross_margin_goods,
        ROUND(SUM(od.delivery_fee), 2) AS total_delivery_fee,
        ROUND(SUM(cs.gross_margin_on_goods * (od.gmv - od.discount) + od.delivery_fee), 2) AS net_revenue,
        ROUND(SUM(rc.rider_cost_per_order), 2) AS total_rider_cost,
        ROUND(SUM(cs.packaging_cost_per_order), 2) AS total_packaging_cost
    FROM orders_delivered od
    JOIN cost_rider_by_hour rc ON od.order_hour_ist = rc.hour
    CROSS JOIN cost_sheet cs
    WHERE od.since_launch = 1
    GROUP BY od.is_night
)
SELECT
    p.period,
    p.orders,
    p.total_gmv,
    p.total_refund_gmv,
    p.total_net_gmv,
    p.total_discounts,
    p.gmv_after_discounts,
    p.gross_margin_goods,
    p.total_delivery_fee,
    p.net_revenue,
    p.total_rider_cost,
    p.total_packaging_cost,
    CASE WHEN p.is_night = 1 THEN tf.total_night_store_cost ELSE 0.0 END AS total_night_store_cost,
    CASE WHEN p.is_night = 1 THEN za.total_store_nights ELSE 0 END AS store_nights,
    CASE WHEN p.is_night = 1 THEN za.zero_order_store_nights ELSE 0 END AS zero_order_store_nights,
    ROUND(p.net_revenue - p.total_rider_cost - p.total_packaging_cost, 2) AS variable_cm_total,
    ROUND((p.net_revenue - p.total_rider_cost - p.total_packaging_cost) / p.orders, 2) AS variable_cm_per_order,
    ROUND(
        p.net_revenue - p.total_rider_cost - p.total_packaging_cost
        - CASE WHEN p.is_night = 1 THEN tf.total_night_store_cost ELSE 0.0 END, 2
    ) AS total_contribution_margin,
    ROUND(
        (p.net_revenue - p.total_rider_cost - p.total_packaging_cost
        - CASE WHEN p.is_night = 1 THEN tf.total_night_store_cost ELSE 0.0 END) / p.orders, 2
    ) AS cm_per_order,
    ROUND(p.total_gmv / p.orders, 2) AS aov_gmv,
    ROUND(p.net_revenue / p.orders, 2) AS net_revenue_per_order,
    ROUND(p.total_rider_cost / p.orders, 2) AS rider_cost_per_order,
    ROUND(p.total_packaging_cost / p.orders, 2) AS packaging_cost_per_order,
    ROUND(CASE WHEN p.is_night = 1 THEN tf.total_night_store_cost / p.orders ELSE 0.0 END, 2) AS night_store_cost_per_order
FROM period_agg p
CROSS JOIN total_fixed_night_cost tf
CROSS JOIN zero_order_audit za
ORDER BY p.is_night DESC;


-- [M2_2_margin_by_city]
-- City-wise contribution margin performance split by Night vs Day since launch
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
city_store_nights AS (
    SELECT
        s.city,
        COUNT(*) AS store_nights,
        SUM(cs.night_store_cost_per_store_per_night_inr) AS city_night_store_cost
    FROM stores s
    CROSS JOIN launch_dates d
    CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
    GROUP BY s.city
),
city_orders AS (
    SELECT
        od.city,
        CASE WHEN od.is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
        od.is_night,
        COUNT(*) AS orders,
        ROUND(SUM(od.gmv), 2) AS total_gmv,
        ROUND(SUM(od.refund_gmv), 2) AS total_refund_gmv,
        ROUND(SUM(od.net_gmv), 2) AS total_net_gmv,
        ROUND(SUM(od.discount), 2) AS total_discounts,
        ROUND(SUM(od.gmv - od.discount), 2) AS gmv_after_discounts,
        ROUND(SUM(cs.gross_margin_on_goods * (od.gmv - od.discount)), 2) AS gross_margin_goods,
        ROUND(SUM(od.delivery_fee), 2) AS total_delivery_fee,
        ROUND(SUM(cs.gross_margin_on_goods * (od.gmv - od.discount) + od.delivery_fee), 2) AS net_revenue,
        ROUND(SUM(rc.rider_cost_per_order), 2) AS total_rider_cost,
        ROUND(SUM(cs.packaging_cost_per_order), 2) AS total_packaging_cost
    FROM orders_delivered od
    JOIN cost_rider_by_hour rc ON od.order_hour_ist = rc.hour
    CROSS JOIN cost_sheet cs
    WHERE od.since_launch = 1
    GROUP BY od.city, od.is_night
)
SELECT
    co.city,
    co.period,
    co.orders,
    co.total_gmv,
    co.total_discounts,
    co.gmv_after_discounts,
    co.gross_margin_goods,
    co.total_delivery_fee,
    co.net_revenue,
    co.total_rider_cost,
    co.total_packaging_cost,
    CASE WHEN co.is_night = 1 THEN csn.city_night_store_cost ELSE 0.0 END AS total_night_store_cost,
    ROUND(
        co.net_revenue - co.total_rider_cost - co.total_packaging_cost
        - CASE WHEN co.is_night = 1 THEN csn.city_night_store_cost ELSE 0.0 END, 2
    ) AS total_contribution_margin,
    ROUND(
        (co.net_revenue - co.total_rider_cost - co.total_packaging_cost
        - CASE WHEN co.is_night = 1 THEN csn.city_night_store_cost ELSE 0.0 END) / co.orders, 2
    ) AS cm_per_order,
    ROUND(co.total_gmv / co.orders, 2) AS aov_gmv,
    ROUND(co.net_revenue / co.orders, 2) AS net_revenue_per_order,
    ROUND((co.net_revenue - co.total_rider_cost - co.total_packaging_cost) / co.orders, 2) AS variable_cm_per_order,
    ROUND(CASE WHEN co.is_night = 1 THEN csn.city_night_store_cost / co.orders ELSE 0.0 END, 2) AS night_store_cost_per_order,
    CASE WHEN co.is_night = 1 THEN ROUND(1.0 * co.orders / csn.store_nights, 2) ELSE NULL END AS orders_per_store_night
FROM city_orders co
JOIN city_store_nights csn ON co.city = csn.city
ORDER BY co.is_night DESC, cm_per_order DESC;


-- [M2_3_margin_by_hour]
-- Hour-wise contribution margin since launch (shows BOTH store-night spread and equal-hour capacity allocation)
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
store_night_counts AS (
    SELECT
        s.store_id,
        d.order_date_ist,
        cs.night_store_cost_per_store_per_night_inr AS store_night_cost,
        COALESCE(o.sn_orders, 0) AS sn_orders
    FROM stores s
    CROSS JOIN launch_dates d
    CROSS JOIN cost_sheet cs
    LEFT JOIN (
        SELECT store_id, order_date_ist, COUNT(*) AS sn_orders
        FROM orders_delivered
        WHERE since_launch = 1 AND is_night = 1
        GROUP BY store_id, order_date_ist
    ) o ON s.store_id = o.store_id AND d.order_date_ist = o.order_date_ist
    WHERE s.night_enabled = 1
),
total_nsc AS (
    SELECT SUM(store_night_cost) AS tot_nsc FROM store_night_counts
)
SELECT
    od.order_hour_ist AS hour_ist,
    od.hour_band,
    CASE WHEN od.is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(SUM(od.gmv), 2) AS total_gmv,
    ROUND(SUM(od.discount), 2) AS total_discounts,
    ROUND(SUM(od.gmv - od.discount), 2) AS gmv_after_discounts,
    ROUND(SUM(od.delivery_fee), 2) AS total_delivery_fee,
    ROUND(SUM(od.net_revenue), 2) AS net_revenue,
    ROUND(SUM(od.rider_cost_per_order), 2) AS total_rider_cost,
    ROUND(SUM(od.packaging_cost), 2) AS total_packaging_cost,
    ROUND(SUM(CASE WHEN od.is_night = 1 THEN snc.store_night_cost / snc.sn_orders ELSE 0.0 END), 2) AS night_store_cost_spread,
    ROUND(CASE WHEN od.is_night = 1 THEN tn.tot_nsc / 4.0 ELSE 0.0 END, 2) AS night_store_cost_equal_hr,
    ROUND(SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost), 2) AS variable_cm_total,
    ROUND(
        SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost
            - CASE WHEN od.is_night = 1 THEN snc.store_night_cost / snc.sn_orders ELSE 0.0 END), 2
    ) AS total_cm_spread,
    ROUND(
        SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost
            - CASE WHEN od.is_night = 1 THEN snc.store_night_cost / snc.sn_orders ELSE 0.0 END) / COUNT(*), 2
    ) AS cm_per_order_spread,
    ROUND(
        (SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost)
         - CASE WHEN od.is_night = 1 THEN tn.tot_nsc / 4.0 ELSE 0.0 END) / COUNT(*), 2
    ) AS cm_per_order_equal_hr
FROM orders_delivered od
LEFT JOIN store_night_counts snc
    ON od.store_id = snc.store_id AND od.order_date_ist = snc.order_date_ist AND od.is_night = 1
CROSS JOIN total_nsc tn
WHERE od.since_launch = 1
GROUP BY od.order_hour_ist, od.hour_band, od.is_night
ORDER BY od.order_hour_ist;


-- [M2_4_margin_by_hour_band]
-- Hour-band contribution margin summary since launch
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
total_nsc AS (
    SELECT SUM(cs.night_store_cost_per_store_per_night_inr) AS tot_nsc
    FROM stores s CROSS JOIN launch_dates d CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
)
SELECT
    od.hour_band,
    CASE WHEN od.is_night = 1 THEN 'Night' ELSE 'Day' END AS period,
    COUNT(*) AS orders,
    ROUND(SUM(od.gmv), 2) AS total_gmv,
    ROUND(SUM(od.discount), 2) AS total_discounts,
    ROUND(SUM(od.net_revenue), 2) AS net_revenue,
    ROUND(SUM(od.rider_cost_per_order), 2) AS total_rider_cost,
    ROUND(SUM(od.packaging_cost), 2) AS total_packaging_cost,
    ROUND(CASE WHEN od.is_night = 1 THEN tn.tot_nsc ELSE 0.0 END, 2) AS total_night_store_cost,
    ROUND(
        SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost)
        - CASE WHEN od.is_night = 1 THEN tn.tot_nsc ELSE 0.0 END, 2
    ) AS total_contribution_margin,
    ROUND(
        (SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost)
         - CASE WHEN od.is_night = 1 THEN tn.tot_nsc ELSE 0.0 END) / COUNT(*), 2
    ) AS cm_per_order
FROM orders_delivered od
CROSS JOIN total_nsc tn
WHERE od.since_launch = 1
GROUP BY od.hour_band, od.is_night
ORDER BY MIN(od.order_hour_ist);


-- [M2_5_store_level_night_pnl]
-- Store-level Night Owl P&L across all 16 night-enabled stores (56 nights x Rs 2,300 = Rs 128,800 per store)
WITH RECURSIVE launch_dates(order_date_ist) AS (
    SELECT '2026-09-28'
    UNION ALL
    SELECT date(order_date_ist, '+1 day')
    FROM launch_dates
    WHERE order_date_ist < '2026-11-22'
),
store_fixed AS (
    SELECT
        s.store_id,
        s.city,
        COUNT(*) AS nights_open,
        SUM(cs.night_store_cost_per_store_per_night_inr) AS fixed_store_cost
    FROM stores s CROSS JOIN launch_dates d CROSS JOIN cost_sheet cs
    WHERE s.night_enabled = 1
    GROUP BY s.store_id, s.city
)
SELECT
    sf.city,
    sf.store_id,
    sf.nights_open,
    COUNT(od.order_id) AS night_orders,
    ROUND(1.0 * COUNT(od.order_id) / sf.nights_open, 2) AS avg_orders_per_night,
    ROUND(AVG(od.gmv), 2) AS aov_gmv,
    ROUND(SUM(od.net_revenue), 2) AS net_revenue,
    ROUND(SUM(od.rider_cost_per_order + od.packaging_cost), 2) AS variable_costs,
    sf.fixed_store_cost,
    ROUND(SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost) - sf.fixed_store_cost, 2) AS total_cm,
    ROUND((SUM(od.net_revenue - od.rider_cost_per_order - od.packaging_cost) - sf.fixed_store_cost) / COUNT(od.order_id), 2) AS cm_per_order
FROM store_fixed sf
LEFT JOIN orders_delivered od
    ON sf.store_id = od.store_id AND od.since_launch = 1 AND od.is_night = 1
GROUP BY sf.city, sf.store_id, sf.nights_open, sf.fixed_store_cost
ORDER BY cm_per_order DESC;
