"""Experiment readout, day-time spillover, break-even and forecast.  Run after build.py: python src/experiment.py

The unit of analysis is the assigned USER (that is what was randomised), and all 42,000 assigned users stay
in the denominator, including those who never ordered at night (intention to treat).
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats

OUT = Path(__file__).resolve().parents[1] / "data/processed"
T, C = "free_delivery", "control"
Z = 1.96


def compare(t, c):
    """Difference in means with Welch's t-test, and relative lift with a delta-method 95% CI."""
    mt, mc = t.mean(), c.mean()
    vt, vc = t.var(ddof=1) / len(t), c.var(ddof=1) / len(c)
    se = np.sqrt(vt + vc)
    rel_se = np.sqrt(vt / mc**2 + mt**2 * vc / mc**4)
    lift = mt / mc - 1
    return dict(treatment=mt, control=mc, diff=mt - mc, diff_lo=mt - mc - Z * se, diff_hi=mt - mc + Z * se,
                lift_pct=100 * lift, lift_lo=100 * (lift - Z * rel_se), lift_hi=100 * (lift + Z * rel_se),
                p=float(stats.ttest_ind(t, c, equal_var=False).pvalue))


def ratio(num, den):
    """Per-order mean (e.g. AOV) and its variance, allowing for several orders from the same user."""
    r = num.sum() / den.sum()
    resid = num - r * den
    return r, len(num) * resid.var(ddof=1) / den.sum() ** 2


def compare_ratio(u, num, den):
    a, b = u[u.experiment_group == T], u[u.experiment_group == C]
    (rt, vt), (rc, vc) = ratio(a[num], a[den]), ratio(b[num], b[den])
    se = np.sqrt(vt + vc)
    return dict(treatment=rt, control=rc, diff=rt - rc, diff_lo=rt - rc - Z * se, diff_hi=rt - rc + Z * se,
                lift_pct=100 * (rt / rc - 1), p=float(2 * stats.norm.sf(abs(rt - rc) / se)))


def user_table(f, users):
    post, pre = f[f.since_launch], f[~f.since_launch]
    n, d = post[post.is_night], post[~post.is_night]
    u = users.set_index("customer_id")
    by = lambda x: x.groupby("customer_id")
    cols = {"night_orders": by(n).size(), "night_gmv": by(n).gmv.sum(), "night_margin": by(n).margin_before_store.sum(),
            "day_orders": by(d).size(), "day_margin": by(d).margin.sum(),
            "pre_orders": by(pre).size(), "pre_gmv": by(pre).gmv.sum()}
    for name, s in cols.items():
        u[name] = s
    u = u.fillna(0.0)
    u["converted"] = (u.night_orders > 0).astype(float)
    u["all_margin"] = u.night_margin + u.day_margin
    return u


def novelty(f, u):
    """Weekly lift, plus a per-user time-slope so the trend test keeps the user as the unit."""
    n = f[f.since_launch & f.is_night]
    w = n.groupby(["customer_id", "week_no"]).size().unstack(fill_value=0).reindex(u.index, fill_value=0)
    is_t = (u.experiment_group == T).to_numpy()
    weekly = [{"week": int(k) - 8, **compare(w.loc[is_t, k], w.loc[~is_t, k])} for k in w.columns]
    slope = w.to_numpy() @ (np.arange(8) - 3.5) / 42.0  # OLS slope of each user's weekly orders; 42 = sum of squares
    trend = compare(pd.Series(slope[is_t]), pd.Series(slope[~is_t]))
    halves = {k: compare(w.loc[is_t, c].sum(axis=1), w.loc[~is_t, c].sum(axis=1))
              for k, c in {"weeks_1_4": list(range(9, 13)), "weeks_5_8": list(range(13, 17))}.items()}
    return dict(weekly=weekly, slope_diff=trend["diff"], slope_lo=trend["diff_lo"], slope_hi=trend["diff_hi"],
                slope_p=trend["p"], **halves)


def spillover(u):
    """Do night users order more by day? Naive gap, then before/after change, then the randomised answer."""
    u = u.assign(change=u.day_orders - u.pre_orders)
    a, b = u[u.converted == 1], u[u.converted == 0]
    return dict(naive_day_orders=compare(a.day_orders, b.day_orders), pre_launch_orders=compare(a.pre_orders, b.pre_orders),
                diff_in_diff=compare(a.change, b.change),
                randomised=compare(u[u.experiment_group == T].day_orders, u[u.experiment_group == C].day_orders))


def forecast(f):
    """Day-of-week profile x recent level. The method is picked by backtest, not by taste."""
    d = f[f.since_launch & f.is_night].groupby("order_date").size()
    d.index = pd.to_datetime(d.index)
    d = d.reindex(pd.date_range("2026-09-28", "2026-11-22"), fill_value=0).astype(float)

    def predict(h, days, method):
        dow = h.groupby(h.index.day_of_week).mean() / h.mean()
        weeks = h.to_numpy().reshape(-1, 7).mean(axis=1)
        x, fx = np.arange(len(weeks)), len(weeks) + np.arange(len(days)) // 7
        if method == "linear trend":
            b, a = np.polyfit(x, weeks, 1); level = a + b * fx
        else:
            level = np.full(len(days), weeks[-4:].mean() if method == "last 4 weeks" else weeks.mean())
        return level * dow.reindex(days.day_of_week).to_numpy()

    methods, back, errs = ["last 4 weeks", "all weeks", "linear trend"], {}, {}
    for m in methods:
        ape, res = [], []
        for cut in (4, 5, 6):                      # train on `cut` weeks, test on every week after it
            tr, te = d.iloc[:cut * 7], d.iloc[cut * 7:]
            p = predict(tr, te.index, m)
            wk = lambda v: np.asarray(v).reshape(-1, 7).sum(axis=1)
            ape += list(abs(wk(p) - wk(te)) / wk(te)); res += list(wk(te) / wk(p) - 1)
        back[m], errs[m] = 100 * float(np.mean(ape)), res
    best = min(back, key=back.get)
    days = pd.date_range("2026-11-23", periods=28)
    p = predict(d, days, best)
    weekly = p.reshape(-1, 7).sum(axis=1)
    band = max(abs(np.array(errs[best])))          # widest weekly miss seen in the backtest
    return dict(method=best, backtest_mape=back, band_pct=100 * float(band),
                daily_history=[[str(k.date()), v] for k, v in d.items()], daily=[[str(k.date()), v] for k, v in zip(days, p)],
                weekly=[dict(start=str(days[7 * i].date()), orders=w, lo=w * (1 - band), hi=w * (1 + band)) for i, w in enumerate(weekly)])


def economics(f, sn):
    """What each lever is worth. Store cost is fixed per night, so more orders per store-night dilute it."""
    n = f[f.since_launch & f.is_night]
    build = lambda x: dict(orders=len(x), gmv=x.gmv.mean(), discount=x.discount.mean(), goods_margin=x.goods_margin.mean(),
                           delivery_fee=x.delivery_fee.mean(), net_revenue=x.net_revenue.mean(), rider=x.rider_cost.mean(),
                           packaging=x.packaging_cost.mean(), store=x.store_cost.mean(), margin=x.margin.mean(),
                           before_store=x.margin_before_store.mean(), total=x.margin.sum(),
                           refund_cost=0.22 * x.refund_amount.mean())
    post = f[f.since_launch]
    city = {}
    for c, x in n.groupby("city"):
        s = sn[sn.city == c]
        city[c] = {**build(x), "orders_per_store_night": len(x) / len(s), "idle_store_nights": int((s.orders == 0).sum()),
                   "breakeven_orders": 2300 / x.margin_before_store.mean(),
                   "breakeven_if_all_pay_25": 2300 / x[x.experiment_group == C].margin_before_store.mean()}
    ctl = n[n.experiment_group == C]
    # If nobody got free delivery: every user behaves like control.
    scale = 42000 / 20902
    fee_all = {"orders": len(ctl) * scale, "margin_before_store": ctl.margin_before_store.sum() * scale}
    fee_all["total"] = fee_all["margin_before_store"] - sn.cost.sum()
    fee_all["per_order"] = fee_all["total"] / fee_all["orders"]
    fee_city = {}
    users_c = USERS.groupby(["city", "experiment_group"]).size()
    for c in city:
        k = users_c[c].sum() / users_c[c][C]
        x = ctl[ctl.city == c]
        tot = x.margin_before_store.sum() * k - sn[sn.city == c].cost.sum()
        fee_city[c] = dict(orders=len(x) * k, total=tot, per_order=tot / (len(x) * k), orders_per_store_night=len(x) * k / (sn.city == c).sum())
    return dict(night=build(n), day=build(post[~post.is_night]), city=city,
                by_group={g: build(x) for g, x in n.groupby("experiment_group")},
                by_band={g: build(x) for g, x in post.groupby("hour_band")},
                store_nights=len(sn), idle_store_nights=int((sn.orders == 0).sum()), store_bill=float(sn.cost.sum()),
                orders_per_store_night=len(n) / len(sn), all_pay_fee=fee_all, all_pay_fee_city=fee_city)


def fee_for_all(f, sn, users):
    """8-week night profit per city if everyone paid Rs 25, under three refund treatments (95% CI over users)."""
    n, out = f[f.since_launch & f.is_night], {}
    for label, share in {"cost_sheet": 0, "lose_margin_on_refunds": 0.22, "lose_full_refund": 1}.items():
        v = (n.margin_before_store - share * n.refund_amount).groupby(n.customer_id).sum()
        out[label] = {}
        for c, us in users.groupby("city"):
            ctl = us[us.experiment_group == C].customer_id.map(v).fillna(0)
            bill = sn[sn.city == c].cost.sum()
            se = ctl.std() / np.sqrt(len(ctl)) * len(us)
            tot = ctl.mean() * len(us) - bill
            out[label][c] = dict(total=tot, lo=tot - Z * se, hi=tot + Z * se)
    return out


def main():
    global USERS
    f = pd.read_parquet(OUT / "fact_orders.parquet")
    USERS = pd.read_parquet(OUT / "users.parquet")
    sn = pd.read_parquet(OUT / "store_nights.parquet")
    u = user_table(f, USERS)
    a, b = u[u.experiment_group == T], u[u.experiment_group == C]
    n = f[f.since_launch & f.is_night]
    res = {
        "randomisation": dict(
            n_treatment=len(a), n_control=len(b), srm_p=float(stats.chisquare([len(a), len(b)]).pvalue),
            city_p=float(stats.chi2_contingency(pd.crosstab(u.city, u.experiment_group)).pvalue),
            pre_orders=compare(a.pre_orders, b.pre_orders), pre_gmv=compare(a.pre_gmv, b.pre_gmv),
            fees={g: sorted(x.delivery_fee.unique().tolist()) for g, x in n.groupby("experiment_group")}),
        "metrics": {
            "Conversion (users with 1+ night order)": compare(a.converted, b.converted),
            "Night orders per assigned user": compare(a.night_orders, b.night_orders),
            "Night orders per converted user": compare(a.night_orders[a.converted == 1], b.night_orders[b.converted == 1]),
            "Night AOV (Rs)": compare_ratio(u, "night_gmv", "night_orders"),
            "Margin before store cost, per night order (Rs)": compare_ratio(u, "night_margin", "night_orders"),
            "Margin before store cost, per assigned user (Rs)": compare(a.night_margin, b.night_margin),
            "Day + night margin before store cost, per assigned user (Rs)": compare(a.all_margin, b.all_margin)},
        "novelty": novelty(f, u), "spillover": spillover(u), "forecast": forecast(f), "economics": economics(f, sn),
        "fee_for_all": fee_for_all(f, sn, USERS)}
    (OUT / "analysis.json").write_text(json.dumps(res, indent=1, default=float))
    return res


if __name__ == "__main__":
    print(json.dumps(main(), indent=1, default=lambda x: round(float(x), 4)))
