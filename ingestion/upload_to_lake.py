"""Upload source CSVs and reference JSON to the ADLS Gen2 raw zone."""
import datetime as dt, os, sys
from azure.identity import DefaultAzureCredential
from azure.storage.filedatalake import DataLakeServiceClient

account, csv_dir, ref_json = sys.argv[1:4]
svc = DataLakeServiceClient(f"https://{account}.dfs.core.windows.net", credential=DefaultAzureCredential())
raw = svc.get_file_system_client("raw")
ingest = dt.date.today().isoformat()

# Upload a local file to the raw ADLS Gen2 container
def upload(local, remote):
    with open(local, "rb") as f:
        raw.get_file_client(remote).upload_data(f, overwrite=True)
    print(f"uploaded {local} -> raw/{remote} ({os.path.getsize(local):,} bytes)")

for fn in sorted(os.listdir(csv_dir)):
    if fn.endswith(".csv"):
        upload(os.path.join(csv_dir, fn), f"online_retail/ingest_date={ingest}/{fn}")
upload(ref_json, "reference/country_region.json")
