from fastapi import APIRouter, HTTPException

from common import db
from common.security import limit, sha256

from .. import mqtt, schemas
from ..security import User

router = APIRouter(prefix="/v1/devices", tags=["Bulbs"])
NOT_FOUND = HTTPException(404, "No such bulb.")


@router.get("", response_model=list[schemas.DeviceOut])
def list_bulbs(user: User):
    with db.pool.connection() as c:
        return c.execute("SELECT id, name, online, state FROM devices WHERE owner = %s ORDER BY name, id",
                         (user,)).fetchall()


@router.post("", status_code=201, response_model=schemas.DeviceOut)
def claim(body: schemas.Claim, user: User):
    limit(f"claim:{user}")
    with db.pool.connection() as c:
        row = c.execute("UPDATE devices SET owner = %s WHERE id = %s AND claim_hash = %s AND owner IS NULL AND status = 'ready' "
                        "RETURNING id, name, online, state",
                        (user, body.id.strip().lower(), sha256(body.code.strip().upper()))).fetchone()
    if not row:
        raise HTTPException(404, "Wrong ID or code, or the bulb belongs to another account.")
    return row


@router.patch("/{device}", status_code=204)
def rename(device: str, body: schemas.Rename, user: User):
    with db.pool.connection() as c:
        if not c.execute("UPDATE devices SET name = %s WHERE id = %s AND owner = %s",
                         (body.name, device, user)).rowcount:
            raise NOT_FOUND


@router.delete("/{device}", status_code=204)
def release(device: str, user: User):
    with db.pool.connection() as c:
        if not c.execute("UPDATE devices SET owner = NULL, name = DEFAULT WHERE id = %s AND owner = %s",
                         (device, user)).rowcount:
            raise NOT_FOUND


@router.post("/{device}/state", status_code=202, response_model=schemas.Sent)
def control(device: str, body: schemas.Changes, user: User):
    """Sends the change. The bulb then reports its new state."""
    changes = body.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(422, "Nothing to change.")
    with db.pool.connection() as c:
        row = c.execute("SELECT online FROM devices WHERE id = %s AND owner = %s", (device, user)).fetchone()
    if not row:
        raise NOT_FOUND
    if not row["online"]:
        raise HTTPException(409, "The bulb is offline.")
    if not mqtt.send_command(device, changes):
        raise HTTPException(503, "Could not reach the bulb. Try again.")
    return {"sent": changes}
