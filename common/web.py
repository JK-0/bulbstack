"""What both web apps have in common: request log, security headers, error replies."""
import json
import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .config import settings

log = logging.getLogger("uvicorn.error")


def create_app(title, lifespan):
    app = FastAPI(title=title, version="2.0.0", lifespan=lifespan)
    app.middleware("http")(log_and_protect)
    return app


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
