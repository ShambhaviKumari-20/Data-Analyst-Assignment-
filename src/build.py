"""Raw CSVs -> cleaned tables, the 12 answers, and data-quality counts.  Run: python src/build.py"""
import io, json, re, urllib.request, zipfile
from pathlib import Path
import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/processed"
URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"


def load_raw(con):
    if not (RAW / "orders.csv").exists():
        RAW.mkdir(parents=True, exist_ok=True)
        zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(URL).read())).extractall(RAW)
    # Everything is read as text so nothing gets silently converted before we have looked at it.
    con.execute(f"CREATE TABLE raw_orders AS SELECT row_number() OVER () AS row_no, * "
                f"FROM read_csv('{(RAW / 'orders.csv').as_posix()}', all_varchar=true)")
    for table, file in {"raw_customers": "customers", "raw_stores": "stores", "raw_riders": "riders",
                        "raw_experiment": "experiment_assignment", "raw_rider_cost": "cost_rider_by_hour"}.items():
        con.execute(f"CREATE TABLE {table} AS SELECT * FROM read_csv('{(RAW / file).as_posix()}.csv', all_varchar=true)")
    c = json.loads((RAW / "cost_sheet.json").read_text())
    con.execute("CREATE TABLE costs AS SELECT ?::DOUBLE gross_margin, ?::DOUBLE packaging_cost, ?::DOUBLE night_store_cost",
                [c["gross_margin_on_goods"], c["packaging_cost_per_order"], c["night_store_cost_per_store_per_night_inr"]])


def parse_questions():
    """Split 03_questions.sql into [(id, title, sql)]."""
    text = (ROOT / "sql/03_questions.sql").read_text()
    return [(q, title.strip(), sql.strip()) for q, title, sql in
            re.findall(r"-- (Q\d+): (.*?)\n(.*?;)", text, flags=re.S)]


def data_quality(con):
    one = lambda s: con.sql(s).fetchall()[0][0]
    raw = one("SELECT count(*) FROM raw_orders")
    dedup = one("SELECT count(*) FROM orders_dedup")
    test = one("SELECT count(*) FROM orders_dedup WHERE is_test")
    refunds = one("SELECT count(*) FROM refunds")
    cancelled = one("SELECT count(*) FROM orders_dedup WHERE status='CANCELLED' AND NOT is_test")
    final = one("SELECT count(*) FROM delivered")
    assert raw - (raw - dedup) - test - refunds - cancelled == final, "row waterfall does not reconcile"
    return {
        "waterfall": [["Raw rows", raw, raw], ["Duplicate rows removed", dedup - raw, dedup],
                      ["Test orders removed", -test, dedup - test],
                      ["Refund rows moved to a column", -refunds, dedup - test - refunds],
                      ["Cancelled orders excluded", -cancelled, final]],
        "raw": raw, "duplicates": raw - dedup, "final": final, "cancelled": cancelled, "refund_rows": refunds,
        "refund_rows_raw": one("SELECT count(*) FROM raw_orders WHERE status='REFUNDED'"),
        "test_raw": one("SELECT count(*) FROM raw_orders WHERE is_test='True'"), "test_after_dedup": test,
        "utc_rows": one("SELECT count(*) FROM orders_typed WHERE was_utc"),
        "city_spellings": one("SELECT count(DISTINCT city) FROM raw_orders"),
        "city_rows_fixed": one("SELECT count(*) FROM orders_typed WHERE city_raw <> city"),
        "night_since_launch_correct": one("SELECT count(*) FROM delivered WHERE is_night AND since_launch"),
        # what we would have counted as night had the UTC stamps been read as IST
        "night_since_launch_if_utc_ignored": one("""SELECT count(*) FROM orders_dedup
            WHERE status='DELIVERED' AND NOT is_test
              AND hour(created_ist - CASE WHEN was_utc THEN INTERVAL 330 MINUTE ELSE INTERVAL 0 MINUTE END) < 4
              AND created_ist - CASE WHEN was_utc THEN INTERVAL 330 MINUTE ELSE INTERVAL 0 MINUTE END >= TIMESTAMP '2026-09-28'"""),
        "refunds_in_other_period": one("SELECT count(*) FROM refunds r JOIN delivered d USING(order_id) WHERE (hour(r.refunded_ist)<4) <> d.is_night"),
    }


def main():
    con = duckdb.connect()
    load_raw(con)
    for f in ("01_clean.sql", "02_margin.sql"):
        con.execute((ROOT / "sql" / f).read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    answers = []
    for q, title, sql in parse_questions():
        rel = con.sql(sql)
        answers.append({"id": q, "title": title, "sql": sql, "columns": rel.columns, "rows": rel.fetchall()})
    (OUT / "answers.json").write_text(json.dumps(answers, indent=1))
    (OUT / "data_quality.json").write_text(json.dumps(data_quality(con), indent=1))
    for table, order in {"fact_orders": "created_ist, order_id", "store_nights": "store_id, night"}.items():
        con.execute(f"COPY (SELECT * FROM {table} ORDER BY {order}) TO '{(OUT / table).as_posix()}.parquet' (FORMAT parquet, COMPRESSION zstd)")
    con.execute(f"COPY (SELECT e.customer_id, e.experiment_group, c.city FROM raw_experiment e JOIN raw_customers c USING(customer_id) ORDER BY 1) "
                f"TO '{(OUT / 'users').as_posix()}.parquet' (FORMAT parquet, COMPRESSION zstd)")
    return con


if __name__ == "__main__":
    main()
    for a in json.loads((OUT / "answers.json").read_text()):
        print(a["id"], a["title"], "\n   ", a["columns"], *a["rows"], sep="\n    ")
    print(json.dumps(json.loads((OUT / "data_quality.json").read_text()), indent=1))
