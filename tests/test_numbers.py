"""Recompute the answers from the raw CSV in plain pandas, sharing no code with sql/, and compare."""
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
A = {a["id"]: a["rows"] for a in json.loads((ROOT / "data/processed/answers.json").read_text())}

raw = pd.read_csv(ROOT / "data/raw/orders.csv")
stores = pd.read_csv(ROOT / "data/raw/stores.csv").set_index("store_id")
exp = pd.read_csv(ROOT / "data/raw/experiment_assignment.csv").set_index("customer_id").experiment_group
rider = pd.read_csv(ROOT / "data/raw/cost_rider_by_hour.csv").set_index("hour").rider_cost_per_order

utc = raw.source_system == "legacy_pos"
ts = pd.to_datetime(raw.created_at.str.replace("T", " ").str.replace("Z", ""))
raw["ist"] = ts + pd.to_timedelta(np.where(utc, 330, 0), unit="min")
raw["city"] = raw.store_id.map(stores.city)      # city from the store, not from the messy text
x = raw.drop_duplicates("order_id")
ref = x[x.status == "REFUNDED"]
ref = pd.Series(-ref.gmv.to_numpy(), index=ref.order_id.str[:-2])
d = x[(x.status == "DELIVERED") & ~x.is_test].copy()
d["ref"] = d.order_id.map(ref).fillna(0)
d["night"] = d.ist.dt.hour < 4
p = d[d.ist >= "2026-09-28"]
n = p[p.night]
var = lambda q: 0.22 * (q.gmv - q.discount) + q.delivery_fee - q.ist.dt.hour.map(rider) - 7
NIGHTS = 56


def close(a, b, tol=0.006): assert abs(a - b) <= tol, (a, b)


def test_q1(): assert A["Q1"][0][0] == len(d)
def test_all_refunds_match(): assert ref.index.isin(d.order_id).all()
def test_q2():
    s = (p.gmv - p.ref).groupby(p.city).sum().sort_values(ascending=False)
    assert [r[1] for r in A["Q2"]] == list(s.index)
    for r in A["Q2"]: close(r[4], s[r[1]], 0.02)
def test_q3(): close(A["Q3"][0][2], 100 * len(n) / len(p))
def test_q4(): close(A["Q4"][0][1], n.gmv.mean()); close(A["Q4"][1][1], p[~p.night].gmv.mean())
def test_q5():
    for row, q in zip(A["Q5"], (n, p[~p.night])): close(row[1], 100 * (q.delivered_minutes <= q.promised_minutes).mean())
def test_q6():
    close(A["Q6"][0][1], (var(n).sum() - 2300 * stores.night_enabled.sum() * NIGHTS) / len(n))
    close(A["Q6"][1][1], var(p[~p.night]).mean())
def test_q7():
    bill = 2300 * NIGHTS * stores[stores.night_enabled].groupby("city").size()
    s = (var(n).groupby(n.city).sum() - bill) / n.groupby("city").size()
    assert A["Q7"][0][0] == s.idxmin()
    for r in A["Q7"]: close(r[1], s[r[0]])
def test_q8(): close(A["Q8"][0][2], 100 * (n.customer_id.value_counts() >= 2).mean())
def test_q9():
    for row, q in zip(A["Q9"], (n, p[~p.night])): close(row[1], 100 * q.ref.sum() / q.gmv.sum())
def test_q10(): assert A["Q10"][0][0] == len(raw) - len(x)
def test_q11(): assert A["Q11"][0][0] == utc.sum() == raw.created_at.str.endswith("Z").sum()
def test_q12():
    r = n.customer_id.map(exp).value_counts() / exp.value_counts()
    close(A["Q12"][0][3], r["free_delivery"], 1e-4); close(A["Q12"][1][3], r["control"], 1e-4)
    close(A["Q12"][0][4], 100 * (r["free_delivery"] / r["control"] - 1))
