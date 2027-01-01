"""Smart bulb API."""
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db, mqtt
from .routers import account, devices
from .settings import settings

log = logging.getLogger("uvicorn.error")
STATIC = Path(__file__).with_name("static")


@asynccontextmanager
async def lifespan(app):
    db.start()
    mqtt.start()
    yield
    mqtt.stop()
    db.pool.close()


app = FastAPI(title="Smart bulb API", version="1.1.0", lifespan=lifespan)


@app.middleware("http")
async def log_and_protect(request: Request, call_next):
    request_id = uuid.uuid4().hex[:12]
    started = time.monotonic()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("Request %s failed", request_id)
        response = JSONResponse({"detail": f"Something went wrong. Reference: {request_id}"}, 500)
    # No addresses, emails or tokens, so that logs hold no personal data.
    log.info(json.dumps({"id": request_id, "method": request.method, "path": request.url.path,
                         "status": response.status_code, "ms": round((time.monotonic() - started) * 1000)}))
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if settings.public_url.startswith("https://"):
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"
    elif request.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return response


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
app.mount("/", StaticFiles(directory=STATIC, html=True))
