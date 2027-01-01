"""Passwords, hashes and attempt limits."""
import hashlib

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import HTTPException

from . import db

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
