-- Contribution margin per order.
--   net revenue = 22% x (GMV - discount) + delivery fee          (cost_sheet.json)
--   margin      = net revenue - rider cost for that hour - packaging - night store cost

-- Every night-enabled store costs Rs 2,300 on every night since launch, orders or not.
CREATE OR REPLACE TABLE store_nights AS
SELECT s.store_id, s.city, CAST(d.night AS DATE) AS night,
       CAST(date_diff('day', DATE '2026-08-03', CAST(d.night AS DATE)) // 7 + 1 AS INTEGER) AS week_no,
       count(o.order_id) AS orders,
       any_value(c.night_store_cost) AS cost
FROM raw_stores s
CROSS JOIN generate_series(TIMESTAMP '2026-09-28', TIMESTAMP '2026-11-22', INTERVAL 1 DAY) AS d(night)
CROSS JOIN costs c
LEFT JOIN delivered o ON o.store_id = s.store_id AND o.order_date = CAST(d.night AS DATE) AND o.is_night
WHERE s.night_enabled = 'True'
GROUP BY s.store_id, s.city, d.night;

-- Nights with no orders have no order to carry the cost, so it is shared by that city-week's night orders.
-- This way order-level costs always add up to the full bill, under any dashboard filter.
CREATE OR REPLACE TABLE idle_share AS
SELECT city, week_no, coalesce(sum(cost) FILTER (orders = 0), 0) / sum(orders) AS idle_cost_per_order
FROM store_nights GROUP BY city, week_no;

CREATE OR REPLACE TABLE fact_orders AS
WITH costed AS (
    SELECT d.*,
        c.gross_margin * (d.gmv - d.discount) AS goods_margin,
        CAST(r.rider_cost_per_order AS DOUBLE) AS rider_cost,
        c.packaging_cost,
        CASE WHEN d.is_night AND d.since_launch
             THEN sn.cost / sn.orders + i.idle_cost_per_order ELSE 0 END AS store_cost
    FROM delivered d
    CROSS JOIN costs c
    JOIN raw_rider_cost r ON CAST(r.hour AS INTEGER) = d.order_hour
    LEFT JOIN store_nights sn ON sn.store_id = d.store_id AND sn.night = d.order_date AND d.is_night
    LEFT JOIN idle_share i ON i.city = d.city AND i.week_no = d.week_no
)
SELECT *,
    goods_margin + delivery_fee AS net_revenue,
    goods_margin + delivery_fee - rider_cost - packaging_cost AS margin_before_store,
    goods_margin + delivery_fee - rider_cost - packaging_cost - store_cost AS margin,
    CASE WHEN order_hour < 4 THEN '00-04 Night' WHEN order_hour < 8 THEN '04-08 Early'
         WHEN order_hour < 12 THEN '08-12 Morning' WHEN order_hour < 16 THEN '12-16 Afternoon'
         WHEN order_hour < 20 THEN '16-20 Evening' ELSE '20-24 Late' END AS hour_band
FROM costed;
