from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from common import db
from common.security import hasher, limit, password_matches

from .. import mail, schemas, security
from ..security import Session, User

router = APIRouter(prefix="/v1", tags=["Account"])
CHECK_EMAIL = {"message": "Check your email for a link."}


@router.post("/signup", status_code=202, response_model=schemas.Message)
def signup(body: schemas.Credentials, request: Request, tasks: BackgroundTasks):
    """Always gives the same answer, so it does not reveal who has an account."""
    limit("signup:" + request.client.host)
    limit("mail:" + body.email, 5)
    password_hash = hasher.hash(body.password)
    with db.pool.connection() as c:
        c.execute("DELETE FROM users WHERE verified_at IS NULL AND created_at < now() - interval '7 days'")
        # Until the email is confirmed, the latest signup wins. Otherwise someone could
        # register another person's email and wait for them to confirm it.
        row = c.execute("INSERT INTO users (email, password_hash) VALUES (%s, %s) ON CONFLICT (email) "
                        "DO UPDATE SET password_hash = excluded.password_hash WHERE users.verified_at IS NULL "
                        "RETURNING id", (body.email, password_hash)).fetchone()
        token = security.new_email_token(c, row["id"], "verify") if row else None
    if token:
        tasks.add_task(mail.send_verify, body.email, token)
    else:
        tasks.add_task(mail.send_exists, body.email)
    return CHECK_EMAIL


@router.post("/email/verify", status_code=204)
def verify_email(body: schemas.EmailToken):
    with db.pool.connection() as c:
        user = security.use_email_token(c, body.token, "verify")
        c.execute("UPDATE users SET verified_at = now() WHERE id = %s", (user,))


@router.post("/login", response_model=schemas.SessionOut)
def login(body: schemas.Credentials, request: Request, tasks: BackgroundTasks):
    limit("login-ip:" + request.client.host, 50)
    limit(f"login:{request.client.host}:{body.email}")
    with db.pool.connection() as c:
        row = c.execute("SELECT id, password_hash, verified_at FROM users WHERE email = %s",
                        (body.email,)).fetchone()
    if not password_matches(row and row["password_hash"], body.password):
        raise HTTPException(401, "Wrong email or password.")
    if not row["verified_at"]:
        limit("mail:" + body.email, 5)
        with db.pool.connection() as c:
            token = security.new_email_token(c, row["id"], "verify")
        # An error response would drop a background task, so send it now.
        mail.send_verify(body.email, token)
        raise HTTPException(403, "Confirm your email first. We sent you a new link.")
    with db.pool.connection() as c:
        return {"token": security.new_session(c, row["id"])}


@router.post("/logout", status_code=204)
def logout(session: Session):
    with db.pool.connection() as c:
        c.execute("DELETE FROM sessions WHERE token_hash = %s", (session["token_hash"],))


@router.post("/password/forgot", status_code=202, response_model=schemas.Message)
def forgot_password(body: schemas.EmailOnly, request: Request, tasks: BackgroundTasks):
    limit("forgot:" + request.client.host)
    limit("mail:" + body.email, 5)
    with db.pool.connection() as c:
        row = c.execute("SELECT id FROM users WHERE email = %s", (body.email,)).fetchone()
        token = security.new_email_token(c, row["id"], "reset") if row else None
    if token:
        tasks.add_task(mail.send_reset, body.email, token)
    return CHECK_EMAIL


@router.post("/password/reset", status_code=204)
def reset_password(body: schemas.NewPassword):
    """Signs out every device. Opening the link also proves the email is theirs."""
    password_hash = hasher.hash(body.password)
    with db.pool.connection() as c:
        user = security.use_email_token(c, body.token, "reset")
        c.execute("UPDATE users SET password_hash = %s, verified_at = coalesce(verified_at, now()) WHERE id = %s",
                  (password_hash, user))
        c.execute("DELETE FROM sessions WHERE user_id = %s", (user,))
        c.execute("DELETE FROM email_tokens WHERE user_id = %s", (user,))


@router.post("/password/change", status_code=204)
def change_password(body: schemas.ChangePassword, session: Session):
    """Signs out every other device."""
    user = session["user_id"]
    limit(f"change:{user}")
    with db.pool.connection() as c:
        row = c.execute("SELECT password_hash FROM users WHERE id = %s", (user,)).fetchone()
    if not password_matches(row and row["password_hash"], body.current):
        raise HTTPException(403, "The current password is wrong.")
    password_hash = hasher.hash(body.password)
    with db.pool.connection() as c:
        c.execute("UPDATE users SET password_hash = %s WHERE id = %s", (password_hash, user))
        c.execute("DELETE FROM sessions WHERE user_id = %s AND token_hash <> %s", (user, session["token_hash"]))
        c.execute("DELETE FROM email_tokens WHERE user_id = %s", (user,))


@router.get("/account", response_model=schemas.AccountOut)
def account(user: User):
    with db.pool.connection() as c:
        return c.execute("SELECT email, created_at FROM users WHERE id = %s", (user,)).fetchone()


@router.get("/account/export", response_model=schemas.Export)
def export(user: User):
    """Everything stored about the signed-in person, apart from secrets."""
    with db.pool.connection() as c:
        row = c.execute("SELECT email, created_at FROM users WHERE id = %s", (user,)).fetchone()
        sessions = c.execute("SELECT expires_at FROM sessions WHERE user_id = %s", (user,)).fetchall()
        bulbs = c.execute("SELECT id, name, online, state FROM devices WHERE owner = %s", (user,)).fetchall()
    return {**row, "sessions_expire": [s["expires_at"] for s in sessions], "bulbs": bulbs}


@router.delete("/account", status_code=204)
def delete_account(user: User):
    with db.pool.connection() as c:
        c.execute("UPDATE devices SET owner = NULL, name = DEFAULT WHERE owner = %s", (user,))
        c.execute("DELETE FROM users WHERE id = %s", (user,))
