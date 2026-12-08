# Synapse PySpark notebook: run lake-side data-quality checks and persist results to curated/_dq.

# %% [markdown]
# # 03 - Data quality checks (lake)

# %% [parameters]
storage_account = "stretaildl001"

# %%
from pyspark.sql import functions as F

PROCESSED = f"abfss://processed@{storage_account}.dfs.core.windows.net"
CURATED = f"abfss://curated@{storage_account}.dfs.core.windows.net"

p = spark.read.parquet(f"{PROCESSED}/online_retail_clean")
m = spark.read.parquet(f"{PROCESSED}/_metrics/run_metrics").first()
fact = spark.read.parquet(f"{CURATED}/fact_sales")
dims = {k: spark.read.parquet(f"{CURATED}/{k}") for k in
        ["dim_product", "dim_customer", "dim_store", "dim_date"]}

results = []
# Record and print a single lake data-quality check result
def check(name, layer, passed, detail, severity="ERROR"):
    status = "PASS" if passed else ("FAIL" if severity == "ERROR" else "WARN")
    results.append((name, layer, severity, status, detail))
    print(f"{status:5} {name:55} {detail}")

# %% [markdown]
# ## Completeness / reconciliation

# %%
n_p, n_f = p.count(), fact.count()
expected = m.raw_rows - m.dropped_cross_file_overlap - m.rejected_rows
check("row_count_reconciliation raw->processed", "processed", expected == n_p,
      f"raw {m.raw_rows} - overlap {m.dropped_cross_file_overlap} - rejected {m.rejected_rows} = {expected}; processed {n_p}")
check("row_count_reconciliation processed->fact", "curated", n_p == n_f, f"{n_p} vs {n_f}")

for c in ["invoice_no", "stock_code", "quantity", "invoice_ts", "unit_price", "country"]:
    n = p.filter(F.col(c).isNull()).count()
    check(f"not_null processed.{c}", "processed", n == 0, f"{n} null values")

# %% [markdown]
# ## Validity

# %%
n = p.filter(F.col("unit_price") <= 0).count()
check("processed.unit_price > 0", "processed", n == 0, f"{n} violations")

n = p.filter(((~F.col("is_cancellation")) & (F.col("quantity") <= 0)) |
             (F.col("is_cancellation") & (F.col("quantity") >= 0))).count()
check("sales qty > 0, cancellations qty < 0", "processed", n == 0, f"{n} violations")

n = p.filter(~F.col("invoice_no").rlike(r"^C?\d{6}$")).count()
check("invoice_no format", "processed", n == 0, f"{n} violations")

rng = p.agg(F.min("invoice_ts").alias("mn"), F.max("invoice_ts").alias("mx")).first()
check("invoice_ts within expected range", "processed",
      str(rng.mn) >= "2009-12-01" and str(rng.mx) < "2011-12-10", f"{rng.mn} .. {rng.mx}")

n = fact.filter(F.abs(F.col("line_amount") - F.round(F.col("quantity") * F.col("unit_price"), 2)) > 0.005).count()
check("line_amount = quantity * unit_price", "curated", n == 0, f"{n} violations")

# %% [markdown]
# ## Uniqueness

# %%
d = p.groupBy("invoice_no", "invoice_line_no").count().filter("count > 1").count()
check("unique processed grain (invoice_no, invoice_line_no)", "processed", d == 0, f"{d} duplicate keys")
d = fact.groupBy("sales_key").count().filter("count > 1").count()
check("unique fact_sales.sales_key", "curated", d == 0, f"{d} duplicate keys")
for t, k in [("dim_product", "product_key"), ("dim_customer", "customer_key"),
             ("dim_store", "store_key"), ("dim_date", "date_key")]:
    d = dims[t].groupBy(k).count().filter("count > 1").count()
    check(f"unique {t}.{k}", "curated", d == 0, f"{d} duplicate keys")

# %% [markdown]
# ## Referential integrity

# %%
for t, k in [("dim_product", "product_key"), ("dim_customer", "customer_key"),
             ("dim_store", "store_key"), ("dim_date", "date_key")]:
    orphans = fact.join(dims[t].select(k), k, "left_anti").count()
    check(f"referential integrity fact_sales.{k}", "curated", orphans == 0, f"{orphans} orphan rows")

# %% [markdown]
# ## Financial reconciliation + warnings

# %%
p_amt = p.agg(F.round(F.sum(F.col("quantity") * F.col("unit_price")), 2)).first()[0]
f_amt = fact.agg(F.round(F.sum("line_amount"), 2)).first()[0]
check("revenue reconciliation processed->fact", "curated", abs(p_amt - f_amt) < 1.0,
      f"processed {p_amt:,.2f} vs fact {f_amt:,.2f}")

guest = fact.filter("customer_key = -1").count()
check("share of rows without customer id < 30%", "curated", guest / n_f < 0.30,
      f"{guest} rows ({guest / n_f:.1%}) -> customer_key -1", severity="WARN")

multi = (p.filter("customer_id IS NOT NULL").groupBy("customer_id")
         .agg(F.countDistinct("country").alias("c")).filter("c > 1").count())
check("customers in more than one country", "processed", multi == 0,
      f"{multi} customers (dim uses most frequent country)", severity="WARN")

# %% [markdown]
# ## Persist results and fail the run on ERROR

# %%
res = (spark.createDataFrame(results, "check string, layer string, severity string, status string, detail string")
       .withColumn("run_ts", F.current_timestamp()))
res.coalesce(1).write.mode("append").parquet(f"{CURATED}/_dq/dq_results")

failed = [r for r in results if r[3] == "FAIL"]
if failed:
    raise Exception(f"{len(failed)} data-quality ERROR check(s) failed: " + "; ".join(r[0] for r in failed))
print("All ERROR-level checks passed.")
