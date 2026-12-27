"""Zippto Night Owl dashboard.  Run: streamlit run app.py"""
import json
import sys
from pathlib import Path
import duckdb
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))
from ask import EXAMPLES, to_sql  # noqa: E402

DATA = ROOT / "data/processed"
BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#ececec"
GROUPS = {"free_delivery": "Free delivery", "control": "Control"}
COLOR = {"free_delivery": BLUE, "control": ORANGE}

st.set_page_config(page_title="Zippto Night Owl", page_icon="🦉", layout="wide")


@st.cache_data
def load():
    f = pd.read_parquet(DATA / "fact_orders.parquet")
    js = lambda n: json.loads((DATA / n).read_text())
    return f, js("analysis.json"), js("answers.json"), js("data_quality.json")


def kpis(d):
    """The six headline measures for any set of orders."""
    if d.empty:
        return dict.fromkeys(["Orders", "GMV", "AOV", "Margin / order", "Repeat rate", "On-time"], float("nan"))
    per_customer = d.customer_id.value_counts()
    return {"Orders": len(d), "GMV": d.gmv.sum(), "AOV": d.gmv.mean(), "Margin / order": d.margin.mean(),
            "Repeat rate": 100 * (per_customer >= 2).mean(), "On-time": 100 * d.on_time.mean()}


FMT = {"Orders": "{:,.0f}", "GMV": "₹{:,.0f}", "AOV": "₹{:,.0f}", "Margin / order": "₹{:,.2f}",
       "Repeat rate": "{:.1f}%", "On-time": "{:.1f}%"}


def table(d, by):
    return pd.DataFrame({k: kpis(x) for k, x in d.groupby(by, observed=True)}).T.rename_axis(by)


def style(fig, title, h=340):
    fig.update_layout(title=dict(text=title, font=dict(size=15, color=INK)), height=h, margin=dict(l=8, r=8, t=48, b=8),
                      plot_bgcolor="white", paper_bgcolor="white", font=dict(color=MUTED), bargap=.35,
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=1, xanchor="right"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#999999")
    return fig


def bars(t, metric, title):
    text = [FMT[metric].format(v) for v in t[metric]]
    fig = go.Figure(go.Bar(x=t.index.astype(str), y=t[metric], text=text, textposition="outside", cliponaxis=False,
                           marker=dict(color=BLUE, cornerradius=4), hovertemplate="%{x}: %{text}<extra></extra>"))
    return style(fig, title)


def show(t):
    st.dataframe(t.style.format(FMT), width="stretch")


f, an, answers, dq = load()
st.title("🦉 Zippto Night Owl")
st.caption("Midnight to 4 AM delivery, 4 cities. Cleaned, delivered orders, times in IST. "
           "Night launched in week 9 (28 Sep 2026). Margin includes night store cost.")

c1, c2, c3, c4 = st.columns([2, 3, 2, 2])
cities = c1.multiselect("City", sorted(f.city.unique()), placeholder="All cities")
bands = c2.multiselect("Hour band", sorted(f.hour_band.unique()), placeholder="All hours")
weeks = c3.slider("Week", 1, 16, (9, 16))
group = c4.selectbox("Experiment group", ["All", *GROUPS], format_func=lambda g: GROUPS.get(g, "All"))

d = f[f.week_no.between(*weeks)]
if cities: d = d[d.city.isin(cities)]
if bands: d = d[d.hour_band.isin(bands)]
if group != "All": d = d[d.experiment_group == group]

for col, (k, v) in zip(st.columns(6), kpis(d).items()):
    col.metric(k, "-" if v != v else f"₹{v / 1e7:.2f} Cr" if k == "GMV" and v >= 1e7 else FMT[k].format(v),
               help="Customers with 2+ orders in the current selection" if k == "Repeat rate" else None)

tab_o, tab_d, tab_e, tab_q, tab_a = st.tabs(["Overview", "Drill-down", "Experiment", "12 answers & data quality", "Ask the data"])

with tab_o:
    if d.empty:
        st.info("No orders match these filters. Night orders exist only from week 9.")
    else:
        m = st.selectbox("Measure", list(FMT), index=3)
        t = table(d, "week_no")
        fig = go.Figure(go.Scatter(x=t.index, y=t[m], mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=8),
                                   text=[FMT[m].format(v) for v in t[m]], hovertemplate="Week %{x}: %{text}<extra></extra>"))
        fig.update_xaxes(dtick=1, title="Week")
        st.plotly_chart(style(fig, f"{m} by week"), width="stretch")
        a, b = st.columns(2)
        a.plotly_chart(bars(table(d, "hour_band"), m, f"{m} by hour band"), width="stretch")
        b.plotly_chart(bars(table(d, "city"), m, f"{m} by city"), width="stretch")
        st.markdown("**Margin per order (₹), city by hour band**")
        st.dataframe(d.pivot_table(index="city", columns="hour_band", values="margin").style.format("{:.1f}", na_rep="-"), width="stretch")

with tab_d:
    st.caption("City → store → hour → orders. The filters above still apply.")
    if d.empty:
        st.info("No orders match these filters.")
    else:
        a, b, c = st.columns(3)
        city = a.selectbox("1. City", ["All", *sorted(d.city.unique())])
        x = d if city == "All" else d[d.city == city]
        store = b.selectbox("2. Store", ["All", *sorted(x.store_id.unique())], disabled=city == "All")
        if store != "All": x = x[x.store_id == store]
        hour = c.selectbox("3. Hour", ["All", *sorted(int(h) for h in x.order_hour.unique())], disabled=store == "All")
        if hour != "All": x = x[x.order_hour == hour]
        if hour == "All":
            level = "city" if city == "All" else "store_id" if store == "All" else "order_hour"
            t = table(x, level)
            st.plotly_chart(bars(t, "Margin / order", "Margin per order"), width="stretch")
            show(t)
        st.markdown(f"**Orders** ({len(x):,} in this selection, latest 500 shown)")
        st.dataframe(x.sort_values("created_ist", ascending=False).head(500)[
            ["order_id", "created_ist", "city", "store_id", "experiment_group", "gmv", "discount", "delivery_fee", "refund_amount",
             "rider_cost", "store_cost", "margin", "promised_minutes", "delivered_minutes"]], width="stretch", hide_index=True)

with tab_e:
    st.caption("Whole experiment, all cities, weeks 9 to 16. The filters above do not apply here.")
    r = an["randomisation"]
    st.markdown(f"**Randomisation looks sound.** {r['n_treatment']:,} free-delivery and {r['n_control']:,} control users "
                f"(split p = {r['srm_p']:.2f}); pre-launch orders per user do not differ (p = {r['pre_orders']['p']:.2f}).")
    w = pd.DataFrame(an["novelty"]["weekly"])
    fig = go.Figure(go.Scatter(x=w.week, y=w.lift_pct, mode="lines+markers", line=dict(color=BLUE, width=2), marker=dict(size=8),
                               error_y=dict(array=w.lift_hi - w.lift_pct, color=BLUE, thickness=1),
                               customdata=w[["lift_lo", "lift_hi"]],
                               hovertemplate="Week %{x}: %{y:.1f}% (95%% CI %{customdata[0]:.1f} to %{customdata[1]:.1f})<extra></extra>"))
    fig.update_xaxes(title="Weeks since launch", dtick=1); fig.update_yaxes(ticksuffix="%")
    a, b = st.columns(2)
    a.plotly_chart(style(fig, "Lift in night orders fades to zero (95% CI)"), width="stretch")
    fig = go.Figure([go.Scatter(x=w.week, y=w[k], name=GROUPS[g], mode="lines+markers", line=dict(color=COLOR[g], width=2), marker=dict(size=8),
                                hovertemplate="Week %{x}: %{y:.4f}<extra>" + GROUPS[g] + "</extra>")
                     for g, k in (("free_delivery", "treatment"), ("control", "control"))])
    fig.update_xaxes(title="Weeks since launch", dtick=1); fig.update_yaxes(rangemode="tozero")
    b.plotly_chart(style(fig, "Night orders per assigned user"), width="stretch")
    rows = [{"Metric": k, "Free delivery": v["treatment"], "Control": v["control"], "Difference": v["diff"],
             "95% CI": f"{v['diff_lo']:.3f} to {v['diff_hi']:.3f}", "Lift %": v["lift_pct"],
             "p": "<0.001" if v["p"] < .001 else f"{v['p']:.3f}"} for k, v in an["metrics"].items()]
    st.dataframe(pd.DataFrame(rows).style.format({"Free delivery": "{:.3f}", "Control": "{:.3f}", "Difference": "{:.3f}", "Lift %": "{:.1f}"}),
                 width="stretch", hide_index=True)
    fc = an["forecast"]
    h, p = pd.DataFrame(fc["daily_history"], columns=["day", "orders"]), pd.DataFrame(fc["daily"], columns=["day", "orders"])
    fig = go.Figure([go.Scatter(x=h.day, y=h.orders, name="Actual", line=dict(color=BLUE, width=2)),
                     go.Scatter(x=p.day, y=p.orders, name="Forecast", line=dict(color=ORANGE, width=2, dash="dash"))])
    fig.update_yaxes(rangemode="tozero")
    st.plotly_chart(style(fig, f"Night orders per day, with 4-week forecast (about {fc['weekly'][0]['orders']:,.0f} a week, ±{fc['band_pct']:.0f}%)"), width="stretch")

with tab_q:
    st.caption("Fixed answers over the full cleaned data. The filters above do not apply here.")
    for q in answers:
        with st.expander(f"{q['id']}. {q['title']}", expanded=q["id"] == "Q1"):
            st.dataframe(pd.DataFrame(q["rows"], columns=q["columns"]), hide_index=True)
            st.code(q["sql"], language="sql")
    st.markdown("**From raw rows to clean orders**")
    st.dataframe(pd.DataFrame(dq["waterfall"], columns=["Step", "Change", "Rows left"]), hide_index=True)

with tab_a:
    st.caption("Rule-based, not an LLM: it maps your words to a fixed list of measures, splits and filters, and shows the SQL it ran. "
               "Covers the period since launch unless you say 'all 16 weeks' or 'before launch'. The filters above do not apply here.")
    pick = st.pills("Examples", EXAMPLES)
    typed = st.chat_input("Ask about orders, GMV, AOV, margin, refunds, repeat rate or on-time")
    question = typed or pick
    if question:
        st.chat_message("user").write(question)
        sql = to_sql(question)
        with st.chat_message("assistant"):
            if sql is None:
                st.write("I did not recognise a measure in that. Try orders, GMV, AOV, margin, refund rate, repeat rate, on-time or discount.")
            else:
                con = duckdb.connect()
                con.execute(f"CREATE VIEW fact_orders AS SELECT * FROM '{(DATA / 'fact_orders.parquet').as_posix()}'")
                st.dataframe(con.execute(sql).df(), hide_index=True)
                st.code(sql, language="sql")
