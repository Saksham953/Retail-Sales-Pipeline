import os
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.environ["DB_URL"]
EXCEL_PATH = os.environ.get("EXCEL_PATH", "data/raw/online_retail_II.xlsx")
SHEETS = ["cbd1e6a4-7ac8-42c8-bdb6-46a1950"]