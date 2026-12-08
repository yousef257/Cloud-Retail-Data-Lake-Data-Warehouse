# Synapse PySpark notebook: build curated Parquet star schema from processed data.

# %% [markdown]
# # 02 - Processed -> Curated (star schema)
# Grain of `fact_sales`: **one invoice line**.
# Dim Store: the source has no physical stores, so one *online storefront per invoice country* is modelled.

# %% [parameters]
storage_account = "stretaildl001"
date_start = "2009-01-01"
date_end = "2011-12-31"

# %%
from pyspark.sql import functions as F, Window

PROCESSED = f"abfss://processed@{storage_account}.dfs.core.windows.net"
CURATED = f"abfss://curated@{storage_account}.dfs.core.windows.net"

p = spark.read.parquet(f"{PROCESSED}/online_retail_clean")
ref = spark.read.parquet(f"{PROCESSED}/reference/country_region")
print("processed rows:", p.count())

# Write a dimension DataFrame as a single Parquet file to the curated zone
def write_dim(df, name):
    df.coalesce(1).write.mode("overwrite").parquet(f"{CURATED}/{name}")
    print(name, df.count())

# %% [markdown]
# ## Dim Product

# %%
NON_PRODUCT_TYPES = {
    "POST": "Shipping", "DOT": "Shipping", "C2": "Shipping", "CARRIAGE": "Shipping",
    "M": "Manual Entry", "BANK CHARGES": "Fee", "AMAZONFEE": "Fee", "CRUK": "Fee",
    "ADJUST": "Adjustment", "ADJUST2": "Adjustment", "B": "Adjustment",
    "D": "Discount", "S": "Samples", "PADS": "Other Non-Product",
}
type_map = F.create_map([F.lit(x) for kv in NON_PRODUCT_TYPES.items() for x in kv])
code = F.col("stock_code")
product_type = (F.when(code.rlike(r"^\d{5}[A-Z]{0,3}$"), "Merchandise")
                 .when(code.startswith("GIFT_"), "Gift Voucher")
                 .when(type_map[code].isNotNull(), type_map[code])
                 .when(code.startswith("TEST"), "Test Record")
                 .otherwise("Other"))

w_desc = Window.partitionBy("stock_code").orderBy(F.col("n").desc(), F.col("description").asc())
best_desc = (p.filter(F.col("description").isNotNull())
             .groupBy("stock_code", "description").agg(F.count("*").alias("n"))
             .withColumn("rn", F.row_number().over(w_desc)).filter("rn = 1")
             .select("stock_code", "description"))

prices = p.groupBy("stock_code").agg(F.round(F.expr("percentile_approx(unit_price, 0.5)"), 2)
                                     .alias("median_unit_price"))

dim_product = (p.select("stock_code").distinct()
    .join(best_desc, "stock_code", "left").join(prices, "stock_code", "left")
    .withColumn("description", F.coalesce("description", F.lit("UNKNOWN")))
    .withColumn("product_type", product_type)
    .withColumn("is_merchandise", F.col("product_type") == "Merchandise")
    .withColumn("product_key", F.row_number().over(Window.orderBy("stock_code")))
    .select("product_key", "stock_code", "description", "median_unit_price",
            "product_type", "is_merchandise"))
write_dim(dim_product, "dim_product")

# %% [markdown]
# ## Dim Customer (SCD type 1) with an *Unknown* member (key -1) for guest checkouts

# %%
w_cc = Window.partitionBy("customer_id").orderBy(F.col("n").desc(), F.col("country").asc())
cust_country = (p.filter("customer_id IS NOT NULL")
    .groupBy("customer_id", "country").agg(F.count("*").alias("n"))
    .withColumn("rn", F.row_number().over(w_cc)).filter("rn = 1")
    .select("customer_id", "country"))

cust_dates = (p.filter("customer_id IS NOT NULL").groupBy("customer_id")
    .agg(F.to_date(F.min("invoice_ts")).alias("first_order_date"),
         F.to_date(F.max("invoice_ts")).alias("last_order_date")))

known = (cust_dates.join(cust_country, "customer_id")
    .withColumn("customer_key", F.row_number().over(Window.orderBy(F.col("customer_id").cast("int")))))

unknown = spark.createDataFrame(
    [(-1, "UNKNOWN", None, None, "Unspecified")],
    "customer_key int, customer_id string, first_order_date date, last_order_date date, country string")

dim_customer = known.select("customer_key", "customer_id", "first_order_date",
                            "last_order_date", "country").unionByName(unknown)
write_dim(dim_customer, "dim_customer")

# %% [markdown]
# ## Dim Store (one online storefront per country, enriched from the JSON reference file)

# %%
dim_store = (p.select("country").distinct()
    .join(ref, "country", "left")
    .withColumn("country_code", F.coalesce("country_code", F.lit("XX")))
    .withColumn("region", F.coalesce("region", F.lit("Unspecified")))
    .withColumn("sub_region", F.coalesce("sub_region", F.lit("Unspecified")))
    .withColumn("store_key", F.row_number().over(Window.orderBy("country")))
    .withColumn("store_code", F.concat(F.lit("WEB-"), "country_code"))
    .withColumn("store_name", F.concat(F.lit("Online Store - "), "country"))
    .withColumn("channel", F.lit("Online"))
    .select("store_key", "store_code", "store_name", "country", "country_code",
            "region", "sub_region", "channel"))
write_dim(dim_store, "dim_store")

# %% [markdown]
# ## Dim Date

# %%
dim_date = (spark.sql(f"SELECT explode(sequence(to_date('{date_start}'), to_date('{date_end}'), interval 1 day)) AS full_date")
    .withColumn("date_key", F.date_format("full_date", "yyyyMMdd").cast("int"))
    .withColumn("year", F.year("full_date"))
    .withColumn("quarter", F.quarter("full_date"))
    .withColumn("month", F.month("full_date"))
    .withColumn("month_name", F.date_format("full_date", "MMMM"))
    .withColumn("year_month", F.date_format("full_date", "yyyy-MM"))
    .withColumn("week_of_year", F.weekofyear("full_date"))
    .withColumn("day_of_month", F.dayofmonth("full_date"))
    .withColumn("day_of_week", F.expr("weekday(full_date) + 1"))
    .withColumn("day_name", F.date_format("full_date", "EEEE"))
    .withColumn("is_weekend", F.col("day_of_week") >= 6)
    .select("date_key", "full_date", "year", "quarter", "month", "month_name", "year_month",
            "week_of_year", "day_of_month", "day_of_week", "day_name", "is_weekend"))
write_dim(dim_date, "dim_date")

# %% [markdown]
# ## Fact Sales
# Written *unpartitioned* on purpose: ~1M rows is ~15 MB of Parquet; partitioning would only create
# tiny files. Processed data is partitioned because it is the large, re-readable layer.

# %%
fact = (p
    .join(F.broadcast(dim_product.select("stock_code", "product_key")), "stock_code", "left")
    .join(F.broadcast(dim_customer.select("customer_id", "customer_key")), "customer_id", "left")
    .withColumn("customer_key", F.coalesce("customer_key", F.lit(-1)))
    .join(F.broadcast(dim_store.select("country", "store_key")), "country", "left")
    .withColumn("date_key", F.date_format("invoice_ts", "yyyyMMdd").cast("int"))
    .withColumn("line_amount", F.round(F.col("quantity") * F.col("unit_price"), 2))
    .withColumn("sales_key", F.row_number().over(
        Window.orderBy("invoice_ts", "invoice_no", "invoice_line_no")))
    .select("sales_key", "invoice_no", "invoice_line_no", "date_key", "invoice_ts",
            "product_key", "customer_key", "store_key", "quantity", "unit_price",
            "line_amount", "is_cancellation"))

fact.coalesce(2).write.mode("overwrite").parquet(f"{CURATED}/fact_sales")
print("fact_sales rows:", spark.read.parquet(f"{CURATED}/fact_sales").count())
