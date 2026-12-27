"""Drives the real dashboard headlessly: filters change numbers correctly, tabs render, chat answers match SQL answers."""
import json, sys
from pathlib import Path
import duckdb, pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from ask import EXAMPLES, to_sql
A = {a["id"]: a["rows"] for a in json.loads((ROOT / "data/processed/answers.json").read_text())}


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect()
    c.execute(f"CREATE VIEW fact_orders AS SELECT * FROM '{(ROOT / 'data/processed/fact_orders.parquet').as_posix()}'")
    return c


def app(): return AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
def kpi(at): return {m.label: m.value for m in at.metric}


def test_loads_and_night_filter_matches_answers():
    at = app(); assert not at.exception
    assert kpi(at)["Orders"] == f"{A['Q3'][0][1]:,}"
    at.multiselect[1].set_value(["00-04 Night"]).run(); assert not at.exception
    k = kpi(at)
    assert k["Orders"] == f"{A['Q3'][0][0]:,}" and k["Margin / order"] == f"₹{A['Q6'][0][1]:,.2f}"
    assert k["Repeat rate"] == f"{A['Q8'][0][2]:.1f}%" and k["On-time"] == f"{A['Q5'][0][1]:.1f}%"
    at.multiselect[0].set_value(["Hyderabad"]).run()
    assert kpi(at)["Margin / order"] == f"₹{A['Q7'][0][1]:,.2f}"


def test_empty_selection_does_not_crash():
    at = app(); at.slider[0].set_value((1, 4)); at.multiselect[1].set_value(["00-04 Night"]).run()
    assert not at.exception and kpi(at)["Orders"] == "-"


def test_group_filter_and_drilldown():
    at = app()
    next(s for s in at.selectbox if s.label == "Experiment group").set_value("control").run()
    for label, v in (("1. City", "Mumbai"), ("2. Store", "SMUM00"), ("3. Hour", 1)):
        next(s for s in at.selectbox if s.label == label).set_value(v).run()
        assert not at.exception


@pytest.mark.parametrize("q", EXAMPLES)
def test_examples_run(con, q): assert con.execute(to_sql(q)).fetchall()


def test_chat_agrees_with_answers(con):
    run = lambda q: con.execute(to_sql(q)).fetchall()
    assert run("Which city loses the most margin at night?")[0] == (A["Q7"][0][0], A["Q7"][0][1])
    assert dict(run("On-time night vs day")) == {r[0]: r[1] for r in A["Q5"]}
    assert run("repeat rate at night")[0][0] == A["Q8"][0][2]
    assert dict(run("refund rate day vs night")) == {r[0]: r[1] for r in A["Q9"]}
    assert to_sql("what is the weather") is None
