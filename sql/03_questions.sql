-- The 12 business questions. src/build.py runs each block and saves the result.

-- Q1: Delivered orders after cleaning (all 16 weeks)
SELECT count(*) AS delivered_orders FROM fact_orders;

-- Q2: Net GMV by city since launch, ranked
SELECT rank() OVER (ORDER BY sum(gmv - refund_amount) DESC) AS rank, city,
       round(sum(gmv), 2) AS gmv, round(sum(refund_amount), 2) AS refunds,
       round(sum(gmv - refund_amount), 2) AS net_gmv
FROM fact_orders WHERE since_launch GROUP BY city ORDER BY rank;

-- Q3: Night share of orders since launch (%)
SELECT count(*) FILTER (is_night) AS night_orders, count(*) AS all_orders,
       round(100.0 * count(*) FILTER (is_night) / count(*), 2) AS night_share_pct
FROM fact_orders WHERE since_launch;

-- Q4: Average order value (GMV), night and day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, round(avg(gmv), 2) AS aov
FROM fact_orders WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q5: On-time %, night and day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * avg(CAST(on_time AS INTEGER)), 2) AS on_time_pct
FROM fact_orders WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q6: Contribution margin per order, night and day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(avg(margin), 2) AS margin_per_order, round(sum(margin), 0) AS total_margin
FROM fact_orders WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q7: City with the most negative margin per night order
SELECT city, round(avg(margin), 2) AS margin_per_night_order
FROM fact_orders WHERE since_launch AND is_night GROUP BY city ORDER BY margin_per_night_order;

-- Q8: Night repeat rate (%)
SELECT count(*) AS night_customers, count(*) FILTER (n >= 2) AS repeat_customers,
       round(100.0 * count(*) FILTER (n >= 2) / count(*), 2) AS repeat_rate_pct
FROM (SELECT customer_id, count(*) AS n FROM fact_orders WHERE since_launch AND is_night GROUP BY customer_id);

-- Q9: Refund rate (refunded GMV as % of GMV), night and day, since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       round(100.0 * sum(refund_amount) / sum(gmv), 2) AS refund_rate_pct
FROM fact_orders WHERE since_launch GROUP BY is_night ORDER BY is_night DESC;

-- Q10: Duplicate order rows removed
SELECT count(*) - count(DISTINCT order_id) AS duplicate_rows_removed FROM raw_orders;

-- Q11: Raw rows with UTC timestamps
SELECT count(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- Q12: Night orders per assigned user and % lift
WITH g AS (
    SELECT e.experiment_group, count(DISTINCT e.customer_id) AS assigned_users, count(f.order_id) AS night_orders
    FROM raw_experiment e
    LEFT JOIN fact_orders f ON f.customer_id = e.customer_id AND f.is_night AND f.since_launch
    GROUP BY e.experiment_group)
SELECT experiment_group, assigned_users, night_orders,
       round(night_orders / assigned_users, 4) AS orders_per_user,
       round(100.0 * ((night_orders / assigned_users)
             / max(night_orders / assigned_users) FILTER (experiment_group = 'control') OVER () - 1), 2) AS lift_vs_control_pct
FROM g ORDER BY experiment_group DESC;
