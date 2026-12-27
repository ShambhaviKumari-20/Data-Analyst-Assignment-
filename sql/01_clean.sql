-- Raw rows -> one clean row per order. Raw tables are loaded as text by src/build.py.

-- Step 1: type the columns, convert every timestamp to IST, normalise the city.
-- legacy_pos stamps UTC (trailing 'Z'); app stamps IST. IST = UTC + 5h30m.
CREATE OR REPLACE TABLE orders_typed AS
SELECT
    row_no, order_id, customer_id, store_id, rider_id, status, source_system, promo_code,
    city AS city_raw,
    CASE lower(trim(city))
        WHEN 'blr' THEN 'Bengaluru' WHEN 'bangalore' THEN 'Bengaluru' WHEN 'bengaluru' THEN 'Bengaluru'
        WHEN 'bombay' THEN 'Mumbai' WHEN 'mumbai' THEN 'Mumbai'
        WHEN 'gurgaon' THEN 'Gurugram' WHEN 'gurugram' THEN 'Gurugram'
        WHEN 'hyd' THEN 'Hyderabad' WHEN 'hyderabad' THEN 'Hyderabad'
    END AS city,
    CASE WHEN created_at LIKE '%Z'
         THEN CAST(replace(replace(created_at, 'T', ' '), 'Z', '') AS TIMESTAMP) + INTERVAL 330 MINUTE
         ELSE CAST(created_at AS TIMESTAMP)
    END AS created_ist,
    created_at LIKE '%Z' AS was_utc,
    CAST(gmv AS DOUBLE) AS gmv,
    CAST(discount AS DOUBLE) AS discount,
    CAST(delivery_fee AS DOUBLE) AS delivery_fee,
    CAST(promised_minutes AS DOUBLE) AS promised_minutes,
    CAST(delivered_minutes AS DOUBLE) AS delivered_minutes,
    is_test = 'True' AS is_test
FROM raw_orders;

-- Step 2: one row per order_id. Copies differ only in city spelling and timestamp format.
CREATE OR REPLACE TABLE orders_dedup AS
SELECT * FROM orders_typed
QUALIFY row_number() OVER (PARTITION BY order_id ORDER BY row_no) = 1;

-- Step 3: refunds are separate negative rows with id '<order_id>-R'. Make them a positive amount per order.
CREATE OR REPLACE TABLE refunds AS
SELECT replace(order_id, '-R', '') AS order_id, -gmv AS refund_amount, created_ist AS refunded_ist
FROM orders_dedup
WHERE status = 'REFUNDED' AND NOT is_test;

-- Step 4: cleaned delivered orders. Night/day and launch come from the ORDER time, never the refund time.
CREATE OR REPLACE TABLE delivered AS
SELECT
    o.order_id, o.customer_id, o.store_id, o.city, o.created_ist, o.promo_code,
    CAST(o.created_ist AS DATE) AS order_date,
    CAST(hour(o.created_ist) AS INTEGER) AS order_hour,
    hour(o.created_ist) < 4 AS is_night,
    o.created_ist >= TIMESTAMP '2026-09-28 00:00:00' AS since_launch,
    CAST(date_diff('day', DATE '2026-08-03', CAST(o.created_ist AS DATE)) // 7 + 1 AS INTEGER) AS week_no,
    o.gmv, o.discount, o.delivery_fee,
    coalesce(r.refund_amount, 0) AS refund_amount,
    o.promised_minutes, o.delivered_minutes,
    o.delivered_minutes <= o.promised_minutes AS on_time,
    e.experiment_group
FROM orders_dedup o
LEFT JOIN refunds r USING (order_id)
LEFT JOIN raw_experiment e USING (customer_id)
WHERE o.status = 'DELIVERED' AND NOT o.is_test;
