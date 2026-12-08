"""Interactive Streamlit dashboard for the Cloud Retail Data Platform."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from data_loader import (
    get_architecture_image_path,
    load_markdown_doc,
    load_query_tables,
    load_star_schema_tables,
    load_summary,
)

st.set_page_config(
    page_title="Cloud Retail Data Platform | Interactive Dashboard",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2rem;
    }
    .hero-banner {
        background: linear-gradient(135deg, #0F2744 0%, #1E4E8C 60%, #0D9488 100%);
        color: #FFFFFF;
        padding: 1.4rem 1.8rem;
        border-radius: 14px;
        margin-bottom: 1.2rem;
        box-shadow: 0 8px 24px rgba(15, 39, 68, 0.16);
    }
    .hero-banner h1 {
        margin: 0 0 0.35rem 0;
        font-size: 1.75rem;
        font-weight: 700;
        color: #FFFFFF;
    }
    .hero-banner p {
        margin: 0;
        font-size: 0.96rem;
        color: #E2E8F0;
    }
    .badge-row {
        margin-top: 0.65rem;
        display: flex;
        flex-wrap: wrap;
        gap: 0.45rem;
    }
    .badge {
        background: rgba(255, 255, 255, 0.15);
        border: 1px solid rgba(255, 255, 255, 0.25);
        color: #FFFFFF;
        padding: 0.2rem 0.65rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .kpi-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid #1E64C8;
        border-radius: 12px;
        padding: 0.95rem 1.05rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .kpi-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }
    .kpi-value {
        font-size: 1.55rem;
        font-weight: 700;
        color: #0F172A;
        margin-top: 0.2rem;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #0D9488;
        margin-top: 0.15rem;
        font-weight: 500;
    }
    .section-note {
        background: #F8FAFC;
        border-left: 4px solid #1E64C8;
        padding: 0.75rem 1rem;
        border-radius: 0 8px 8px 0;
        font-size: 0.9rem;
        color: #334155;
        margin-bottom: 1rem;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

PALETTE = ["#1E64C8", "#0D9488", "#F59E0B", "#EF4444", "#6366F1", "#10B981", "#8B5CF6"]


# Load and cache summary stats, query CSVs, and star schema tables
@st.cache_data
def get_all_data():
    return {
        "summary": load_summary(),
        "queries": load_query_tables(),
        "star": load_star_schema_tables(),
    }


# Render a styled KPI metric card
def kpi_card(label: str, value: str, sub: str, accent: str = "#1E64C8") -> None:
    st.markdown(
        f"""
        <div class="kpi-card" style="border-top-color: {accent};">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{sub}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# Render the top hero banner with dataset and data-quality badges
def render_hero(summary: dict) -> None:
    stats = summary["stats"]
    dq = summary["dq"]
    n_pass = sum(1 for r in dq if r["status"] == "PASS")
    n_warn = sum(1 for r in dq if r["status"] == "WARN")
    n_fail = sum(1 for r in dq if r["status"] == "FAIL")
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>Cloud Retail Data Lake &amp; Data Warehouse Platform</h1>
            <p>End-to-end Azure ADLS Gen2 &bull; Synapse Spark / SQL &amp; LITE DuckDB Execution &bull; UCI Online Retail II (2009–2011)</p>
            <div class="badge-row">
                <span class="badge">Raw Lines: {stats['raw_rows']:,}</span>
                <span class="badge">Curated Fact Rows: {stats['processed_rows']:,}</span>
                <span class="badge">DQ Audit: {n_pass} PASS &bull; {n_warn} WARN &bull; {n_fail} FAIL</span>
                <span class="badge">Star Schema: 5 Tables &bull; 43 Storefronts</span>
                <span class="badge">Execution Mode: LITE (ADLS Gen2 + DuckDB) &amp; Synapse Design</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# Render KPIs, monthly revenue trend, and customer segment breakdown
def render_executive_overview(data: dict, month_range: tuple[str, str]) -> None:
    summary = data["summary"]
    queries = data["queries"]
    mr = queries["monthly_revenue"]
    mr_filt = mr[(mr["year_month"] >= month_range[0]) & (mr["year_month"] <= month_range[1])].copy()

    total_rev = mr_filt["net_revenue"].sum()
    total_inv = mr_filt["invoices"].sum()
    avg_aov = total_rev / total_inv if total_inv else 0.0
    peak_row = mr_filt.loc[mr_filt["net_revenue"].idxmax()] if not mr_filt.empty else None

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        kpi_card("Net Revenue (Selected)", f"£{total_rev / 1e6:.2f}M", f"£{total_rev:,.2f} GBP", "#1E64C8")
    with c2:
        kpi_card("Total Invoices", f"{total_inv:,}", f"Avg Order Value: £{avg_aov:,.2f}", "#0D9488")
    with c3:
        peak_txt = f"{peak_row['year_month']} (£{peak_row['net_revenue'] / 1e6:.2f}M)" if peak_row is not None else "N/A"
        kpi_card("Peak Month", peak_txt, "Holiday Q4 Seasonal Spike", "#F59E0B")
    with c4:
        kpi_card(
            "Curated Fact Rows",
            f"{summary['rows']['fact_sales']:,}",
            f"From {summary['stats']['raw_rows']:,} raw rows",
            "#6366F1",
        )
    with c5:
        n_pass = sum(1 for r in summary["dq"] if r["status"] == "PASS")
        kpi_card("Data Quality Gate", f"{n_pass}/{len(summary['dq'])} PASS", "0 Failures • 2 Warnings", "#10B981")

    st.markdown("<br>", unsafe_allow_html=True)

    col_left, col_right = st.columns([2.1, 1.0])
    with col_left:
        st.subheader("Monthly Net Revenue & Invoice Volume")
        fig = make_subplots(specs=[[{"secondary_y": True}]])
        fig.add_trace(
            go.Bar(
                x=mr_filt["year_month"],
                y=mr_filt["net_revenue"],
                name="Net Revenue (GBP)",
                marker_color="#1E64C8",
                opacity=0.88,
                hovertemplate="<b>%{x}</b><br>Net Revenue: £%{y:,.2f}<extra></extra>",
            ),
            secondary_y=False,
        )
        fig.add_trace(
            go.Scatter(
                x=mr_filt["year_month"],
                y=mr_filt["invoices"],
                name="Invoices",
                mode="lines+markers",
                line=dict(color="#0D9488", width=2.5),
                marker=dict(size=6),
                hovertemplate="<b>%{x}</b><br>Invoices: %{y:,}<extra></extra>",
            ),
            secondary_y=True,
        )
        fig.update_layout(
            height=410,
            margin=dict(l=20, r=20, t=25, b=20),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            hovermode="x unified",
            template="plotly_white",
        )
        fig.update_yaxes(title_text="Net Revenue (£)", secondary_y=False)
        fig.update_yaxes(title_text="Distinct Invoices", secondary_y=True)
        st.plotly_chart(fig, use_container_width=True)

    with col_right:
        st.subheader("Identified vs. Guest Checkout Revenue")
        seg = queries["customer_segments"].copy()
        fig_seg = px.pie(
            seg,
            names="segment",
            values="net_revenue",
            hole=0.55,
            color="segment",
            color_discrete_map={"Identified customer": "#1E64C8", "Guest / unknown": "#F59E0B"},
        )
        fig_seg.update_traces(
            textposition="inside",
            textinfo="percent+label",
            hovertemplate="<b>%{label}</b><br>Net Revenue: £%{value:,.2f}<br>Share: %{percent}<extra></extra>",
        )
        fig_seg.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10), showlegend=False)
        st.plotly_chart(fig_seg, use_container_width=True)
        st.dataframe(
            seg.assign(net_revenue_gbp=seg["net_revenue"].map(lambda x: f"£{x:,.2f}"))[
                ["segment", "net_revenue_gbp", "invoices"]
            ],
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Month-over-Month Revenue & Average Order Value Table")
    st.dataframe(
        mr_filt[["year_month", "net_revenue", "invoices", "avg_order_value", "mom_growth_pct"]].rename(
            columns={
                "year_month": "Month",
                "net_revenue": "Net Revenue (£)",
                "invoices": "Invoices",
                "avg_order_value": "Avg Order Value (£)",
                "mom_growth_pct": "MoM Growth (%)",
            }
        ),
        use_container_width=True,
        hide_index=True,
    )


# Render storefront sales, regional return rates, and store directory
def render_geography_tab(data: dict, selected_regions: list[str]) -> None:
    queries = data["queries"]
    dim_store = data["star"]["dim_store"]

    top_stores = queries["top_stores"].copy()
    ret_region = queries["return_rate_region"].copy()
    if selected_regions:
        top_stores_filt = top_stores[top_stores["region"].isin(selected_regions)]
        ret_region_filt = ret_region[ret_region["region"].isin(selected_regions)]
        stores_filt = dim_store[dim_store["region"].isin(selected_regions)]
    else:
        top_stores_filt = top_stores
        ret_region_filt = ret_region
        stores_filt = dim_store

    st.markdown(
        '<div class="section-note"><strong>Modeling Note:</strong> Because UCI Online Retail II has no physical store ID, '
        "<code>dim_store</code> models each invoice country as an online storefront (e.g., <code>WEB-GB</code>, <code>WEB-FR</code>) "
        "enriched with ISO-2 codes, regions, and sub-regions from <code>reference/country_region.json</code>.</div>",
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns([1.3, 1.0])
    with c1:
        st.subheader("Top 10 Storefronts (Countries) by Gross Sales")
        exclude_uk = st.checkbox("Exclude United Kingdom to inspect international markets", value=False)
        plot_df = top_stores_filt.copy()
        if exclude_uk:
            plot_df = plot_df[plot_df["store_name"] != "Online Store - United Kingdom"]
        fig_bar = px.bar(
            plot_df.sort_values("gross_sales"),
            x="gross_sales",
            y="store_name",
            color="region",
            orientation="h",
            text_auto=".3s",
            color_discrete_sequence=PALETTE,
        )
        fig_bar.update_layout(
            height=420,
            margin=dict(l=10, r=20, t=20, b=20),
            xaxis_title="Gross Sales (£)",
            yaxis_title="",
            template="plotly_white",
        )
        st.plotly_chart(fig_bar, use_container_width=True)

    with c2:
        st.subheader("Return Rate (%) by Region")
        fig_ret = px.bar(
            ret_region_filt.sort_values("return_rate_pct", ascending=True),
            x="return_rate_pct",
            y="region",
            orientation="h",
            text="return_rate_pct",
            color="return_rate_pct",
            color_continuous_scale="Tealrose",
        )
        fig_ret.update_traces(texttemplate="%{text:.2f}%", textposition="outside")
        fig_ret.update_layout(
            height=420,
            margin=dict(l=10, r=30, t=20, b=20),
            xaxis_title="Cancellation / Return Rate (%)",
            yaxis_title="",
            coloraxis_showscale=False,
            template="plotly_white",
        )
        st.plotly_chart(fig_ret, use_container_width=True)

    st.subheader(f"All Virtual Online Storefronts ({len(stores_filt)} of {len(dim_store)} shown)")
    r_counts = stores_filt.groupby("region", as_index=False)["store_key"].count().rename(columns={"store_key": "storefronts"})
    col_a, col_b = st.columns([1, 2])
    with col_a:
        fig_reg = px.pie(r_counts, names="region", values="storefronts", hole=0.45, color_discrete_sequence=PALETTE)
        fig_reg.update_layout(height=300, margin=dict(l=5, r=5, t=10, b=10))
        st.plotly_chart(fig_reg, use_container_width=True)
    with col_b:
        st.dataframe(stores_filt, use_container_width=True, hide_index=True, height=300)


# Render top products, top customers, catalog explorer, and customer cohorts
def render_products_customers_tab(data: dict) -> None:
    queries = data["queries"]
    dim_product = data["star"]["dim_product"]
    dim_customer = data["star"]["dim_customer"]

    st.subheader("Top Performers (Full 1.04M-Row Warehouse Queries)")
    c1, c2 = st.columns([1.4, 1.0])
    with c1:
        metric_choice = st.radio(
            "Rank Top 10 Merchandise Products by:",
            ["Gross Sales (£)", "Units Sold"],
            horizontal=True,
        )
        tp = queries["top_products"].copy()
        tp["short_label"] = tp["stock_code"] + " — " + tp["description"].str.slice(0, 26)
        col_y = "gross_sales" if metric_choice == "Gross Sales (£)" else "units"
        fig_tp = px.bar(
            tp.sort_values(col_y),
            x=col_y,
            y="short_label",
            orientation="h",
            text_auto=".3s",
            color_discrete_sequence=["#1E64C8"],
            hover_data=["stock_code", "description", "units", "gross_sales"],
        )
        fig_tp.update_layout(
            height=400,
            margin=dict(l=10, r=20, t=15, b=15),
            xaxis_title=metric_choice,
            yaxis_title="",
            template="plotly_white",
        )
        st.plotly_chart(fig_tp, use_container_width=True)

    with c2:
        st.markdown("**Top 5 Identified Customers by Net Revenue**")
        tc = queries["top_customers"].copy()
        fig_tc = px.bar(
            tc.sort_values("net_revenue"),
            x="net_revenue",
            y="customer_id",
            color="country",
            orientation="h",
            text_auto=".3s",
            color_discrete_sequence=PALETTE,
        )
        fig_tc.update_layout(
            height=260,
            margin=dict(l=10, r=20, t=10, b=10),
            xaxis_title="Net Revenue (£)",
            yaxis_title="Customer ID",
            yaxis_type="category",
            template="plotly_white",
        )
        st.plotly_chart(fig_tc, use_container_width=True)
        st.dataframe(tc, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("Product Catalog Explorer (4,759 Stock Codes)")
    p1, p2 = st.columns([1.0, 1.8])
    with p1:
        ptype_counts = dim_product["product_type"].value_counts().reset_index()
        ptype_counts.columns = ["product_type", "count"]
        fig_pt = px.bar(
            ptype_counts.sort_values("count"),
            x="count",
            y="product_type",
            orientation="h",
            text="count",
            color_discrete_sequence=["#0D9488"],
        )
        fig_pt.update_layout(
            height=340,
            margin=dict(l=10, r=20, t=10, b=10),
            xaxis_title="Number of Stock Codes",
            yaxis_title="",
            template="plotly_white",
        )
        st.plotly_chart(fig_pt, use_container_width=True)

    with p2:
        f_col1, f_col2 = st.columns(2)
        with f_col1:
            search_sku = st.text_input("Search Stock Code or Description", placeholder="e.g. CAKESTAND or 85123A")
        with f_col2:
            sel_types = st.multiselect(
                "Filter Product Type",
                options=sorted(dim_product["product_type"].unique().tolist()),
                default=[],
            )
        dp_filt = dim_product.copy()
        if sel_types:
            dp_filt = dp_filt[dp_filt["product_type"].isin(sel_types)]
        if search_sku.strip():
            q = search_sku.strip().upper()
            dp_filt = dp_filt[
                dp_filt["stock_code"].astype(str).str.upper().str.contains(q, na=False)
                | dp_filt["description"].astype(str).str.upper().str.contains(q, na=False)
            ]
        st.caption(f"Showing {len(dp_filt):,} of {len(dim_product):,} products")
        st.dataframe(dp_filt.head(500), use_container_width=True, hide_index=True, height=270)

    st.divider()
    st.subheader("Customer Directory & Lifecycle Analysis (5,939 Identified + Unknown -1)")
    known_cust = dim_customer[~dim_customer["is_unknown"]].copy()
    cc1, cc2, cc3 = st.columns([1.0, 1.2, 1.3])
    with cc1:
        buyer_counts = known_cust["buyer_type"].value_counts().reset_index()
        buyer_counts.columns = ["buyer_type", "customers"]
        fig_bt = px.pie(
            buyer_counts,
            names="buyer_type",
            values="customers",
            hole=0.5,
            color_discrete_sequence=["#1E64C8", "#F59E0B"],
        )
        fig_bt.update_layout(title="Repeat vs. Single-Day Customers", height=300, margin=dict(l=5, r=5, t=40, b=5))
        st.plotly_chart(fig_bt, use_container_width=True)

    with cc2:
        cohort_df = (
            known_cust.groupby("cohort_month", as_index=False)["customer_key"]
            .count()
            .rename(columns={"customer_key": "new_customers"})
            .sort_values("cohort_month")
        )
        fig_coh = px.area(
            cohort_df,
            x="cohort_month",
            y="new_customers",
            color_discrete_sequence=["#0D9488"],
            title="New Identified Customer Acquisition by Month",
        )
        fig_coh.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10), template="plotly_white")
        st.plotly_chart(fig_coh, use_container_width=True)

    with cc3:
        cust_country = st.selectbox(
            "Filter Customer Directory by Country",
            options=["All Countries"] + sorted(dim_customer["country"].dropna().unique().tolist()),
        )
        dc_filt = dim_customer if cust_country == "All Countries" else dim_customer[dim_customer["country"] == cust_country]
        st.caption(f"Customers matching filter: {len(dc_filt):,}")
        st.dataframe(
            dc_filt[["customer_key", "customer_id", "country", "first_order_date", "last_order_date", "lifespan_days", "buyer_type"]].head(500),
            use_container_width=True,
            hide_index=True,
            height=240,
        )


# Render reconciliation funnel, quarantine breakdown, DQ scorecard, and fact preview
def render_dq_audit_tab(data: dict) -> None:
    summary = data["summary"]
    stats = summary["stats"]
    dq_df = pd.DataFrame(summary["dq"])
    fact_sample = data["star"]["fact_sample"]

    c1, c2 = st.columns([1.2, 1.0])
    with c1:
        st.subheader("Row Reconciliation Funnel (Raw → Curated)")
        funnel_df = pd.DataFrame(
            {
                "Stage": [
                    "1. Raw (Both Excel Sheets)",
                    "2. After Overlap Removal (-22,523)",
                    "3. Curated Fact Sales (-6,049 Quarantined)",
                ],
                "Rows": [
                    stats["raw_rows"],
                    stats["raw_rows"] - stats["dropped_cross_file_overlap"],
                    stats["processed_rows"],
                ],
            }
        )
        fig_fun = px.funnel(funnel_df, x="Rows", y="Stage", color_discrete_sequence=["#1E64C8"])
        fig_fun.update_layout(height=320, margin=dict(l=10, r=20, t=15, b=15), template="plotly_white")
        st.plotly_chart(fig_fun, use_container_width=True)

    with c2:
        st.subheader("Quarantined Rows Breakdown (6,049 Total)")
        rej = pd.DataFrame(list(stats["rejected_by_reason"].items()), columns=["Reason", "Rows"])
        fig_rej = px.bar(
            rej.sort_values("Rows"),
            x="Rows",
            y="Reason",
            orientation="h",
            text="Rows",
            color_discrete_sequence=["#EF4444"],
        )
        fig_rej.update_layout(height=320, margin=dict(l=10, r=25, t=15, b=15), template="plotly_white")
        st.plotly_chart(fig_rej, use_container_width=True)

    st.subheader("30-Check Data Quality Scorecard")
    f1, f2, f3 = st.columns(3)
    with f1:
        layer_f = st.multiselect("Layer", sorted(dq_df["layer"].unique()), default=sorted(dq_df["layer"].unique()))
    with f2:
        status_f = st.multiselect("Status", sorted(dq_df["status"].unique()), default=sorted(dq_df["status"].unique()))
    with f3:
        sev_f = st.multiselect("Severity", sorted(dq_df["severity"].unique()), default=sorted(dq_df["severity"].unique()))

    dq_filt = dq_df[
        dq_df["layer"].isin(layer_f) & dq_df["status"].isin(status_f) & dq_df["severity"].isin(sev_f)
    ]
    st.dataframe(dq_filt, use_container_width=True, hide_index=True, height=340)

    st.divider()
    st.subheader("Line-Level Fact Preview (First 1,000 Rows of fact_sales)")
    st.caption(
        "Note: The archive includes the first 1,000 rows of `fact_sales` as a sample preview; "
        "all KPIs and charts on earlier tabs reflect the full 1,038,799-row warehouse run."
    )
    cancel_opt = st.radio("Transaction Type Filter (Sample)", ["All (1,000)", "Sales Only", "Cancellations Only"], horizontal=True)
    fs = fact_sample.copy()
    if cancel_opt == "Sales Only":
        fs = fs[fs["is_cancellation"] == False]
    elif cancel_opt == "Cancellations Only":
        fs = fs[fs["is_cancellation"] == True]
    st.dataframe(fs, use_container_width=True, hide_index=True, height=300)


# Render architecture diagram, star schema summary, and Synapse vs LITE comparison
def render_architecture_tab(data: dict) -> None:
    summary = data["summary"]
    rows_map = summary["rows"]

    st.subheader("Cloud Architecture Diagram")
    arch_img = get_architecture_image_path()
    if arch_img:
        st.image(arch_img, caption="Cloud Retail Data Lake & Data Warehouse Architecture (ADLS Gen2 + Synapse / LITE)", use_container_width=True)

    st.subheader("Star Schema Table Sizes & Data Dictionary")
    schema_df = pd.DataFrame(
        [
            {"Table": "fact_sales", "Role": "Fact (Grain: 1 invoice line)", "Rows": rows_map["fact_sales"], "Key": "sales_key (PK)"},
            {"Table": "dim_product", "Role": "Dimension (Stock codes)", "Rows": rows_map["dim_product"], "Key": "product_key (PK)"},
            {"Table": "dim_customer", "Role": "Dimension (SCD Type 1 + -1 Guest)", "Rows": rows_map["dim_customer"], "Key": "customer_key (PK)"},
            {"Table": "dim_store", "Role": "Dimension (Country Web Storefronts)", "Rows": rows_map["dim_store"], "Key": "store_key (PK)"},
            {"Table": "dim_date", "Role": "Dimension (2009-01-01 .. 2011-12-31)", "Rows": rows_map["dim_date"], "Key": "date_key (PK)"},
        ]
    )
    st.dataframe(schema_df, use_container_width=True, hide_index=True)

    with st.expander("View Full Data Dictionary (docs/data_dictionary.md)", expanded=False):
        st.markdown(load_markdown_doc("data_dictionary.md"))

    st.subheader("Target Azure Synapse Design vs. Executed LITE Mode")
    comp_df = pd.DataFrame(
        [
            ("Data Lake Storage", "ADLS Gen2 (HNS on, LRS): raw / processed / curated", "Same real ADLS Gen2 account (stretail263205)"),
            ("Transformations", "Synapse Spark Pool (PySpark notebooks 01–03)", "Python + pandas (lite/01_run_lake_pipeline.py)"),
            ("Storage Format", "Snappy Parquet, partitioned by year/month", "Same Snappy Parquet via pandas + pyarrow"),
            ("Lake SQL Layer", "Synapse Serverless SQL (OPENROWSET & semantic.* views)", "DuckDB lake.* & semantic.* views (lite/02_sql_layer_duckdb.py)"),
            ("Data Warehouse", "Synapse Dedicated SQL Pool (DW100c, stg/dw/ops)", "DuckDB dw.* persisted to curated/_warehouse/retail_dw.duckdb"),
            ("Data Quality", "Spark checks + ops.usp_run_dq_checks", "28 PASS / 2 WARN lake checks + 9/9 PASS warehouse checks"),
            ("Security & Access", "Entra ID RBAC + POSIX ACLs + SQL Roles & DDM", "Entra ID RBAC + POSIX ACLs (sg-retail-engineers & sg-retail-analysts)"),
        ],
        columns=["Capability", "Target Design (synapse/)", "Executed LITE Mode (lite/)"],
    )
    st.dataframe(comp_df, use_container_width=True, hide_index=True)


# Configure sidebar filters and render all dashboard tabs
def main() -> None:
    data = get_all_data()
    summary = data["summary"]
    mr = data["queries"]["monthly_revenue"]
    dim_store = data["star"]["dim_store"]

    render_hero(summary)

    with st.sidebar:
        st.header("Global Filters")
        months = sorted(mr["year_month"].tolist())
        month_range = st.select_slider(
            "Monthly Revenue Window",
            options=months,
            value=(months[0], months[-1]),
        )
        all_regions = sorted(dim_store["region"].unique().tolist())
        selected_regions = st.multiselect(
            "Filter Regions (Geography Tab)",
            options=all_regions,
            default=all_regions,
        )
        st.divider()
        st.markdown("**Project Deliverables**")
        st.markdown(
            "- Interactive Localhost App (`dashboard/app.py`)\n"
            "- English Deck (`presentation/Cloud_Retail_Data_Platform_Presentation.pptx`)\n"
            "- Full Guide (`docs/COMPLETE_PROJECT_GUIDE.md`)\n"
            "- Local Pipeline (`local_validation/run_pipeline.py`)"
        )
        st.divider()
        st.caption("Dataset: UCI Online Retail II | Currency: GBP (£)")

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "📈 Executive Overview",
            "🌍 Geography & Storefronts",
            "📦 Products & Customers",
            "🛡️ Pipeline & Data Quality",
            "🏗️ Architecture & LITE Mode",
        ]
    )

    with tab1:
        render_executive_overview(data, month_range)
    with tab2:
        render_geography_tab(data, selected_regions)
    with tab3:
        render_products_customers_tab(data)
    with tab4:
        render_dq_audit_tab(data)
    with tab5:
        render_architecture_tab(data)


if __name__ == "__main__":
    main()
