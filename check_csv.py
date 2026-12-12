import pandas as pd

path = "data/raw/online_retail_II.csv"

try:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    enc = "utf-8"
except UnicodeDecodeError:
    df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="latin-1")
    enc = "latin-1"

print("encoding:", enc)
print("columns:", df.columns.tolist())
print(f"rows: {len(df):,}")
print("first date:", df["InvoiceDate"].min())
print("last date:", df["InvoiceDate"].max())