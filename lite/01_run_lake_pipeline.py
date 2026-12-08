"""Run the raw -> processed -> curated lake pipeline on ADLS Gen2 (LITE mode)."""
import io, json, os, sys, tempfile, datetime as dt
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "local_validation"))
sys.path.insert(0, HERE)
import run_pipeline as rp
from lake_store import AdlsStore, put_parquet


# Execute raw -> processed -> curated transforms and DQ checks against ADLS Gen2
def run(store):
    tmp = tempfile.mkdtemp()
    latest = {}
    for p in sorted(store.list("raw", "online_retail")):
        if p.endswith(".csv"):
            latest[os.path.basename(p)] = p
    if not latest: raise SystemExit("No CSV files found in raw/online_retail - upload them first.")
    os.makedirs(f"{tmp}/raw")
    for name, p in latest.items():
        open(f"{tmp}/raw/{name}", "wb").write(store.read("raw", p)); print("  downloaded", p)
    ref_bytes = store.read("raw", "reference/country_region.json")
    ref_path = f"{tmp}/country_region.json"; open(ref_path, "wb").write(ref_bytes)
    rp.REF_JSON = ref_path

    raw = rp.read_raw(f"{tmp}/raw")
    processed, rejected, stats = rp.to_processed(raw)
    for z in ("online_retail_clean", "_rejected", "_metrics", "reference"):
        store.rmdir("processed", z)
    for (y, m), g in processed.groupby(["invoice_year", "invoice_month"]):
        put_parquet(store, "processed", f"online_retail_clean/invoice_year={y}/invoice_month={m}/part-0.parquet",
                    g.drop(columns=["invoice_year", "invoice_month"]))
    put_parquet(store, "processed", "_rejected/part-0.parquet", rejected)
    metrics = pd.DataFrame([{"raw_rows": stats["raw_rows"],
                             "dropped_cross_file_overlap": stats["dropped_cross_file_overlap"],
                             "overlap_invoices": stats["overlap_invoices"],
                             "rejected_rows": stats["rejected_rows"], "processed_rows": stats["processed_rows"],
                             "run_ts": pd.Timestamp.utcnow().tz_localize(None)}])
    put_parquet(store, "processed", "_metrics/run_metrics/part-0.parquet", metrics)
    put_parquet(store, "processed", "reference/country_region/part-0.parquet", pd.DataFrame(json.loads(ref_bytes)))

    cur = rp.build_curated(processed)
    cur["fact_sales"]["invoice_ts"] = pd.to_datetime(cur["fact_sales"]["invoice_ts"])
    for c in ("first_order_date", "last_order_date"):
        cur["dim_customer"][c] = pd.to_datetime(cur["dim_customer"][c])
    cur["dim_date"]["full_date"] = pd.to_datetime(cur["dim_date"]["full_date"])
    for name, df in cur.items():
        store.rmdir("curated", name)
        put_parquet(store, "curated", f"{name}/part-0.parquet", df)

    dq = rp.run_dq(raw, processed, rejected, stats, cur)
    res = pd.DataFrame(dq).rename(columns={"check": "check"})
    res["run_ts"] = pd.Timestamp.utcnow().tz_localize(None)
    put_parquet(store, "curated", f"_dq/dq_results/part-{dt.datetime.utcnow():%Y%m%d%H%M%S}.parquet", res)
    for r in dq: print(f"  {r['status']:5} {r['check']}")
    failed = [r for r in dq if r["status"] == "FAIL"]
    if failed: raise SystemExit(f"{len(failed)} ERROR-level data-quality check(s) failed")
    print(f"\nDONE: processed {stats['processed_rows']:,} rows; fact_sales {len(cur['fact_sales']):,} rows; "
          f"{sum(r['status']=='PASS' for r in dq)} checks passed")


if __name__ == "__main__":
    run(AdlsStore(sys.argv[1]))
