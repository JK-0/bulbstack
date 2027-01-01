"""Passwords, tokens, sessions and attempt limits."""
import hashlib
import secrets
from typing import Annotated

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import db

SESSION_DAYS = 30
TOKEN_HOURS = {"verify": 24, "reset": 1}
hasher = PasswordHasher()
DUMMY_HASH = hasher.hash("unused")


def sha256(text):
    return hashlib.sha256(text.encode()).digest()


def password_matches(password_hash, password):
    """Always checks a hash, so timing does not reveal which accounts exist."""
    try:
        hasher.verify(password_hash or DUMMY_HASH, password)
    except VerifyMismatchError:
        return False
    return password_hash is not None


def limit(key, most=10):
    """Allows `most` attempts for a key every 15 minutes."""
    with db.pool.connection() as c:
        c.execute("DELETE FROM attempts WHERE at < now() - interval '15 minutes'")
        c.execute("INSERT INTO attempts (key) VALUES (%s)", (key,))
        count = c.execute("SELECT count(*) AS n FROM attempts WHERE key = %s", (key,)).fetchone()["n"]
    if count > most:
        raise HTTPException(429, "Too many attempts. Try again in 15 minutes.", {"Retry-After": "900"})


def new_session(c, user_id):
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM sessions WHERE expires_at < now()")
    c.execute("INSERT INTO sessions VALUES (%s, %s, now() + make_interval(days => %s))",
              (sha256(token), user_id, SESSION_DAYS))
    return token


def new_email_token(c, user_id, purpose):
    """Replaces any earlier link of the same kind."""
    token = secrets.token_urlsafe(32)
    c.execute("DELETE FROM email_tokens WHERE (user_id = %s AND purpose = %s) OR expires_at < now()",
              (user_id, purpose))
    c.execute("INSERT INTO email_tokens VALUES (%s, %s, %s, now() + make_interval(hours => %s))",
              (sha256(token), user_id, purpose, TOKEN_HOURS[purpose]))
    return token


def use_email_token(c, token, purpose):
    """Returns the user ID. Each token works once."""
    row = c.execute("DELETE FROM email_tokens WHERE token_hash = %s AND purpose = %s AND expires_at > now() "
                    "RETURNING user_id", (sha256(token), purpose)).fetchone()
    if not row:
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    return row["user_id"]


def session(auth: Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]):
    with db.pool.connection() as c:
        row = c.execute("SELECT user_id, token_hash FROM sessions WHERE token_hash = %s AND expires_at > now()",
                        (sha256(auth.credentials),)).fetchone()
    if not row:
        raise HTTPException(401, "Sign in again.")
    return row


Session = Annotated[dict, Depends(session)]


def current_user(row: Session):
    return row["user_id"]


User = Annotated[object, Depends(current_user)]
