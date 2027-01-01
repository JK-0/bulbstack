"""Sign-in for factory staff: invitation, password and a code from an authenticator app."""
import base64
import hashlib
import hmac
import secrets
import struct
import time
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from common import db
from common.security import sha256

from .settings import settings

SESSION_HOURS = 12
INVITE_HOURS = 48


def totp(secret, step):
    """The 6-digit code for a 30-second step (RFC 6238)."""
    digest = hmac.new(base64.b32decode(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return "%06d" % ((int.from_bytes(digest[offset:offset + 4]) & 0x7FFFFFFF) % 1_000_000)


def check_totp(secret, code, last_step=0):
    """Returns the matching step, or None. Each code works once; clocks may be 30 seconds off."""
    now = int(time.time()) // 30
    for step in (now - 1, now, now + 1):
        if step > last_step and hmac.compare_digest(totp(secret, step), code):
            return step
    return None


def totp_link(email, secret):
    return f"otpauth://totp/Bulb%20factory:{quote(email)}?secret={secret}&issuer=Bulb%20factory"


def invite(c, email):
    """Creates or resets a staff account. Returns the link to send."""
    staff = c.execute("INSERT INTO staff (email) VALUES (%s) ON CONFLICT (email) DO UPDATE SET email = excluded.email "
                      "RETURNING id", (email,)).fetchone()["id"]
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM staff_invites WHERE staff_id = %s OR expires_at < now()", (staff,))
    c.execute("INSERT INTO staff_invites VALUES (%s, %s, %s, now() + make_interval(hours => %s))",
              (sha256(token), staff, base64.b32encode(secrets.token_bytes(20)).decode(), INVITE_HOURS))
    return f"{settings.public_url}/#invite={token}"


def new_session(c, staff):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM staff_sessions WHERE expires_at < now()")
    c.execute("INSERT INTO staff_sessions VALUES (%s, %s, now() + make_interval(hours => %s))",
              (sha256(token), staff, SESSION_HOURS))
    return token


def audit(c, who, action, detail):
    c.execute("INSERT INTO audit (who, action, detail) VALUES (%s, %s, %s)", (who, action, detail))


def admin(auth: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]):
    with db.pool.connection() as c:
        row = c.execute("SELECT s.id, s.email, t.token_hash FROM staff_sessions t JOIN staff s ON s.id = t.staff_id "
                        "WHERE t.token_hash = %s AND t.expires_at > now()", (sha256(auth.credentials),)).fetchone()
    if not row:
        raise HTTPException(401, "Sign in again.")
    return row


Admin = Annotated[dict, Depends(admin)]
