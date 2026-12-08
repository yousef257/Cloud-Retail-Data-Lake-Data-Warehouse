"""Convert the Online Retail II Excel workbook into one CSV per worksheet."""
import csv, os, sys
import openpyxl

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
wb = openpyxl.load_workbook(src, read_only=True)
for ws in wb.worksheets:
    fn = os.path.join(out, ws.title.replace(" ", "_") + ".csv")
    with open(fn, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for row in ws.iter_rows(values_only=True):
            w.writerow(["" if v is None else (v.isoformat(sep=" ") if hasattr(v, "isoformat") else v) for v in row])
    print("wrote", fn)
