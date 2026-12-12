from sqlalchemy import create_engine, text
from pipeline.config import DB_URL

def get_engine():
    return create_engine(DB_URL, pool_pre_ping=True)

def run_sql_file(engine, path):
    # Split on semicolons so each statement runs separately
    with open(path) as f:
        statements = [s.strip() for s in f.read().split(";") if s.strip()]
    with engine.begin() as conn:
        for stmt in statements:
            conn.execute(text(stmt))