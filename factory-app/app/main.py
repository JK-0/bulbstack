"""Smart bulb factory app: staff register bulbs and release them for sale."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from common import db
from common.web import create_app

from . import ca
from .routers import bulbs, staff


@asynccontextmanager
async def lifespan(app):
    ca.load()  # fail at startup, not halfway through a batch
    db.start()
    yield
    db.pool.close()


app = create_app("Smart bulb factory app", lifespan)


@app.get("/healthz", tags=["Operations"])
def health():
    """For monitoring: checks the database."""
    with db.pool.connection(timeout=3) as c:
        c.execute("SELECT 1")
    return {"ok": True}


app.include_router(staff.router)
app.include_router(bulbs.router)
app.mount("/", StaticFiles(directory=Path(__file__).with_name("static"), html=True))
