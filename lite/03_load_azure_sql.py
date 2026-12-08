"""Load the curated star schema from local Parquet into Azure SQL Database."""
import os, sys
import pandas as pd
import pymssql

server, database, user, password = sys.argv[1:5]
base = os.path.expanduser("~/lite_data/curated")
con = pymssql.connect(server=server, user=user, password=password, database=database, autocommit=False)
cur = con.cursor()

DDL = {
 "dim_date": "CREATE TABLE dw.dim_date (date_key INT NOT NULL PRIMARY KEY, full_date DATE NOT NULL, [year] INT, [quarter] INT, [month] INT, month_name VARCHAR(12), year_month CHAR(7), week_of_year INT, day_of_month INT, day_of_week INT, day_name VARCHAR(12), is_weekend BIT)",
 "dim_product": "CREATE TABLE dw.dim_product (product_key INT NOT NULL PRIMARY KEY, stock_code VARCHAR(30) NOT NULL UNIQUE, [description] VARCHAR(400), median_unit_price DECIMAL(12,2), product_type VARCHAR(30), is_merchandise BIT)",
 "dim_customer": "CREATE TABLE dw.dim_customer (customer_key INT NOT NULL PRIMARY KEY, customer_id VARCHAR(20) NOT NULL UNIQUE, first_order_date DATE, last_order_date DATE, country VARCHAR(60))",
 "dim_store": "CREATE TABLE dw.dim_store (store_key INT NOT NULL PRIMARY KEY, store_code VARCHAR(10) NOT NULL UNIQUE, store_name VARCHAR(100), country VARCHAR(60), country_code CHAR(2), region VARCHAR(40), sub_region VARCHAR(40), channel VARCHAR(20))",
 "fact_sales": "CREATE TABLE dw.fact_sales (sales_key BIGINT NOT NULL PRIMARY KEY, invoice_no VARCHAR(20) NOT NULL, invoice_line_no INT NOT NULL, date_key INT NOT NULL REFERENCES dw.dim_date(date_key), invoice_ts DATETIME2(0) NOT NULL, product_key INT NOT NULL REFERENCES dw.dim_product(product_key), customer_key INT NOT NULL REFERENCES dw.dim_customer(customer_key), store_key INT NOT NULL REFERENCES dw.dim_store(store_key), quantity INT NOT NULL, unit_price DECIMAL(12,2) NOT NULL, line_amount DECIMAL(14,2) NOT NULL, is_cancellation BIT NOT NULL)",
}
ORDER = ["dim_date", "dim_product", "dim_customer", "dim_store", "fact_sales"]
cur.execute("IF SCHEMA_ID('dw') IS NULL EXEC('CREATE SCHEMA dw')")
for t in reversed(ORDER): cur.execute(f"IF OBJECT_ID('dw.{t}') IS NOT NULL DROP TABLE dw.{t}")
for t in ORDER: cur.execute(DDL[t])
con.commit()

for t in ORDER:
    df = pd.read_parquet(os.path.join(base, t))
    sql = f"INSERT INTO dw.{t} VALUES ({', '.join(['%s'] * len(df.columns))})"
    for i in range(0, len(df), 5000):
        ch = df.iloc[i:i + 5000].astype(object).where(df.iloc[i:i + 5000].notna(), None)
        cur.executemany(sql, [tuple(r) for r in ch.values.tolist()])
        if (i // 5000) % 40 == 0: print(f"  dw.{t}: {min(i + 5000, len(df)):,}/{len(df):,}", flush=True)
    con.commit()
    cur.execute(f"SELECT COUNT_BIG(*) FROM dw.{t}"); print(f"loaded dw.{t}: {cur.fetchone()[0]:,} rows")
print("Azure SQL warehouse loaded.")
