"""Customer sessions and email links."""
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from common import db
from common.security import sha256

SESSION_DAYS = 30
TOKEN_HOURS = {"verify": 24, "reset": 1}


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
