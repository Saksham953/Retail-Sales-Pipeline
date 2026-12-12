from pathlib import Path
import pandas as pd

FILES = ["fx_rates_gbp_usd.csv", "country_region.csv", "non_product_codes.csv"]

for name in FILES:
    path = Path("data/reference") / name
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
        enc = "utf-8"
    except UnicodeDecodeError:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="latin-1")
        enc = "latin-1"
    print(f"\n== {name}: {len(df):,} rows, encoding {enc}")
    print("columns:", list(df.columns))
    print(df.head(5).to_string())