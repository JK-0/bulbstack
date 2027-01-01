"""Smart bulb customer app: accounts, and control of your own bulbs."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles

from common import db
from common.web import create_app

from . import mqtt
from .routers import account, devices


@asynccontextmanager
async def lifespan(app):
    db.start()
    mqtt.start()
    yield
    mqtt.stop()
    db.pool.close()


app = create_app("Smart bulb customer app", lifespan)


@app.get("/healthz", tags=["Operations"])
def health():
    """For monitoring: checks the database and the broker."""
    with db.pool.connection(timeout=3) as c:
        c.execute("SELECT 1")
    if not mqtt.client.is_connected():
        raise HTTPException(503, "Broker not connected")
    return {"ok": True}


app.include_router(account.router)
app.include_router(devices.router)
app.mount("/", StaticFiles(directory=Path(__file__).with_name("static"), html=True))
