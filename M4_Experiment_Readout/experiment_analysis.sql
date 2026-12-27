-- ============================================================================
-- M4 – EXPERIMENT READOUT SQL (Zippto Night Owl v1.1)
-- Experiment: Night Free Delivery (free_delivery vs control)
-- Unit of Analysis: Assigned Customer (N = 42,000; 21,098 treatment, 20,902 control)
-- Database: data/processed/zippto_night_owl.db (SQLite)
-- ============================================================================

-- [M4_1_randomization_balance]
-- Pre-launch (Weeks 1-8, before 2026-09-28 00:00 IST) randomization balance by group
WITH pre_launch_user AS (
    SELECT
        customer_id,
        COUNT(*) AS pre_orders,
        SUM(gmv) AS pre_gmv,
        SUM(net_revenue) AS pre_net_rev,
        SUM(discount) AS pre_discount,
        SUM(refund_gmv) AS pre_refund_gmv
    FROM orders_delivered
    WHERE since_launch = 0
    GROUP BY customer_id
)
SELECT
    ea.experiment_group,
    COUNT(*) AS assigned_users,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM experiment_assignment), 2) AS user_share_pct,
    ROUND(AVG(julianday('2026-09-28') - julianday(c.signup_date)), 2) AS avg_tenure_days,
    ROUND(100.0 * AVG(CASE WHEN COALESCE(p.pre_orders, 0) > 0 THEN 1.0 ELSE 0.0 END), 2) AS pre_active_pct,
    ROUND(AVG(COALESCE(p.pre_orders, 0)), 4) AS avg_pre_orders,
    ROUND(AVG(COALESCE(p.pre_gmv, 0.0)), 2) AS avg_pre_gmv_inr,
    ROUND(AVG(COALESCE(p.pre_net_rev, 0.0)), 2) AS avg_pre_net_rev_inr,
    ROUND(AVG(COALESCE(p.pre_discount, 0.0)), 2) AS avg_pre_discount_inr,
    ROUND(AVG(COALESCE(p.pre_refund_gmv, 0.0)), 2) AS avg_pre_refund_inr
FROM experiment_assignment ea
JOIN customers c ON ea.customer_id = c.customer_id
LEFT JOIN pre_launch_user p ON ea.customer_id = p.customer_id
GROUP BY ea.experiment_group
ORDER BY ea.experiment_group DESC;


-- [M4_2_experiment_core_metrics]
-- Post-launch (Weeks 9-16) experiment performance aggregated at assigned-user level
WITH user_post AS (
    SELECT
        ea.customer_id,
        ea.experiment_group,
        COALESCE(a.all_orders, 0) AS all_orders,
        COALESCE(a.all_gmv, 0.0) AS all_gmv,
        COALESCE(a.all_net_rev, 0.0) AS all_net_rev,
        COALESCE(a.all_var_cm, 0.0) AS all_var_cm,
        COALESCE(a.all_cm, 0.0) AS all_cm,
        COALESCE(n.night_orders, 0) AS night_orders,
        COALESCE(n.night_gmv, 0.0) AS night_gmv,
        COALESCE(n.night_net_rev, 0.0) AS night_net_rev,
        COALESCE(n.night_var_cm, 0.0) AS night_var_cm,
        COALESCE(n.night_cm, 0.0) AS night_cm
    FROM experiment_assignment ea
    LEFT JOIN (
        SELECT
            customer_id,
            COUNT(*) AS all_orders,
            SUM(gmv) AS all_gmv,
            SUM(net_revenue) AS all_net_rev,
            SUM(variable_cm) AS all_var_cm,
            SUM(contribution_margin) AS all_cm
        FROM orders_delivered
        WHERE since_launch = 1
        GROUP BY customer_id
    ) a ON ea.customer_id = a.customer_id
    LEFT JOIN (
        SELECT
            customer_id,
            COUNT(*) AS night_orders,
            SUM(gmv) AS night_gmv,
            SUM(net_revenue) AS night_net_rev,
            SUM(variable_cm) AS night_var_cm,
            SUM(contribution_margin) AS night_cm
        FROM orders_delivered
        WHERE since_launch = 1 AND is_night = 1
        GROUP BY customer_id
    ) n ON ea.customer_id = n.customer_id
)
SELECT
    experiment_group,
    COUNT(*) AS assigned_users,
    ROUND(100.0 * AVG(CASE WHEN night_orders > 0 THEN 1.0 ELSE 0.0 END), 2) AS night_conversion_pct,
    ROUND(100.0 * AVG(CASE WHEN all_orders > 0 THEN 1.0 ELSE 0.0 END), 2) AS overall_conversion_pct,
    ROUND(AVG(all_orders), 4) AS orders_per_user,
    ROUND(AVG(night_orders), 4) AS night_orders_per_user,
    ROUND(SUM(night_gmv) / SUM(night_orders), 2) AS night_aov_inr,
    ROUND(SUM(all_gmv) / SUM(all_orders), 2) AS overall_aov_inr,
    ROUND(AVG(night_net_rev), 2) AS night_net_rev_per_user_inr,
    ROUND(AVG(all_net_rev), 2) AS overall_net_rev_per_user_inr,
    ROUND(AVG(night_var_cm), 2) AS night_var_cm_per_user_inr,
    ROUND(AVG(night_cm), 2) AS night_cm_per_user_inr,
    ROUND(AVG(all_cm), 2) AS overall_cm_per_user_inr,
    ROUND(SUM(night_cm) / SUM(night_orders), 2) AS night_cm_per_order_inr,
    ROUND(SUM(all_cm) / SUM(all_orders), 2) AS overall_cm_per_order_inr
FROM user_post
GROUP BY experiment_group
ORDER BY experiment_group DESC;


-- [M4_3_weekly_novelty_analysis]
-- Week-by-week (Weeks 9-16) night orders per assigned user, lift, and margin decay
WITH grp_sizes AS (
    SELECT experiment_group, COUNT(*) AS n_users
    FROM experiment_assignment
    GROUP BY experiment_group
),
wk_grp AS (
    SELECT
        od.week_num,
        MIN(od.order_date_ist) AS week_start_date,
        od.experiment_group,
        COUNT(*) AS night_orders,
        COUNT(DISTINCT od.customer_id) AS active_night_users,
        SUM(od.gmv) AS night_gmv,
        SUM(od.net_revenue) AS night_net_rev,
        SUM(od.variable_cm) AS night_var_cm,
        SUM(od.contribution_margin) AS night_cm
    FROM orders_delivered od
    WHERE od.since_launch = 1 AND od.is_night = 1
    GROUP BY od.week_num, od.experiment_group
)
SELECT
    t.week_num,
    t.week_start_date,
    t.night_orders AS treat_night_orders,
    c.night_orders AS ctrl_night_orders,
    ROUND(1.0 * t.night_orders / gt.n_users, 4) AS treat_orders_per_user,
    ROUND(1.0 * c.night_orders / gc.n_users, 4) AS ctrl_orders_per_user,
    ROUND(100.0 * (1.0 * t.night_orders / gt.n_users - 1.0 * c.night_orders / gc.n_users)
          / (1.0 * c.night_orders / gc.n_users), 2) AS lift_pct,
    ROUND(t.night_cm, 2) AS treat_night_cm_inr,
    ROUND(c.night_cm, 2) AS ctrl_night_cm_inr,
    ROUND(t.night_cm / gt.n_users - c.night_cm / gc.n_users, 2) AS cm_diff_per_user_inr
FROM wk_grp t
JOIN wk_grp c ON t.week_num = c.week_num AND t.experiment_group = 'free_delivery' AND c.experiment_group = 'control'
JOIN grp_sizes gt ON gt.experiment_group = 'free_delivery'
JOIN grp_sizes gc ON gc.experiment_group = 'control'
ORDER BY t.week_num;


-- [M4_4_city_heterogeneity]
-- Experiment night impact broken down by city
WITH city_grp_users AS (
    SELECT c.city, ea.experiment_group, COUNT(*) AS assigned_users
    FROM experiment_assignment ea
    JOIN customers c ON ea.customer_id = c.customer_id
    GROUP BY c.city, ea.experiment_group
),
city_night AS (
    SELECT
        city,
        experiment_group,
        COUNT(*) AS night_orders,
        SUM(net_revenue) AS night_net_rev,
        SUM(variable_cm) AS night_var_cm,
        SUM(contribution_margin) AS night_cm
    FROM orders_delivered
    WHERE since_launch = 1 AND is_night = 1
    GROUP BY city, experiment_group
)
SELECT
    t_u.city,
    t_n.night_orders AS treat_orders,
    c_n.night_orders AS ctrl_orders,
    ROUND(1.0 * t_n.night_orders / t_u.assigned_users, 4) AS treat_orders_per_user,
    ROUND(1.0 * c_n.night_orders / c_u.assigned_users, 4) AS ctrl_orders_per_user,
    ROUND(100.0 * (1.0 * t_n.night_orders / t_u.assigned_users - 1.0 * c_n.night_orders / c_u.assigned_users)
          / (1.0 * c_n.night_orders / c_u.assigned_users), 2) AS lift_pct,
    ROUND(t_n.night_cm / t_n.night_orders, 2) AS treat_cm_per_order,
    ROUND(c_n.night_cm / c_n.night_orders, 2) AS ctrl_cm_per_order
FROM city_grp_users t_u
JOIN city_grp_users c_u ON t_u.city = c_u.city AND t_u.experiment_group = 'free_delivery' AND c_u.experiment_group = 'control'
JOIN city_night t_n ON t_u.city = t_n.city AND t_n.experiment_group = 'free_delivery'
JOIN city_night c_n ON c_u.city = c_n.city AND c_n.experiment_group = 'control'
ORDER BY ctrl_cm_per_order DESC;
