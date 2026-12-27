"""Builds report/Zippto_Night_Owl_Report.pdf from the saved results, so the report cannot drift from the queries."""
import io, json
from pathlib import Path
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether

ROOT = Path(__file__).resolve().parents[1]
J = lambda n: json.loads((ROOT / "data/processed" / n).read_text())
an, dq = J("analysis.json"), J("data_quality.json")
ans = {a["id"]: a for a in J("answers.json")}
E, M, N, R, S, F, FA = (an[k] for k in ("economics", "metrics", "novelty", "randomisation", "spillover", "forecast", "fee_for_all"))
BLUE, ORANGE, INK, GREY = "#257de0", "#f47230", "#191919", "#666666"

body = ParagraphStyle("b", fontName="Helvetica", fontSize=9.6, leading=13.4, spaceAfter=5, textColor=INK)
small = ParagraphStyle("s", parent=body, fontSize=8, leading=10.4, spaceAfter=0)
h1 = ParagraphStyle("h1", parent=body, fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=6)
h2 = ParagraphStyle("h2", parent=body, fontName="Helvetica-Bold", fontSize=11.2, leading=14, spaceBefore=7, spaceAfter=3)
code = ParagraphStyle("c", fontName="Courier", fontSize=6.7, leading=8.1, textColor="#333333", leftIndent=6)
P = lambda t, s=body: Paragraph(t, s)
B = lambda t: Paragraph(t, ParagraphStyle("bl", parent=body, leftIndent=12, bulletIndent=2, spaceAfter=3.5), bulletText="\u2022")


def rs(v, d=0): return f"{'-' if v < 0 else ''}Rs {abs(v):,.{d}f}"
def k(v): return f"{'-' if v < 0 else '+'}Rs {abs(v) / 1000:,.0f}k"
def pv(p): return "p < 0.001" if p < .001 else f"p = {p:.2f}"


def table(rows, widths, bold_last=False):
    t = Table([[P(str(c), small) if i else P(f"<b>{c}</b>", small) for c in r] for i, r in enumerate(rows)],
              colWidths=[w * mm for w in widths], repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef4fc")), ("LINEBELOW", (0, 0), (-1, -1), .4, colors.HexColor("#d9d9d9")),
          ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.2)]
    if bold_last: st.append(("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#666666")))
    t.setStyle(TableStyle(st))
    return t


def fig(draw, w=174, h=58):
    f, ax = plt.subplots(figsize=(w / 25.4, h / 25.4))
    draw(ax)
    ax.spines[["top", "right"]].set_visible(False); ax.spines[["left", "bottom"]].set_color("#bbbbbb")
    ax.tick_params(colors=GREY, labelsize=8); ax.title.set_fontsize(9.5); ax.title.set_color(INK)
    buf = io.BytesIO(); f.tight_layout(); f.savefig(buf, dpi=200); plt.close(f); buf.seek(0)
    return Image(buf, w * mm, h * mm)


def lift_chart(ax):
    w = N["weekly"]; y = [x["lift_pct"] for x in w]
    ax.axhline(0, color="#999999", lw=.8)
    ax.errorbar([x["week"] for x in w], y, yerr=[x["lift_hi"] - x["lift_pct"] for x in w], color=BLUE, lw=2, marker="o", ms=5, elinewidth=1, capsize=3)
    for x in w: ax.annotate(f"{x['lift_pct']:.0f}%".replace("-0%", "0%"), (x["week"], x["lift_pct"]), xytext=(7, 5), textcoords="offset points", fontsize=8, color=INK)
    ax.set_title("Lift in night orders from free delivery, by week since launch (95% CI)", loc="left"); ax.set_xlabel("Week since launch", fontsize=8, color=GREY)


def build_chart(ax):
    n = E["night"]
    steps = [("22% of GMV\nafter discount", n["goods_margin"]), ("Delivery\nfee", n["delivery_fee"]), ("Rider", -n["rider"]),
             ("Packaging", -n["packaging"]), ("Night store", -n["store"]), ("Margin", n["margin"])]
    run = 0
    for i, (lab, v) in enumerate(steps):
        last = i == len(steps) - 1
        ax.bar(i, v, bottom=0 if last else run, width=.55, color=INK if last else BLUE if v > 0 else ORANGE)
        top = max(0 if last else run, v if last else run + v)
        ax.text(i, top + 3, f"{v:+.0f}", ha="center", fontsize=8.5, color=INK)
        if not last: run += v
    ax.axhline(0, color="#999999", lw=.8); ax.set_xticks(range(len(steps)), [s[0] for s in steps]); ax.set_ylim(-32, 132)
    ax.set_title("Average night order since launch, Rs per order", loc="left")


def fc_chart(ax):
    h = [v for _, v in F["daily_history"]]; p = [v for _, v in F["daily"]]
    ax.plot(range(56), h, color=BLUE, lw=1.8); ax.plot(range(56, 84), p, color=ORANGE, lw=1.8, ls="--")
    ax.fill_between(range(56, 84), [v * (1 - F["band_pct"] / 100) for v in p], [v * (1 + F["band_pct"] / 100) for v in p], color=ORANGE, alpha=.15, lw=0)
    ax.text(2, 120, "Actual", fontsize=8, color=INK); ax.text(60, 120, "Forecast", fontsize=8, color=INK); ax.set_ylim(0)
    ax.set_title("Night orders per day", loc="left"); ax.set_xticks([0, 14, 28, 42, 56, 70], ["28 Sep", "12 Oct", "26 Oct", "9 Nov", "23 Nov", "7 Dec"])


n, day, city, fee = E["night"], E["day"], E["city"], E["all_pay_fee_city"]
base, full = FA["cost_sheet"], FA["lose_full_refund"]
keep = base["Bengaluru"]["total"] + base["Mumbai"]["total"]
w1, w8 = N["weekly"][0], N["weekly"][-1]
mpu, opu, conv = M["Margin before store cost, per assigned user (Rs)"], M["Night orders per assigned user"], M["Conversion (users with 1+ night order)"]
freq, aov, mpo = M["Night orders per converted user"], M["Night AOV (Rs)"], M["Margin before store cost, per night order (Rs)"]
allm = M["Day + night margin before store cost, per assigned user (Rs)"]

s = []
# ---------------------------------------------------------------- 1. memo
s += [P("CFO memo: night delivery", h1), P("<b>To:</b> CFO, Zippto &nbsp;&nbsp; <b>Re:</b> Midnight to 4 AM delivery, first 8 weeks (28 Sep to 22 Nov 2026)"),
      P("Decision", h2),
      P("<b>End free night delivery everywhere. Keep nights in Bengaluru and Mumbai at the Rs 25 fee, and stop them in Gurugram and Hyderabad.</b>"),
      P(f"You are right that nights lose money today: {rs(n['margin'], 2)} per order, {rs(n['total'])} over 8 weeks. But the loss is concentrated. "
        f"On these 8 weeks of data, the recommended plan would have made about {rs(keep)} instead, roughly break-even."),
      P("Evidence", h2),
      B(f"<b>Two cities cause most of the loss.</b> A night store costs Rs 2,300 a night, orders or not. At the Rs 25 fee it needs about 37 orders to cover that. "
        f"With everyone paying, Bengaluru would get about {fee['Bengaluru']['orders_per_store_night']:.0f} and Mumbai {fee['Mumbai']['orders_per_store_night']:.0f}, "
        f"but Gurugram and Hyderabad only {fee['Gurugram']['orders_per_store_night']:.0f} each."),
      B(f"<b>Free delivery costs more than it earns.</b> It lifted night orders {opu['lift_pct']:.0f}% but cut margin before store cost by {rs(-mpu['diff'], 2)} per assigned user "
        f"(95% CI {rs(-mpu['diff_hi'], 2)} to {rs(-mpu['diff_lo'], 2)}). It brought in no clear increase in new night customers ({pv(conv['p'])})."),
      B(f"<b>We see no habit forming.</b> The lift fell from {w1['lift_pct']:.0f}% in week 1 to about zero in week 8. Free-delivery users did not order "
        f"measurably more by day either ({S['randomised']['lift_pct']:+.1f}%, {pv(S['randomised']['p'])})."),
      Spacer(1, 3),
      table([["8-week night profit", "Actual", "If everyone paid Rs 25 (95% CI)", "Same, if refunds are a full loss", "Action"]] +
            [[c, rs(city[c]["total"]), f"{rs(base[c]['total'])} ({k(base[c]['lo'])} to {k(base[c]['hi'])})", rs(full[c]["total"]), a]
             for c, a in (("Bengaluru", "Keep"), ("Mumbai", "Keep, on watch"), ("Gurugram", "Stop"), ("Hyderabad", "Stop"))], [30, 26, 56, 36, 26]),
      P("Risks", h2),
      B(f"<b>Refunds.</b> The cost sheet does not charge for refunds. If each refund is a full cash loss, Bengaluru ({rs(full['Bengaluru']['total'])}) and Mumbai ({rs(full['Mumbai']['total'])}) also lose money. "
        "Finance should confirm the true cost before we commit beyond the next review."),
      B("<b>Mumbai is a coin-flip.</b> Its range spans zero. Review after 4 weeks and stop any city averaging under 37 orders per store-night."),
      B("<b>Fee change.</b> The estimate assumes free-delivery users will behave like the control group once they pay. They may order less after losing a perk."),
      B("<b>No test of nights themselves.</b> Only the fee was randomised, so we cannot prove what nights do to total orders. Day volume stayed flat after launch."),
      PageBreak()]

# ---------------------------------------------------------------- 2. data quality
cor, wrong = dq["night_since_launch_correct"], dq["night_since_launch_if_utc_ignored"]
s += [P("1. Data quality", h1), P("Every issue found, the rows affected in the raw file, and the fix. Counts can overlap: one row can have several issues."),
      table([["Issue", "Raw rows affected", "Fix", "Before to after"],
             ["Duplicate rows", f"{dq['duplicates']:,}", "Keep one row per order_id. Copies agree on every field except city spelling and timestamp format.", f"{dq['raw']:,} to {dq['raw'] - dq['duplicates']:,} rows"],
             ["UTC and IST mixed", f"{dq['utc_rows']:,}", "legacy_pos rows end in Z and are UTC, so add 5h30m. Confirmed by duplicates logged in both systems: they match to the second after the shift.", f"Night orders since launch: {wrong:,} to {cor:,}"],
             ["City spellings", f"{dq['city_rows_fixed']:,}", "Trim, ignore case, map BLR, Bangalore, Bombay, Gurgaon and Hyd. All rows then agree with the store's city.", f"{dq['city_spellings']} spellings to 4 cities"],
             ["Refunds as negative rows", f"{dq['refund_rows_raw']:,}", "IDs carry a '-R' suffix. Strip it, join to the original order and store as refund_amount. All match a delivered order.", f"{dq['refund_rows']:,} rows (after de-duplication) to 0"],
             ["Test orders", f"{dq['test_raw']:,}", "Remove is_test rows. All are Rs 1 orders by customer C_TEST_QA.", f"{dq['test_after_dedup']:,} (after de-duplication) to 0"],
             ["Cancelled orders", f"{dq['cancelled']:,} after cleaning", "Not an error, but the questions cover delivered orders only.", f"{dq['cancelled']:,} to 0"]], [31, 27, 78, 38]),
      P("From raw rows to clean orders", h2), table([["Step", "Change", "Rows left"]] + [[a, f"{b:+,}" if i else "", f"{c:,}"] for i, (a, b, c) in enumerate(dq["waterfall"])], [80, 35, 35]),
      P("Two decisions that change the answers", h2),
      B(f"<b>Time zone.</b> Reading UTC stamps as IST would find only {wrong:,} night orders since launch instead of {cor:,}, and some of those would really be day orders."),
      B(f"<b>Refund time.</b> A refund is stamped when it is issued, not when the order was placed. {dq['refunds_in_other_period']:,} of {dq['refund_rows']:,} fall on the other side of the night/day line from their order. "
        "Refunds are therefore counted in the period of the original order."), PageBreak()]

# ---------------------------------------------------------------- 3. unit economics
bands = E["by_band"]
s += [P("2. Unit economics", h1), P("Margin per order = 22% x (GMV - discount) + delivery fee - rider cost for that hour - Rs 7 packaging - night store cost."),
      P(f"<b>Night orders are not margin-positive: {rs(n['margin'], 2)} each, against {rs(day['margin'], 2)} by day.</b> Before store cost they earn {rs(n['before_store'], 2)}. "
        f"The store bill is what turns them negative: 16 stores x 56 nights x Rs 2,300 = {rs(E['store_bill'])}, or {rs(n['store'], 2)} per order. "
        f"All {E['store_nights']} store-nights are charged; in this data none had zero orders."), fig(build_chart),
      P("Margin build-up by hour band, since launch (Rs per order)", h2)]
row = lambda name, x: [name, f"{x['orders']:,}", *(f"{x[c]:.2f}" for c in ("gmv", "discount", "net_revenue", "rider", "packaging", "store", "margin"))]
hdr = ["", "Orders", "GMV", "Discount", "Net revenue", "Rider", "Packaging", "Store", "Margin"]
W = [30, 17, 18, 18, 21, 16, 19, 16, 18]
s += [table([hdr] + [row(b, bands[b]) for b in sorted(bands)], W), P("Night orders by city (Rs per order)", h2),
      table([hdr] + [row(c, city[c]) for c in ("Bengaluru", "Mumbai", "Gurugram", "Hyderabad")] + [row("All night", n)], W, True),
      P("Night orders by experiment group (Rs per order)", h2),
      table([hdr] + [row(l, E["by_group"][g]) for g, l in (("free_delivery", "Free delivery"), ("control", "Control"))], W), Spacer(1, 5),
      P(f"Basket, rider cost and discount are nearly the same in every city. The difference is volume per store-night: Bengaluru {city['Bengaluru']['orders_per_store_night']:.0f}, Mumbai {city['Mumbai']['orders_per_store_night']:.0f}, "
        f"Gurugram {city['Gurugram']['orders_per_store_night']:.0f}, Hyderabad {city['Hyderabad']['orders_per_store_night']:.0f}. An alternative to stopping is a test with 2 night stores instead of 4 in Gurugram and Hyderabad. "
        "That reaches break-even only if almost all orders move to the remaining stores."), PageBreak()]

# ---------------------------------------------------------------- 4. answers
s += [P("3. The 12 questions", h1), P("Cleaned, delivered orders. Night is 00:00 to 04:00 IST. Since launch means from 28 September 2026. These are the exact queries in sql/03_questions.sql; the build runs them and this report prints their output.")]
d2 = {q: ans[q]["rows"] for q in ans}
nd = lambda q, f_: f"Night {f_(d2[q][0][1])}, day {f_(d2[q][1][1])}"
pct = lambda v: f"{v:.2f}%"
short = {"Q1": f"{d2['Q1'][0][0]:,}", "Q2": "; ".join(f"{r[0]}. {r[1]} {rs(r[4])}" for r in d2["Q2"]), "Q3": f"{pct(d2['Q3'][0][2])} ({d2['Q3'][0][0]:,} of {d2['Q3'][0][1]:,})",
         "Q4": nd("Q4", lambda v: rs(v, 2)), "Q5": nd("Q5", pct), "Q6": nd("Q6", lambda v: rs(v, 2)), "Q7": f"{d2['Q7'][0][0]} ({rs(d2['Q7'][0][1], 2)} per night order)",
         "Q8": f"{pct(d2['Q8'][0][2])} ({d2['Q8'][0][1]:,} of {d2['Q8'][0][0]:,})", "Q9": nd("Q9", pct), "Q10": f"{d2['Q10'][0][0]:,} (all statuses, test orders included)", "Q11": f"{d2['Q11'][0][0]:,}",
         "Q12": f"Free delivery {d2['Q12'][0][3]:.4f}, control {d2['Q12'][1][3]:.4f}, lift {d2['Q12'][0][4]:.2f}%"}
for q, a in ans.items():
    s.append(KeepTogether([P(f"{q}. {escape(a['title'])}", h2), P(f"<b>{short[q]}</b>"), Preformatted(a["sql"], code)]))
s += [Spacer(1, 6), P("Q5 note: the promise is 15 minutes for night orders and 10 for day orders. The higher night on-time rate partly reflects that looser promise."), PageBreak()]

# ---------------------------------------------------------------- 5. experiment
def mrow(name, m, dp=2): return [name, f"{m['treatment']:.{dp}f}", f"{m['control']:.{dp}f}", f"{m['diff']:+.{dp}f} ({m['diff_lo']:.{dp}f} to {m['diff_hi']:.{dp}f})", f"{m['lift_pct']:+.1f}%", pv(m["p"])]
s += [P("4. Experiment: free delivery against control", h1),
      P("<b>Result: free delivery raised night orders at first, the effect faded, and over the 8 weeks it cost more margin than it brought in.</b>"),
      P("Was the randomisation sound?", h2),
      P(f"Yes, on every check available. Group sizes are {R['n_treatment']:,} and {R['n_control']:,} ({pv(R['srm_p'])} against a 50/50 split). City mix does not differ ({pv(R['city_p'])}). "
        f"Before launch, orders per user ({pv(R['pre_orders']['p'])}) and GMV per user ({pv(R['pre_gmv']['p'])}) do not differ. Every control night order paid Rs 25 and every free-delivery one paid Rs 0."),
      P("Effect over 8 weeks", h2),
      table([["Metric", "Free delivery", "Control", "Difference (95% CI)", "Lift", "Significance"],
             mrow("Conversion: share of assigned users with a night order", conv, 4), mrow("Frequency: night orders per assigned user", opu, 4), mrow("Night orders per user who ordered at night", freq),
             mrow("Night AOV (Rs)", aov), mrow("Margin before store cost, per night order (Rs)", mpo), mrow("Margin before store cost, per assigned user (Rs)", mpu),
             mrow("Day and night margin, per assigned user (Rs)", allm)], [50, 21, 17, 48, 16, 22]), Spacer(1, 4),
      P("Margin is shown before store cost because the store bill is fixed: it is the same whichever group orders. The extra orders came from existing night users ordering more often, not from a clear rise in the number of users. "
        "Orders per night user is a comparison after the fact, not a randomised one, so read it as description."),
      P("Novelty effect", h2), fig(lift_chart),
      P(f"The lift averaged {N['weeks_1_4']['lift_pct']:.0f}% in weeks 1 to 4 and {N['weeks_5_8']['lift_pct']:.0f}% in weeks 5 to 8. The downward trend is significant ({pv(N['slope_p'])}, tested on each user's own weekly slope). "
        f"In week 8 the lift was {abs(w8['lift_pct']):.0f}% (95% CI {w8['lift_lo']:.0f}% to {w8['lift_hi']:.0f}%). The 15% average in Q12 therefore overstates what to expect from now on."),
      P("Method", h2), P("Users were randomised, so users are the unit of analysis. All 42,000 assigned users count, including those who never ordered. Tests are Welch t-tests; the relative-lift intervals use the delta method; per-order metrics allow for several orders from one user."),
      P("Could this result be wrong?", h2),
      B("Week 8 is one week. The true lift could still be a few percent, but that would not pay for a Rs 25 giveaway on every order."),
      B("Seven metrics were tested without a multiple-comparison correction. The key results are far below any corrected threshold; the day-and-night margin result "
        f"({pv(allm['p'])}) is not, and should be read as suggestive."),
      B("Both groups share riders and stores. If free-delivery demand slowed control deliveries, the measured lift would be overstated."),
      B("The test ran for eight weeks from late September to late November, which may not represent the rest of the year."), PageBreak()]

# ---------------------------------------------------------------- 6. bonus + AI
s += [P("5. Bonus analysis", h1), P("Do night users order more during the day too?", h2),
      P(f"<b>We found no evidence that they do.</b> Since launch, night users placed {S['naive_day_orders']['treatment']:.2f} day orders each and other users {S['naive_day_orders']['control']:.2f} ({pv(S['naive_day_orders']['p'])}). "
        f"Compared with their own pre-launch ordering, night users changed by {S['diff_in_diff']['diff']:+.2f} orders relative to others ({pv(S['diff_in_diff']['p'])}). "
        f"The strongest test is the randomised one: free-delivery users placed {S['randomised']['lift_pct']:+.1f}% day orders (95% CI {S['randomised']['lift_lo']:.1f}% to {S['randomised']['lift_hi']:.1f}%, {pv(S['randomised']['p'])})."),
      P("Four-week night demand forecast", h2),
      P(f"<b>About {F['weekly'][0]['orders']:,.0f} night orders a week from 23 November to 20 December, give or take {F['band_pct']:.0f}%</b>, if all four cities stay open and the fee test continues. "
        f"The method is the average of the last 4 weeks with a day-of-week pattern. It had the lowest error of three methods when trained on early weeks and tested on later ones "
        f"({F['backtest_mape']['last 4 weeks']:.1f}% average error, against {F['backtest_mape']['all weeks']:.1f}% for all weeks and {F['backtest_mape']['linear trend']:.1f}% for a straight line). "
        "The band is the worst weekly miss in that test, not a formal confidence interval, and it ignores holidays."), fig(fc_chart, h=50),
      P("Ask the data", h2), P("The dashboard has a chat tab that turns plain-English questions into SQL and shows the query. It uses fixed rules, not a language model, so it cannot invent numbers. The cost is that it says it does not understand questions outside its list."),
      P("6. AI judgment", h1),
      P("<b>Where AI helped.</b> Claude Code (Anthropic) wrote the SQL, the statistics code, the dashboard, the tests and the first draft of this report, working from the brief and the dataset."),
      P("<b>How it was checked.</b> The 12 answers were recomputed from the raw CSV in pandas, sharing no code with the SQL, and all matched (tests/test_numbers.py). Row counts reconcile from raw to clean. "
        "The time-zone rule was checked against duplicates logged in both systems. Automated tests check that dashboard filters return the same numbers as the answer table. "
        "The limit: AI wrote both the SQL and the checks, so a wrong reading of the brief could pass both. The definitions above are stated in full so they can be challenged."),
      P("<b>Where it was wrong.</b> The dataset notes say refunds are 'linked by order_id', and the AI's first query joined on order_id directly. None of the 10,086 distinct refund rows matched, because refund IDs end in '-R'. "
        "Used as it was, that join would have reported zero refunds and a refund rate of 0%. A count of unmatched refunds exposed it. The fix strips the suffix, and a test now requires every refund to match a delivered order."),
      P("<b>A trap worth noting.</b> The 15% lift in Q12 is correct arithmetic, but reporting it alone would have supported the wrong decision. Splitting it by week showed that the effect had gone.")]


def footer(c, doc):
    c.setFont("Helvetica", 7.5); c.setFillColor(GREY)
    c.drawString(18 * mm, 9 * mm, "Zippto Night Owl report"); c.drawRightString(192 * mm, 9 * mm, f"Page {doc.page}")


out = ROOT / "report/Zippto_Night_Owl_Report.pdf"
SimpleDocTemplate(str(out), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=14 * mm, bottomMargin=15 * mm,
                  title="Zippto Night Owl report", author="").build(s, onFirstPage=footer, onLaterPages=footer)
print(out)
