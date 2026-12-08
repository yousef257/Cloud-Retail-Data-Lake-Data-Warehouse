"""Local validation pipeline mirroring the Synapse raw -> processed -> curated -> SQLite flow."""
import argparse
import json
import os
import re
import sqlite3
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REF_JSON = os.path.join(HERE, "..", "reference", "country_region.json")

NON_PRODUCT_TYPES = {
    "POST": "Shipping", "DOT": "Shipping", "C2": "Shipping", "CARRIAGE": "Shipping",
    "M": "Manual Entry", "BANK CHARGES": "Fee", "AMAZONFEE": "Fee", "CRUK": "Fee",
    "ADJUST": "Adjustment", "ADJUST2": "Adjustment", "B": "Adjustment",
    "D": "Discount", "S": "Samples", "PADS": "Other Non-Product",
}


# Classify a stock code into its product category
def classify_product(code: str) -> str:
    if re.fullmatch(r"\d{5}[A-Z]{0,3}", code):
        return "Merchandise"
    if code.startswith("GIFT_"):
        return "Gift Voucher"
    if code in NON_PRODUCT_TYPES:
        return NON_PRODUCT_TYPES[code]
    if code.startswith("TEST"):
        return "Test Record"
    return "Other"


# Print a timestamped status message
def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# Read raw CSV sheets as strings with source file tracking
def read_raw(raw_dir):
    frames = []
    for i, fn in enumerate(sorted(f for f in os.listdir(raw_dir) if f.endswith(".csv")), start=1):
        d = pd.read_csv(os.path.join(raw_dir, fn), dtype=str, keep_default_na=False, na_values=[""])
        d["source_file"] = fn
        d["source_rank"] = i
        frames.append(d)
    raw = pd.concat(frames, ignore_index=True)
    raw.columns = ["invoice_no", "stock_code", "description", "quantity", "invoice_ts",
                   "unit_price", "customer_id", "country", "source_file", "source_rank"]
    return raw


# Clean, deduplicate across files, quarantine invalid rows, and number lines
def to_processed(raw):
    stats = {"raw_rows": len(raw)}
    df = raw.copy()

    for c in ["invoice_no", "stock_code", "description", "customer_id", "country"]:
        df[c] = df[c].str.strip()
    df["stock_code"] = df["stock_code"].str.upper()
    df["description"] = df["description"].str.upper().str.replace(r"\s+", " ", regex=True)
    df["quantity"] = df["quantity"].astype("int64")
    df["unit_price"] = df["unit_price"].astype("float64").round(2)
    df["invoice_ts"] = pd.to_datetime(df["invoice_ts"])
    df["customer_id"] = df["customer_id"].str.replace(r"\.0$", "", regex=True)

    first_src = df.groupby("invoice_no")["source_rank"].transform("min")
    overlap = df["source_rank"] != first_src
    stats["dropped_cross_file_overlap"] = int(overlap.sum())
    stats["overlap_invoices"] = int(df.loc[overlap, "invoice_no"].nunique())
    df = df.loc[~overlap].copy()

    df["is_cancellation"] = df["invoice_no"].str.startswith("C")

    reason = np.select(
        [
            df["invoice_no"].str.startswith("A"),
            df["unit_price"] <= 0,
            (~df["is_cancellation"]) & (df["quantity"] <= 0),
            df["is_cancellation"] & (df["quantity"] > 0),
        ],
        ["INVOICE_ADJUSTMENT", "NON_POSITIVE_PRICE", "NON_POSITIVE_QTY_ON_SALE",
         "CANCEL_WITH_POSITIVE_QTY"],
        default="",
    )
    df["reject_reason"] = reason
    rejected = df[df["reject_reason"] != ""].copy()
    good = df[df["reject_reason"] == ""].drop(columns=["reject_reason"]).copy()
    stats["rejected_rows"] = len(rejected)
    stats["rejected_by_reason"] = rejected["reject_reason"].value_counts().to_dict()

    good = good.sort_values(["invoice_ts", "invoice_no", "stock_code", "description",
                             "quantity", "unit_price"], kind="mergesort").reset_index(drop=True)
    good["invoice_line_no"] = good.groupby("invoice_no").cumcount() + 1
    good["invoice_year"] = good["invoice_ts"].dt.year
    good["invoice_month"] = good["invoice_ts"].dt.month
    stats["processed_rows"] = len(good)
    return good, rejected, stats


# Build the calendar date dimension table
def build_dim_date(start="2009-01-01", end="2011-12-31"):
    d = pd.DataFrame({"full_date": pd.date_range(start, end, freq="D")})
    d["date_key"] = d.full_date.dt.strftime("%Y%m%d").astype(int)
    d["year"] = d.full_date.dt.year
    d["quarter"] = d.full_date.dt.quarter
    d["month"] = d.full_date.dt.month
    d["month_name"] = d.full_date.dt.month_name()
    d["year_month"] = d.full_date.dt.strftime("%Y-%m")
    d["week_of_year"] = d.full_date.dt.isocalendar().week.astype(int)
    d["day_of_month"] = d.full_date.dt.day
    d["day_of_week"] = d.full_date.dt.dayofweek + 1
    d["day_name"] = d.full_date.dt.day_name()
    d["is_weekend"] = d.day_of_week >= 6
    d["full_date"] = d.full_date.dt.date.astype(str)
    return d[["date_key", "full_date", "year", "quarter", "month", "month_name", "year_month",
              "week_of_year", "day_of_month", "day_of_week", "day_name", "is_weekend"]]


# Build all dimension tables and fact_sales from processed rows
def build_curated(p):
    cnt = (p.dropna(subset=["description"]).groupby(["stock_code", "description"]).size()
           .reset_index(name="n").sort_values(["stock_code", "n", "description"],
                                              ascending=[True, False, True]))
    best_desc = cnt.drop_duplicates("stock_code")[["stock_code", "description"]]
    price = (p.groupby("stock_code")["unit_price"].median().round(2).rename("median_unit_price")
             .reset_index())
    prod = pd.DataFrame({"stock_code": sorted(p["stock_code"].unique())})
    prod = prod.merge(best_desc, on="stock_code", how="left").merge(price, on="stock_code")
    prod["description"] = prod["description"].fillna("UNKNOWN")
    prod["product_type"] = prod["stock_code"].map(classify_product)
    prod["is_merchandise"] = prod["product_type"] == "Merchandise"
    prod.insert(0, "product_key", np.arange(1, len(prod) + 1))

    cust = (p.dropna(subset=["customer_id"])
            .sort_values("invoice_ts")
            .groupby("customer_id")
            .agg(first_order_date=("invoice_ts", "min"), last_order_date=("invoice_ts", "max"))
            .reset_index())
    cc = (p.dropna(subset=["customer_id"]).groupby(["customer_id", "country"]).size()
          .reset_index(name="n").sort_values(["customer_id", "n", "country"],
                                             ascending=[True, False, True])
          .drop_duplicates("customer_id")[["customer_id", "country"]])
    cust = cust.merge(cc, on="customer_id")
    cust["first_order_date"] = cust.first_order_date.dt.date.astype(str)
    cust["last_order_date"] = cust.last_order_date.dt.date.astype(str)
    cust = cust.sort_values("customer_id", key=lambda s: s.astype(int)).reset_index(drop=True)
    cust.insert(0, "customer_key", np.arange(1, len(cust) + 1))
    unknown = pd.DataFrame([{"customer_key": -1, "customer_id": "UNKNOWN", "first_order_date": None,
                             "last_order_date": None, "country": "Unspecified"}])
    cust = pd.concat([unknown, cust], ignore_index=True)

    ref = pd.DataFrame(json.load(open(REF_JSON)))
    stores = pd.DataFrame({"country": sorted(p["country"].unique())}).merge(ref, on="country", how="left")
    stores["region"] = stores["region"].fillna("Unspecified")
    stores["sub_region"] = stores["sub_region"].fillna("Unspecified")
    stores["country_code"] = stores["country_code"].fillna("XX")
    stores.insert(0, "store_key", np.arange(1, len(stores) + 1))
    stores.insert(1, "store_code", "WEB-" + stores["country_code"])
    stores.insert(2, "store_name", "Online Store - " + stores["country"])
    stores["channel"] = "Online"

    dd = build_dim_date()

    f = p.merge(prod[["stock_code", "product_key"]], on="stock_code", how="left")
    f = f.merge(cust[["customer_id", "customer_key"]], on="customer_id", how="left")
    f["customer_key"] = f["customer_key"].fillna(-1).astype("int64")
    f = f.merge(stores[["country", "store_key"]], on="country", how="left")
    f["date_key"] = f.invoice_ts.dt.strftime("%Y%m%d").astype(int)
    f["line_amount"] = (f.quantity * f.unit_price).round(2)
    f = f.sort_values(["invoice_ts", "invoice_no", "invoice_line_no"], kind="mergesort").reset_index(drop=True)
    f.insert(0, "sales_key", np.arange(1, len(f) + 1))
    fact = f[["sales_key", "invoice_no", "invoice_line_no", "date_key", "invoice_ts", "product_key",
              "customer_key", "store_key", "quantity", "unit_price", "line_amount",
              "is_cancellation"]].copy()
    fact["invoice_ts"] = fact.invoice_ts.dt.strftime("%Y-%m-%d %H:%M:%S")
    return {"dim_product": prod, "dim_customer": cust, "dim_store": stores, "dim_date": dd,
            "fact_sales": fact}


# Run completeness, validity, uniqueness, integrity, and reconciliation checks
def run_dq(raw, processed, rejected, stats, cur):
    fact, dp, dc, ds, dd = (cur[k] for k in ["fact_sales", "dim_product", "dim_customer",
                                              "dim_store", "dim_date"])
    results = []

    # Record a single data-quality check result
    def chk(name, layer, passed, detail, severity="ERROR"):
        results.append({"check": name, "layer": layer, "severity": severity,
                        "status": "PASS" if passed else ("FAIL" if severity == "ERROR" else "WARN"),
                        "detail": detail})

    recon = (stats["raw_rows"] - stats["dropped_cross_file_overlap"] - stats["rejected_rows"])
    chk("row_count_reconciliation raw->processed", "processed", recon == len(processed),
        f"raw {stats['raw_rows']:,} - overlap {stats['dropped_cross_file_overlap']:,} "
        f"- rejected {stats['rejected_rows']:,} = {recon:,}; processed = {len(processed):,}")
    chk("row_count_reconciliation processed->fact", "curated", len(processed) == len(fact),
        f"processed {len(processed):,} vs fact {len(fact):,}")
    for col in ["invoice_no", "stock_code", "quantity", "invoice_ts", "unit_price", "country"]:
        n = int(processed[col].isna().sum())
        chk(f"not_null processed.{col}", "processed", n == 0, f"{n} null values")
    chk("processed.unit_price > 0", "processed", bool((processed.unit_price > 0).all()),
        f"{int((processed.unit_price <= 0).sum())} violations")
    chk("sales have quantity > 0, cancellations < 0", "processed",
        bool(((~processed.is_cancellation) & (processed.quantity > 0)
              | processed.is_cancellation & (processed.quantity < 0)).all()), "sign rule")
    chk("invoice_ts within expected range", "processed",
        processed.invoice_ts.min() >= pd.Timestamp("2009-12-01") and
        processed.invoice_ts.max() < pd.Timestamp("2011-12-10"),
        f"{processed.invoice_ts.min()} .. {processed.invoice_ts.max()}")
    chk("invoice_no format (6 digits, optional C prefix)", "processed",
        bool(processed.invoice_no.str.fullmatch(r"C?\d{6}").all()),
        f"{int((~processed.invoice_no.str.fullmatch(r'C?\d{6}')).sum())} violations")
    chk("unique processed grain (invoice_no, invoice_line_no)", "processed",
        not processed.duplicated(["invoice_no", "invoice_line_no"]).any(), "grain uniqueness")
    chk("unique fact_sales.sales_key", "curated", fact.sales_key.is_unique, "PK")
    for t, k in [("dim_product", "product_key"), ("dim_customer", "customer_key"),
                 ("dim_store", "store_key"), ("dim_date", "date_key")]:
        chk(f"unique {t}.{k}", "curated", cur[t][k].is_unique, "PK")
    chk("unique dim_product.stock_code", "curated", dp.stock_code.is_unique, "natural key")
    chk("unique dim_customer.customer_id", "curated", dc.customer_id.is_unique, "natural key")
    for dim, key in [(dp, "product_key"), (dc, "customer_key"), (ds, "store_key"), (dd, "date_key")]:
        orphan = int((~fact[key].isin(dim[key])).sum())
        chk(f"referential integrity fact_sales.{key}", "curated", orphan == 0, f"{orphan} orphan rows")
    p_amt = round(float((processed.quantity * processed.unit_price).sum()), 2)
    f_amt = round(float(fact.line_amount.sum()), 2)
    chk("revenue reconciliation processed->fact", "curated", abs(p_amt - f_amt) < 1.0,
        f"processed {p_amt:,.2f} vs fact {f_amt:,.2f}")
    chk("line_amount = quantity * unit_price", "curated",
        bool(np.allclose(fact.line_amount, (fact.quantity * fact.unit_price).round(2))), "recomputed")
    guest = int((fact.customer_key == -1).sum())
    chk("share of rows without customer id", "curated", guest / len(fact) < 0.30,
        f"{guest:,} rows ({guest / len(fact):.1%}) mapped to customer_key = -1", severity="WARN")
    unk = int((dp.description == "UNKNOWN").sum())
    chk("products without description", "curated", unk == 0, f"{unk} products", severity="WARN")
    ncust_multi = int((p_multi := processed.dropna(subset=['customer_id'])
                       .groupby('customer_id').country.nunique() > 1).sum())
    chk("customers appearing in >1 country", "processed", ncust_multi == 0,
        f"{ncust_multi} customers (dim uses most frequent country)", severity="WARN")
    ext = int((processed.groupby("invoice_no").invoice_ts.nunique() > 1).sum())
    chk("invoices with >1 distinct timestamp", "processed", ext == 0,
        f"{ext} invoices (fact keeps line-level timestamp)", severity="WARN")
    return results


# Write a DataFrame to a gzip-compressed CSV file
def write_zone(df, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    df.to_csv(path, index=False, compression="gzip")


# Create and populate the local SQLite star-schema database
def load_sqlite(cur, db_path):
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    con.executescript(open(os.path.join(HERE, "sqlite_star_schema.sql")).read())
    for t in ["dim_date", "dim_product", "dim_customer", "dim_store", "fact_sales"]:
        d = cur[t].copy()
        for c in d.columns:
            if d[c].dtype == bool:
                d[c] = d[c].astype(int)
        d.to_sql(t, con, if_exists="append", index=False, chunksize=100_000)
    con.commit()
    return con


# Run the end-to-end local validation pipeline and save outputs
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    lake = os.path.join(a.out, "lake")

    log("reading raw")
    raw = read_raw(a.raw)
    write_zone(raw.drop(columns=["source_rank"]), os.path.join(lake, "raw", "online_retail", "online_retail_ii_all.csv.gz"))
    log("raw -> processed")
    processed, rejected, stats = to_processed(raw)
    write_zone(processed, os.path.join(lake, "processed", "online_retail_clean", "part.csv.gz"))
    write_zone(rejected, os.path.join(lake, "processed", "_rejected", "part.csv.gz"))
    log("processed -> curated")
    cur = build_curated(processed)
    for k, v in cur.items():
        write_zone(v, os.path.join(lake, "curated", k, "part.csv.gz"))
    log("data quality checks")
    dq = run_dq(raw, processed, rejected, stats, cur)
    log("loading SQLite warehouse")
    con = load_sqlite(cur, os.path.join(a.out, "warehouse.db"))
    q = re.split(r";\s*\n(?=-- )", open(os.path.join(HERE, "sample_queries.sql")).read())
    answers = {}
    for block in q:
        block = block.strip().strip(";")
        if not block:
            continue
        title = block.splitlines()[0].lstrip("- ").strip()
        res = pd.read_sql_query(block, con)
        answers[title] = res
    summary = {"stats": stats,
               "dq": dq,
               "rows": {k: len(v) for k, v in cur.items()}}
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=2, default=str)
    for t, d in answers.items():
        d.to_csv(os.path.join(a.out, "query_" + re.sub(r"\W+", "_", t.lower()).strip("_") + ".csv"), index=False)
    log("done")
    print(json.dumps(summary["stats"], indent=2, default=str))
    print(json.dumps(summary["rows"], indent=2))
    for r in dq:
        print(f"{r['status']:5} {r['check']:55} {r['detail']}")
    for t, d in answers.items():
        print("\n##", t)
        print(d.to_string(index=False))


if __name__ == "__main__":
    main()
