"""Data loaders for the Streamlit retail analytics dashboard."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pandas as pd

PLATFORM_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_OUT_DIR = PLATFORM_ROOT / "local_validation" / "sample_output"
DOCS_DIR = PLATFORM_ROOT / "docs"
REF_JSON_PATH = PLATFORM_ROOT / "reference" / "country_region.json"


# Load pipeline reconciliation stats, DQ check results, and table row counts
def load_summary() -> dict[str, Any]:
    with open(SAMPLE_OUT_DIR / "summary.json", "r", encoding="utf-8") as fh:
        return json.load(fh)


# Load country-to-region reference mapping
def load_country_reference() -> pd.DataFrame:
    with open(REF_JSON_PATH, "r", encoding="utf-8") as fh:
        records = json.load(fh)
    return pd.DataFrame(records)


# Load pre-aggregated SQL analytical query result CSVs and enrich monthly metrics
def load_query_tables() -> dict[str, pd.DataFrame]:
    files = {
        "monthly_revenue": "query_monthly_net_revenue.csv",
        "top_stores": "query_top_10_stores_countries_by_gross_sales.csv",
        "top_products": "query_top_10_merchandise_products_by_gross_sales.csv",
        "top_customers": "query_top_5_customers_by_net_revenue.csv",
        "return_rate_region": "query_return_rate_by_region.csv",
        "customer_segments": "query_identified_vs_guest_customer_revenue.csv",
    }
    tables: dict[str, pd.DataFrame] = {}
    for key, fname in files.items():
        df = pd.read_csv(SAMPLE_OUT_DIR / fname)
        tables[key] = df

    mr = tables["monthly_revenue"].copy()
    mr["month_dt"] = pd.to_datetime(mr["year_month"] + "-01")
    mr["year"] = mr["month_dt"].dt.year
    mr["month_num"] = mr["month_dt"].dt.month
    mr["avg_order_value"] = (mr["net_revenue"] / mr["invoices"]).round(2)
    mr["mom_growth_pct"] = (mr["net_revenue"].pct_change() * 100).round(2)
    tables["monthly_revenue"] = mr
    return tables


# Load dimension tables, sample fact rows, and compute customer lifecycle fields
def load_star_schema_tables() -> dict[str, pd.DataFrame]:
    dim_product = pd.read_csv(SAMPLE_OUT_DIR / "dim_product.csv")
    dim_customer = pd.read_csv(SAMPLE_OUT_DIR / "dim_customer.csv")
    dim_store = pd.read_csv(SAMPLE_OUT_DIR / "dim_store.csv")
    dim_date = pd.read_csv(SAMPLE_OUT_DIR / "dim_date.csv")
    fact_sample = pd.read_csv(SAMPLE_OUT_DIR / "fact_sales_first1000.csv")

    dc = dim_customer.copy()
    dc["is_unknown"] = dc["customer_key"] == -1
    dc["first_order_dt"] = pd.to_datetime(dc["first_order_date"], errors="coerce")
    dc["last_order_dt"] = pd.to_datetime(dc["last_order_date"], errors="coerce")
    dataset_end = pd.Timestamp("2011-12-09")
    dc["lifespan_days"] = (dc["last_order_dt"] - dc["first_order_dt"]).dt.days
    dc["recency_days"] = (dataset_end - dc["last_order_dt"]).dt.days
    dc["cohort_month"] = dc["first_order_dt"].dt.to_period("M").astype(str)
    dc["buyer_type"] = dc.apply(
        lambda r: "Unknown / Guest"
        if r["is_unknown"]
        else ("Repeat Buyer" if r["lifespan_days"] > 0 else "Single-Day Buyer"),
        axis=1,
    )

    return {
        "dim_product": dim_product,
        "dim_customer": dc,
        "dim_store": dim_store,
        "dim_date": dim_date,
        "fact_sample": fact_sample,
    }


# Return absolute path to architecture.png if present
def get_architecture_image_path() -> str | None:
    p = DOCS_DIR / "architecture.png"
    return str(p) if p.exists() else None


# Read a markdown file from docs/ safely
def load_markdown_doc(filename: str) -> str:
    p = DOCS_DIR / filename
    if not p.exists():
        return f"Document `{filename}` not found."
    return p.read_text(encoding="utf-8")
