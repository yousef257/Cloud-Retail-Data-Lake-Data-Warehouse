# Synapse PySpark notebook: clean, deduplicate, and quarantine raw retail data into Parquet.

# %% [markdown]
# # 01 - Raw -> Processed
# **Input**  `raw/online_retail/ingest_date=*/*.csv`, `raw/reference/country_region.json`
# **Output** `processed/online_retail_clean` (Parquet, partitioned by invoice_year/invoice_month),
# `processed/_rejected`, `processed/reference/country_region`, `processed/_metrics/run_metrics`

# %% [parameters]
storage_account = "stretaildl001"

# %%
from pyspark.sql import functions as F, Window, types as T

spark.conf.set("spark.sql.sources.partitionOverwriteMode", "dynamic")
spark.conf.set("spark.sql.parquet.compression.codec", "snappy")

RAW = f"abfss://raw@{storage_account}.dfs.core.windows.net"
PROCESSED = f"abfss://processed@{storage_account}.dfs.core.windows.net"

# %% [markdown]
# ## 1. Read raw files with an explicit schema
# Everything is read as string first so that malformed values are *quarantined*
# instead of failing the whole job.

# %%
raw_schema = T.StructType([
    T.StructField("Invoice", T.StringType()),
    T.StructField("StockCode", T.StringType()),
    T.StructField("Description", T.StringType()),
    T.StructField("Quantity", T.StringType()),
    T.StructField("InvoiceDate", T.StringType()),
    T.StructField("Price", T.StringType()),
    T.StructField("Customer ID", T.StringType()),
    T.StructField("Country", T.StringType()),
])

raw = (spark.read
       .option("header", True)
       .option("mode", "PERMISSIVE")
       .schema(raw_schema)
       .csv(f"{RAW}/online_retail/ingest_date=*/*.csv")
       .withColumn("source_file", F.input_file_name()))

raw_rows = raw.count()
print("raw rows:", raw_rows)

# %% [markdown]
# ## 2. Standardise and cast

# %%
# Trim whitespace from a Spark column and convert empty strings to NULL
def blank_to_null(c):
    return F.when(F.trim(c) == "", F.lit(None)).otherwise(F.trim(c))

std = (raw
    .select(
        blank_to_null(F.col("Invoice")).alias("invoice_no"),
        F.upper(blank_to_null(F.col("StockCode"))).alias("stock_code"),
        F.upper(F.regexp_replace(blank_to_null(F.col("Description")), r"\s+", " ")).alias("description"),
        F.col("Quantity").cast("int").alias("quantity"),
        F.to_timestamp(F.col("InvoiceDate"), "yyyy-MM-dd HH:mm:ss").alias("invoice_ts"),
        F.round(F.col("Price").cast("double"), 2).alias("unit_price"),
        F.regexp_replace(blank_to_null(F.col("Customer ID")), r"\.0$", "").alias("customer_id"),
        blank_to_null(F.col("Country")).alias("country"),
        F.col("source_file"),
        F.regexp_extract(F.col("source_file"), r"Year_(\d{4})-", 1).cast("int").alias("source_rank"),
    )
    .withColumn("is_cancellation", F.col("invoice_no").startswith("C")))

# %% [markdown]
# ## 3. Remove the overlap between the two yearly extracts
# The 2009-2010 and 2010-2011 sheets both contain 2010-12-01..2010-12-09.
# An invoice is kept only from the **first** file in which it appears.

# %%
w_inv = Window.partitionBy("invoice_no")
dedup = (std
    .withColumn("_first_src", F.min("source_rank").over(w_inv))
    .withColumn("_is_overlap", F.col("source_rank") != F.col("_first_src")))

overlap_rows = dedup.filter("_is_overlap").count()
overlap_invoices = dedup.filter("_is_overlap").select("invoice_no").distinct().count()
dedup = dedup.filter(~F.col("_is_overlap")).drop("_first_src", "_is_overlap")
print("cross-file overlap rows dropped:", overlap_rows, "invoices:", overlap_invoices)

# %% [markdown]
# ## 4. Quarantine rules (first matching rule wins)
# | rule | meaning |
# |---|---|
# | MALFORMED_ROW | a mandatory column is null / not castable |
# | INVOICE_ADJUSTMENT | invoice prefixed `A` (bad-debt adjustments) |
# | NON_POSITIVE_PRICE | price <= 0 (free items, manual stock adjustments) |
# | NON_POSITIVE_QTY_ON_SALE | non-cancellation with quantity <= 0 |
# | CANCEL_WITH_POSITIVE_QTY | cancellation with quantity > 0 (contradiction) |

# %%
reason = (F.when(F.col("invoice_no").isNull() | F.col("stock_code").isNull() | F.col("quantity").isNull()
                 | F.col("invoice_ts").isNull() | F.col("unit_price").isNull() | F.col("country").isNull(),
                 "MALFORMED_ROW")
           .when(F.col("invoice_no").startswith("A"), "INVOICE_ADJUSTMENT")
           .when(F.col("unit_price") <= 0, "NON_POSITIVE_PRICE")
           .when((~F.col("is_cancellation")) & (F.col("quantity") <= 0), "NON_POSITIVE_QTY_ON_SALE")
           .when(F.col("is_cancellation") & (F.col("quantity") > 0), "CANCEL_WITH_POSITIVE_QTY"))

flagged = dedup.withColumn("reject_reason", reason).cache()
rejected = flagged.filter(F.col("reject_reason").isNotNull())
good = flagged.filter(F.col("reject_reason").isNull()).drop("reject_reason")

rejected_rows = rejected.count()
print("rejected rows:", rejected_rows)
rejected.groupBy("reject_reason").count().show()

# %% [markdown]
# ## 5. Line number, partition columns, write Parquet

# %%
w_line = Window.partitionBy("invoice_no").orderBy(
    F.col("invoice_ts").asc(), F.col("stock_code").asc(), F.col("description").asc_nulls_last(),
    F.col("quantity").asc(), F.col("unit_price").asc())

processed = (good
    .withColumn("invoice_line_no", F.row_number().over(w_line))
    .withColumn("invoice_year", F.year("invoice_ts"))
    .withColumn("invoice_month", F.month("invoice_ts")))

(processed.write.mode("overwrite")
    .partitionBy("invoice_year", "invoice_month")
    .parquet(f"{PROCESSED}/online_retail_clean"))

(rejected.write.mode("overwrite").parquet(f"{PROCESSED}/_rejected"))

processed_rows = spark.read.parquet(f"{PROCESSED}/online_retail_clean").count()
print("processed rows:", processed_rows)

# %% [markdown]
# ## 6. Reference JSON -> Parquet

# %%
ref = (spark.read.option("multiLine", True).json(f"{RAW}/reference/country_region.json"))
ref.write.mode("overwrite").parquet(f"{PROCESSED}/reference/country_region")
print("reference rows:", ref.count())

# %% [markdown]
# ## 7. Persist run metrics (consumed by 03_data_quality)

# %%
metrics = spark.createDataFrame([(
    raw_rows, overlap_rows, overlap_invoices, rejected_rows, processed_rows,
)], ["raw_rows", "dropped_cross_file_overlap", "overlap_invoices", "rejected_rows", "processed_rows"]) \
    .withColumn("run_ts", F.current_timestamp())
metrics.coalesce(1).write.mode("overwrite").parquet(f"{PROCESSED}/_metrics/run_metrics")
metrics.show(truncate=False)
