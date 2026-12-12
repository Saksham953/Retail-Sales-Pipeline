import sys
from pipeline.db import get_engine, run_sql_file

run_sql_file(get_engine(), sys.argv[1])
print(f"Ran {sys.argv[1]}")