"""ADLS Gen2 helper shared by the lite-mode scripts (container = lake zone)."""
import io


# Thin wrapper over ADLS Gen2 zones
class AdlsStore:
    # Initialize DataLakeServiceClient using DefaultAzureCredential
    def __init__(self, account):
        from azure.identity import DefaultAzureCredential
        from azure.storage.filedatalake import DataLakeServiceClient
        self.svc = DataLakeServiceClient(f"https://{account}.dfs.core.windows.net",
                                         credential=DefaultAzureCredential())
    # List non-directory file paths in a zone under an optional prefix
    def list(self, zone, prefix=""):
        fs = self.svc.get_file_system_client(zone)
        try:
            return [p.name for p in fs.get_paths(path=prefix or None, recursive=True) if not p.is_directory]
        except Exception:
            return []
    # Download and return file bytes from the specified zone and path
    def read(self, zone, path):
        return self.svc.get_file_system_client(zone).get_file_client(path).download_file().readall()
    # Upload data bytes to the specified zone and path
    def write(self, zone, path, data):
        self.svc.get_file_system_client(zone).get_file_client(path).upload_data(data, overwrite=True)
    # Delete a directory in the specified zone if it exists
    def rmdir(self, zone, path):
        try: self.svc.get_file_system_client(zone).get_directory_client(path).delete_directory()
        except Exception: pass


# Serialize a DataFrame to Snappy Parquet and upload it to ADLS Gen2
def put_parquet(store, zone, path, df):
    buf = io.BytesIO(); df.to_parquet(buf, index=False, compression="snappy")
    store.write(zone, path, buf.getvalue())
    print(f"  wrote {zone}/{path}  ({len(df):,} rows)", flush=True)
