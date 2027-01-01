import os
from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

pool = ConnectionPool(
    os.environ["DATABASE_URL"], open=False, max_size=10, kwargs={"row_factory": dict_row}
)


def start():
    pool.open(wait=True)
    with pool.connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(1)")  # several API servers may start at once
        db.execute(Path(__file__).with_name("schema.sql").read_text())
