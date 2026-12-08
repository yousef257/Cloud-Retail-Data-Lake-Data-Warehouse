"""Build the static web dashboard bundle (data.js and architecture.png)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SAMPLE_OUT = ROOT / "local_validation" / "sample_output"
DOCS_DIR = ROOT / "docs"
WEB_DIR = ROOT / "web_dashboard"


# Aggregate sample_output CSVs and JSON into web_dashboard/data.js
def build_static_data() -> Path:
    WEB_DIR.mkdir(parents=True, exist_ok=True)

    summary = json.loads((SAMPLE_OUT / "summary.json").read_text(encoding="utf-8"))
    monthly = pd.read_csv(SAMPLE_OUT / "query_monthly_net_revenue.csv")
    monthly["avg_order_value"] = (monthly["net_revenue"] / monthly["invoices"]).round(2)
    monthly["mom_growth_pct"] = (monthly["net_revenue"].pct_change() * 100).round(2).fillna(0.0)

    top_stores = pd.read_csv(SAMPLE_OUT / "query_top_10_stores_countries_by_gross_sales.csv")
    top_products = pd.read_csv(SAMPLE_OUT / "query_top_10_merchandise_products_by_gross_sales.csv")
    top_customers = pd.read_csv(SAMPLE_OUT / "query_top_5_customers_by_net_revenue.csv")
    return_rates = pd.read_csv(SAMPLE_OUT / "query_return_rate_by_region.csv")
    segments = pd.read_csv(SAMPLE_OUT / "query_identified_vs_guest_customer_revenue.csv")

    dim_store = pd.read_csv(SAMPLE_OUT / "dim_store.csv")
    dim_product = pd.read_csv(SAMPLE_OUT / "dim_product.csv")
    dim_customer = pd.read_csv(SAMPLE_OUT / "dim_customer.csv")
    fact_sample = pd.read_csv(SAMPLE_OUT / "fact_sales_first1000.csv")

    prod_types = (
        dim_product["product_type"]
        .value_counts()
        .reset_index()
        .rename(columns={"index": "product_type", "count": "count"})
    )
    if list(prod_types.columns) != ["product_type", "count"]:
        prod_types.columns = ["product_type", "count"]

    dc = dim_customer.copy()
    dc["is_unknown"] = dc["customer_key"] == -1
    dc["first_dt"] = pd.to_datetime(dc["first_order_date"], errors="coerce")
    dc["last_dt"] = pd.to_datetime(dc["last_order_date"], errors="coerce")
    dc["lifespan_days"] = (dc["last_dt"] - dc["first_dt"]).dt.days
    dc["cohort_month"] = dc["first_dt"].dt.to_period("M").astype(str)
    known = dc[~dc["is_unknown"]].copy()
    known["buyer_type"] = known["lifespan_days"].apply(lambda d: "Repeat Buyer" if d > 0 else "Single-Day Buyer")

    buyer_split = known["buyer_type"].value_counts().reset_index()
    buyer_split.columns = ["buyer_type", "customers"]

    cohorts = (
        known.groupby("cohort_month", as_index=False)["customer_key"]
        .count()
        .rename(columns={"customer_key": "new_customers"})
        .sort_values("cohort_month")
    )

    cust_countries = (
        known.groupby("country", as_index=False)["customer_key"]
        .count()
        .rename(columns={"customer_key": "customers"})
        .sort_values("customers", ascending=False)
        .head(15)
    )

    payload = {
        "summary": summary,
        "monthly": monthly.to_dict(orient="records"),
        "top_stores": top_stores.to_dict(orient="records"),
        "top_products": top_products.to_dict(orient="records"),
        "top_customers": top_customers.to_dict(orient="records"),
        "return_rates": return_rates.to_dict(orient="records"),
        "segments": segments.to_dict(orient="records"),
        "dim_store": dim_store.fillna("").to_dict(orient="records"),
        "product_types": prod_types.to_dict(orient="records"),
        "dim_product": dim_product.fillna("").to_dict(orient="records"),
        "buyer_split": buyer_split.to_dict(orient="records"),
        "cohorts": cohorts.to_dict(orient="records"),
        "customer_countries": cust_countries.to_dict(orient="records"),
        "fact_sample": fact_sample.head(250).fillna("").to_dict(orient="records"),
    }

    data_js = WEB_DIR / "data.js"
    data_js.write_text(
        "window.RETAIL_DATA = " + json.dumps(payload, ensure_ascii=False) + ";\n",
        encoding="utf-8",
    )

    arch_src = DOCS_DIR / "architecture.png"
    if arch_src.exists():
        shutil.copy2(arch_src, WEB_DIR / "architecture.png")

    print(f"Built static data bundle: {data_js} ({data_js.stat().st_size:,} bytes)")
    return data_js


if __name__ == "__main__":
    build_static_data()
