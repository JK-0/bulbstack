from pathlib import Path

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .settings import settings

MIGRATIONS = Path(__file__).with_name("migrations")
pool = ConnectionPool(settings.database_url, open=False, max_size=10, kwargs={"row_factory": dict_row})


def start():
    pool.open(wait=True)
    migrate()


def migrate():
    """Runs new files from migrations/ in order. Never edit a file that has been released."""
    with pool.connection() as c:
        c.execute("SELECT pg_advisory_xact_lock(1)")  # several API servers may start at once
        c.execute("CREATE TABLE IF NOT EXISTS migrations (name text PRIMARY KEY, at timestamptz DEFAULT now())")
        done = {r["name"] for r in c.execute("SELECT name FROM migrations")}
        for file in sorted(MIGRATIONS.glob("*.sql")):
            if file.name not in done:
                c.execute(file.read_text())
                c.execute("INSERT INTO migrations (name) VALUES (%s)", (file.name,))
