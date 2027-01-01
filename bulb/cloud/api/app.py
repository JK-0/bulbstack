"""Smart bulb cloud API: accounts, claiming bulbs and controlling them."""
import hashlib
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

import db
import mqtt

STATIC = Path(__file__).with_name("static")
SESSION_DAYS = 30
MAX_ATTEMPTS = 10  # per key, every 15 minutes
hasher = PasswordHasher()
DUMMY_HASH = hasher.hash("unused")


@asynccontextmanager
async def lifespan(app):
    db.start()
    mqtt.start()
    yield
    mqtt.stop()
    db.pool.close()


app = FastAPI(title="Smart bulb API", lifespan=lifespan)


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Channel = Annotated[int, Field(ge=0, le=255)]


class Credentials(Body):
    email: Email
    password: str = Field(min_length=10, max_length=200)


class Claim(Body):
    id: str = Field(max_length=40)
    code: str = Field(max_length=64)


class Changes(Body):
    on: bool = None
    brightness: int = Field(None, ge=1, le=100)
    mode: Literal["white", "color"] = None
    kelvin: int = Field(None, ge=2700, le=6500)
    color: list[Channel] = Field(None, min_length=3, max_length=3)


class Rename(Body):
    name: str = Field(min_length=1, max_length=40)


def sha256(text):
    return hashlib.sha256(text.encode()).digest()


def limit_attempts(key):
    with db.pool.connection() as c:
        c.execute("DELETE FROM attempts WHERE at < now() - interval '15 minutes'")
        c.execute("INSERT INTO attempts (key) VALUES (%s)", (key,))
        count = c.execute("SELECT count(*) AS n FROM attempts WHERE key = %s", (key,)).fetchone()["n"]
    if count > MAX_ATTEMPTS:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.")


def new_session(c, user_id):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE expires_at < now()")
    c.execute("INSERT INTO sessions VALUES (%s, %s, now() + make_interval(days => %s))",
              (sha256(token), user_id, SESSION_DAYS))
    return {"token": token}


def session(auth: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]):
    with db.pool.connection() as c:
        row = c.execute("SELECT user_id, token_hash FROM sessions WHERE token_hash = %s AND expires_at > now()",
                        (sha256(auth.credentials),)).fetchone()
    if not row:
        raise HTTPException(401, "Sign in again.")
    return row


def current_user(row: Annotated[dict, Depends(session)]):
    return row["user_id"]


User = Annotated[object, Depends(current_user)]


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path == "/":
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return response


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(STATIC / "index.html")


@app.get("/{name}.{ext}", include_in_schema=False)
def asset(name: Literal["app"], ext: Literal["js", "css"]):
    return FileResponse(STATIC / f"{name}.{ext}")


@app.get("/healthz")
def health():
    with db.pool.connection(timeout=3) as c:
        c.execute("SELECT 1")
    if not mqtt.client.is_connected():
        raise HTTPException(503, "Broker not connected")
    return {"ok": True}


@app.post("/v1/signup", status_code=201)
def signup(body: Credentials, request: Request):
    limit_attempts("signup:" + request.client.host)
    password_hash = hasher.hash(body.password)
    with db.pool.connection() as c:
        row = c.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s) "
                        "ON CONFLICT DO NOTHING RETURNING id", (body.email, password_hash)).fetchone()
        if not row:
            raise HTTPException(409, "That email already has an account.")
        return new_session(c, row["id"])


@app.post("/v1/login")
def login(body: Credentials, request: Request):
    limit_attempts(f"login:{request.client.host}:{body.email}")
    with db.pool.connection() as c:
        row = c.execute("SELECT id, password_hash FROM users WHERE email = %s", (body.email,)).fetchone()
    try:  # always check a hash, so timing does not reveal which emails exist
        hasher.verify(row["password_hash"] if row else DUMMY_HASH, body.password)
    except VerifyMismatchError:
        row = None
    if not row:
        raise HTTPException(401, "Wrong email or password.")
    with db.pool.connection() as c:
        return new_session(c, row["id"])


@app.post("/v1/logout", status_code=204)
def logout(row: Annotated[dict, Depends(session)]):
    with db.pool.connection() as c:
        c.execute("DELETE FROM sessions WHERE token_hash = %s", (row["token_hash"],))


@app.delete("/v1/account", status_code=204)
def delete_account(user: User):
    with db.pool.connection() as c:
        c.execute("UPDATE devices SET owner = NULL, name = DEFAULT WHERE owner = %s", (user,))
        c.execute("DELETE FROM users WHERE id = %s", (user,))


@app.get("/v1/devices")
def devices(user: User):
    with db.pool.connection() as c:
        return c.execute("SELECT id, name, online, state FROM devices WHERE owner = %s ORDER BY name, id",
                         (user,)).fetchall()


@app.post("/v1/devices", status_code=201)
def claim(body: Claim, user: User):
    limit_attempts(f"claim:{user}")
    with db.pool.connection() as c:
        row = c.execute("UPDATE devices SET owner = %s WHERE id = %s AND claim_hash = %s AND owner IS NULL "
                        "RETURNING id, name, online, state",
                        (user, body.id.strip().lower(), sha256(body.code.strip().upper()))).fetchone()
    if not row:
        raise HTTPException(404, "Wrong ID or code, or the bulb belongs to another account.")
    return row


@app.patch("/v1/devices/{device}", status_code=204)
def rename(device: str, body: Rename, user: User):
    with db.pool.connection() as c:
        if not c.execute("UPDATE devices SET name = %s WHERE id = %s AND owner = %s",
                         (body.name, device, user)).rowcount:
            raise HTTPException(404, "No such bulb.")


@app.delete("/v1/devices/{device}", status_code=204)
def release(device: str, user: User):
    with db.pool.connection() as c:
        if not c.execute("UPDATE devices SET owner = NULL, name = DEFAULT WHERE id = %s AND owner = %s",
                         (device, user)).rowcount:
            raise HTTPException(404, "No such bulb.")


@app.post("/v1/devices/{device}/state", status_code=202)
def control(device: str, body: Changes, user: User):
    """Sends the change. The bulb then reports its new state."""
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Nothing to change.")
    with db.pool.connection() as c:
        row = c.execute("SELECT online FROM devices WHERE id = %s AND owner = %s", (device, user)).fetchone()
    if not row:
        raise HTTPException(404, "No such bulb.")
    if not row["online"]:
        raise HTTPException(409, "The bulb is offline.")
    if not mqtt.send_command(device, changes):
        raise HTTPException(503, "Could not reach the bulb. Try again.")
    return {"sent": changes}
