import os
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.environ["DB_URL"]
EXCEL_PATH = os.environ.get("EXCEL_PATH", "data/raw/online_retail_II.xlsx")
SHEETS = ["dc33478d-96c0-4dc9-8563-85a4545"]