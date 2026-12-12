import os
from dotenv import load_dotenv

load_dotenv()

DB_URL = os.environ["DB_URL"]
EXCEL_PATH = os.environ.get("EXCEL_PATH", "data/raw/online_retail_II.xlsx")
SHEETS = ["Year 2009-2010", "Year 2010-2011"]