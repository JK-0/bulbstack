from uuid import UUID

import segno
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request

from common import db, mail
from common.security import hasher, limit, password_matches, sha256

from .. import auth, schemas
from ..auth import Admin, audit

router = APIRouter(prefix="/v1", tags=["Staff"])


def find_invite(c, token):
    row = c.execute("SELECT i.staff_id, i.totp_secret, s.email FROM staff_invites i JOIN staff s ON s.id = i.staff_id "
                    "WHERE i.token_hash = %s AND i.expires_at > now()", (sha256(token),)).fetchone()
    if not row:
        raise HTTPException(400, "This invitation has expired or was already used. Ask for a new one.")
    return row


@router.post("/invite/open", response_model=schemas.InviteOut)
def open_invite(body: schemas.InviteToken, request: Request):
    """Shows what to add to an authenticator app."""
    limit("invite:" + request.client.host, 20)
    with db.pool.connection() as c:
        row = find_invite(c, body.token)
    qr = segno.make(auth.totp_link(row["email"], row["totp_secret"])).svg_inline(scale=4)
    return {"email": row["email"], "secret": row["totp_secret"], "qr_svg": qr}


@router.post("/invite/accept", response_model=schemas.SessionOut)
def accept_invite(body: schemas.Accept, request: Request):
    limit("invite:" + request.client.host, 20)
    password_hash = hasher.hash(body.password)
    with db.pool.connection() as c:
        row = find_invite(c, body.token)
        step = auth.check_totp(row["totp_secret"], body.code)
        if step is None:
            raise HTTPException(400, "Wrong code. Check the clock on your phone, then try the next code.")
        c.execute("DELETE FROM staff_invites WHERE staff_id = %s", (row["staff_id"],))
        c.execute("DELETE FROM staff_sessions WHERE staff_id = %s", (row["staff_id"],))
        c.execute("UPDATE staff SET password_hash = %s, totp_secret = %s, totp_step = %s WHERE id = %s",
                  (password_hash, row["totp_secret"], step, row["staff_id"]))
        audit(c, row["email"], "joined", "Set a password and authenticator")
        return {"token": auth.new_session(c, row["staff_id"])}


@router.post("/login", response_model=schemas.SessionOut)
def login(body: schemas.Login, request: Request):
    limit(f"staff:{request.client.host}:{body.email}")
    limit("staff-all:" + body.email, 50)
    with db.pool.connection() as c:
        row = c.execute("SELECT id, email, password_hash, totp_secret, totp_step FROM staff WHERE email = %s FOR UPDATE",
                        (body.email,)).fetchone()
        good = password_matches(row and row["password_hash"], body.password)
        step = auth.check_totp(row["totp_secret"], body.code, row["totp_step"]) if good else None
        if step is None:
            raise HTTPException(401, "Wrong email, password or code. Each code works once.")
        c.execute("UPDATE staff SET totp_step = %s WHERE id = %s", (step, row["id"]))
        audit(c, row["email"], "signed in", "")
        return {"token": auth.new_session(c, row["id"])}


@router.post("/logout", status_code=204)
def logout(me: Admin):
    with db.pool.connection() as c:
        c.execute("DELETE FROM staff_sessions WHERE token_hash = %s", (me["token_hash"],))


@router.get("/staff", response_model=list[schemas.StaffOut])
def list_staff(me: Admin):
    with db.pool.connection() as c:
        return c.execute("SELECT id, email, password_hash IS NOT NULL AS active FROM staff ORDER BY email").fetchall()


@router.post("/staff", status_code=202)
def invite_staff(body: schemas.NewStaff, me: Admin, tasks: BackgroundTasks):
    """Emails an invitation. For an existing person it replaces their password and authenticator once accepted."""
    limit(f"invites:{me['id']}", 20)
    with db.pool.connection() as c:
        link = auth.invite(c, body.email)
        audit(c, me["email"], "invited", body.email)
    tasks.add_task(mail.send, body.email, "Join the bulb factory", f"""{me['email']} invited you to the smart bulb factory page.

Install an authenticator app on your phone, then open this link:

{link}

It works for {auth.INVITE_HOURS} hours. If you did not expect this, ignore this email.
""")
    return {"message": "Invitation sent."}


@router.delete("/staff/{person}", status_code=204)
def remove_staff(person: UUID, me: Admin):
    if person == me["id"]:
        raise HTTPException(409, "You can't remove yourself.")
    with db.pool.connection() as c:
        row = c.execute("DELETE FROM staff WHERE id = %s RETURNING email", (person,)).fetchone()
        if not row:
            raise HTTPException(404, "No such person.")
        audit(c, me["email"], "removed", row["email"])


@router.get("/audit", response_model=list[schemas.AuditOut])
def read_audit(me: Admin):
    """The latest 200 actions."""
    with db.pool.connection() as c:
        return c.execute("SELECT at, who, action, detail FROM audit ORDER BY id DESC LIMIT 200").fetchall()
