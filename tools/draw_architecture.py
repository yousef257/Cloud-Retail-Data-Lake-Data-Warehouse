"""Generate the Azure retail data platform architecture diagram (docs/architecture.png)."""
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch
fig, ax = plt.subplots(figsize=(16, 8.5)); ax.set_xlim(0, 160); ax.set_ylim(0, 85); ax.axis("off")
# Draw a rounded labeled box on the architecture diagram
def box(x, y, w, h, title, lines=(), fc="#EAF1FB", ec="#2F5FA8", tc="#12315E", step=3.3):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.5", fc=fc, ec=ec, lw=1.6))
    ax.text(x + w/2, y + h - 2.5, title, ha="center", va="top", fontsize=10.5, fontweight="bold", color=tc)
    for i, l in enumerate(lines):
        ax.text(x + w/2, y + h - 7.5 - i*step, l, ha="center", va="top", fontsize=8.3, color="#222")
# Draw a directional connector arrow with an optional label
def arrow(x1, y1, x2, y2, label=""):
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=16, lw=1.8, color="#444"))
    if label: ax.text((x1+x2)/2, (y1+y2)/2 + 1.8, label, ha="center", fontsize=7.8, color="#444")
ax.text(80, 82, "Cloud Retail Data Lake & Data Warehouse (Azure)", ha="center", fontsize=15, fontweight="bold")
box(2, 38, 22, 26, "Sources", ["Online Retail II", "(xlsx -> CSV)", "Reference JSON", "country_region", "", "az CLI / Python SDK"], "#F4F4F4", "#777", "#333")
ax.add_patch(FancyBboxPatch((30, 18), 70, 56, boxstyle="round,pad=0.4,rounding_size=2", fc="#F9FCF7", ec="#4C8C3A", lw=1.8, ls="--"))
ax.text(65, 72.5, "Azure Data Lake Storage Gen2  (hierarchical namespace)", ha="center", fontsize=10.5, fontweight="bold", color="#2E5E22")
box(33, 36, 19, 32, "RAW", ["CSV / JSON as-is", "online_retail/", "ingest_date=YYYY-MM-DD/", "reference/", "", "Immutable", "Engineers only"], "#FFF3E0", "#D98200", "#8A4F00")
box(56, 36, 19, 32, "PROCESSED", ["Parquet (snappy)", "typed, cleaned, deduped", "partition: year/month", "_rejected (quarantine)", "_metrics", "", "Engineers only"], "#FFF9D6", "#B59B00", "#6F5F00")
box(79, 36, 19, 32, "CURATED", ["Parquet star schema", "fact_sales", "dim_product/customer/", "store/date", "_dq results", "", "Analysts: read-only"], "#E5F5E4", "#3E8E41", "#1F5A22")
box(33, 21, 65, 10, "Synapse Spark pool (PySpark notebooks 01 / 02 / 03)", ["raw->processed  |  processed->curated (dimensional model)  |  data quality"], "#E8E3F7", "#6A4FB3", "#35246E")
box(108, 52, 24, 20, "Synapse serverless SQL", ["OPENROWSET ad-hoc queries", "External tables (lake.*)", "Semantic views"], "#E0F2F7", "#0E7C96", "#07495A")
box(108, 24, 24, 24, "Synapse dedicated pool", ["COPY INTO stg -> dw", "dim_* (replicated)", "fact_sales", "ops.dq_results"], "#E0F2F7", "#0E7C96", "#07495A")
box(138, 36, 20, 26, "Consumers", ["Power BI / BI tools", "SQL analysts", "Data scientists"], "#F4F4F4", "#777", "#333")
arrow(24, 51, 33, 51, "upload"); arrow(52, 52, 56, 52); arrow(75, 52, 79, 52)
arrow(98, 58, 108, 62, "query files"); arrow(98, 46, 108, 40, "COPY INTO")
arrow(132, 62, 138, 54); arrow(132, 36, 138, 44)
box(2, 3, 156, 11, "Cross-cutting", ["Orchestration: Synapse pipeline pl_retail_lake_to_dw (notebooks -> load -> DQ)   |   Security: Entra ID groups, RBAC + POSIX ACLs per zone, managed identity, network deny-by-default, TLS 1.2, soft delete, column masking"], "#FFFFFF", "#999", "#333")
plt.savefig("docs/architecture.png", dpi=130, bbox_inches="tight")
