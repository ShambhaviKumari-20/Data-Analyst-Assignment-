"""'Ask the data': turns a plain-English question into SQL using fixed rules (no LLM, so no invented numbers).

A question is read as metric + optional split + optional filters. Every SQL fragment comes from the tables below;
the user's text is never pasted into the query. If no metric is recognised, it says so instead of guessing.
"""
import re

METRICS = [  # first match wins, so specific phrases come first
    (r"on.?time|late|punctual", "on_time_pct", "100.0 * avg(CAST(on_time AS INTEGER))"),
    (r"refund", "refund_rate_pct", "100.0 * sum(refund_amount) / sum(gmv)"),
    (r"repeat", "repeat_rate_pct", None),
    (r"rider", "rider_cost_per_order", "avg(rider_cost)"),
    (r"store cost", "store_cost_per_order", "avg(store_cost)"),
    (r"total (margin|profit|loss)", "total_margin", "sum(margin)"),
    (r"margin|profit|loss|losing|contribution", "margin_per_order", "avg(margin)"),
    (r"discount", "discount_per_order", "avg(discount)"),
    (r"aov|average order|basket|order value", "aov", "avg(gmv)"),
    (r"net gmv", "net_gmv", "sum(gmv - refund_amount)"),
    (r"gmv|sales|revenue", "gmv", "sum(gmv)"),
    (r"customers|users", "customers", "count(DISTINCT customer_id)"),
    (r"orders|demand|how many|volume", "orders", "count(*)"),
]
SPLITS = [
    (r"(by|per|which|each|across) (the )?(city|cities)", "city"), (r"(by|per|which|each) (the )?store", "store_id"),
    (r"(by|per|which|each|over|weekly).{0,5}(week|trend)|weekly", "week_no"),
    (r"(by|per|which|each) (the )?(hour band|band)", "hour_band"), (r"(by|per|which|each) (the )?hour|hourly", "order_hour"),
    (r"(by|per|which|each) .{0,11}group|free.delivery (vs|versus|and|or) control|control (vs|versus|and|or) free", "experiment_group"),
    (r"night (vs|versus|and|or) day|day (vs|versus|and|or) night", "CASE WHEN is_night THEN 'night' ELSE 'day' END"),
]
CITIES = {"bengaluru|bangalore|blr": "Bengaluru", "mumbai|bombay": "Mumbai",
          "gurugram|gurgaon": "Gurugram", "hyderabad|hyd": "Hyderabad"}
EXAMPLES = ["Which city loses the most margin at night?", "On-time night vs day", "Night orders by week in Mumbai",
            "Repeat rate at night by experiment group", "Average order value by hour"]


def to_sql(question):
    q = question.lower()
    metric = next(((n, e) for pat, n, e in METRICS if re.search(pat, q)), None)
    if metric is None:
        return None
    name, expr = metric
    split = next((s for pat, s in SPLITS if re.search(pat, q)), None)
    where = []
    if "16 weeks" in q or "all weeks" in q:
        pass
    elif re.search(r"(before|pre).?.?launch", q):
        where.append("NOT since_launch")
    else:
        where.append("since_launch")
    cities = [c for pat, c in CITIES.items() if re.search(rf"\b({pat})\b", q)]
    if cities:
        where.append("city IN (" + ", ".join(f"'{c}'" for c in cities) + ")")
        if len(cities) > 1 and split is None:
            split = "city"
    if split is None or not split.startswith("CASE"):
        if re.search(r"\bnights?\b|midnight", q):
            where.append("is_night")
        elif re.search(r"\bday(time)?\b", q):
            where.append("NOT is_night")
    if split != "experiment_group":
        if re.search(r"free.delivery", q):
            where.append("experiment_group = 'free_delivery'")
        elif "control" in q:
            where.append("experiment_group = 'control'")
    week = re.search(r"\bweek (\d{1,2})\b", q)
    if week and split != "week_no":
        where.append(f"week_no = {int(week.group(1))}")
    cond = "\nWHERE " + " AND ".join(where) if where else ""
    src = f"FROM fact_orders{cond}"
    if expr is None:   # repeat rate needs a per-customer count first
        by = f"{split} AS split, " if split else ""
        src = f"FROM (SELECT {by}customer_id, count(*) AS n FROM fact_orders{cond} GROUP BY ALL)"
        expr = "100.0 * count(*) FILTER (n >= 2) / count(*)"
        split = "split" if split else None
    if not split:
        return f"SELECT round({expr}, 2) AS {name}\n{src}"
    timelike = split in ("week_no", "order_hour", "hour_band")
    direction = "ASC" if timelike or re.search(r"worst|lowest|least|loses?|losing|negative", q) else "DESC"
    return (f"SELECT {split} AS split, round({expr}, 2) AS {name}\n{src}\nGROUP BY 1\n"
            f"ORDER BY {'1' if timelike else '2'} {direction}")
