import logging

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, HTTPException, Response

from common import db
from common.security import limit

from .. import broker, package, schemas
from ..auth import Admin, audit

router = APIRouter(prefix="/v1", tags=["Bulbs"])
log = logging.getLogger("uvicorn.error")
BULBS = ("SELECT d.id, d.batch_id, b.model, d.status, d.first_seen_at IS NOT NULL AS tested, d.online, "
         "d.owner IS NOT NULL AS added, d.state->>'firmware' AS firmware "
         "FROM devices d LEFT JOIN batches b ON b.id = d.batch_id ")


@router.get("/batches", response_model=list[schemas.BatchOut])
def list_batches(me: Admin):
    with db.pool.connection() as c:
        return c.execute(
            "SELECT b.id, b.model, b.created_at, b.created_by, count(d.id) AS total, "
            "count(d.first_seen_at) AS tested, count(*) FILTER (WHERE d.status = 'ready') AS ready, "
            "count(d.owner) AS added, count(*) FILTER (WHERE d.status = 'blocked') AS blocked "
            "FROM batches b LEFT JOIN devices d ON d.batch_id = b.id GROUP BY b.id ORDER BY b.id DESC LIMIT 200"
        ).fetchall()


@router.post("/batches", status_code=201, response_class=Response,
             responses={201: {"content": {"application/zip": {}}}})
def register_batch(body: schemas.NewBatch, me: Admin):
    """Registers new bulbs. The reply is a ZIP file with their keys, which are not stored anywhere."""
    limit(f"batch:{me['id']}", 20)
    try:
        with db.pool.connection() as c:
            batch = c.execute("INSERT INTO batches (model, created_by) VALUES (%s, %s) RETURNING id",
                              (body.model, me["email"])).fetchone()["id"]
            bulbs, archive = package.make_batch(batch, body.model, body.count)
            c.cursor().executemany(
                "INSERT INTO devices (id, claim_hash, certificate, batch_id, name) VALUES (%s, %s, %s, %s, %s)",
                [(*b, batch, body.model) for b in bulbs])
            audit(c, me["email"], "registered", f"batch {batch}: {body.count} x {body.model}")
    except (BotoCoreError, ClientError):
        log.exception("Could not sign certificates")
        raise HTTPException(502, "AWS could not sign the certificates. Nothing was registered.")
    return Response(archive, 201, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="batch-{batch}.zip"'})


@router.get("/batches/{batch}/bulbs", response_model=list[schemas.BulbOut])
def batch_bulbs(batch: int, me: Admin):
    with db.pool.connection() as c:
        return c.execute(BULBS + "WHERE d.batch_id = %s ORDER BY d.id", (batch,)).fetchall()


@router.get("/bulbs/{device}", response_model=schemas.BulbOut)
def find_bulb(device: str, me: Admin):
    with db.pool.connection() as c:
        row = c.execute(BULBS + "WHERE d.id = %s", (device,)).fetchone()
    if not row:
        raise HTTPException(404, "No such bulb.")
    return row


@router.post("/batches/{batch}/ready", response_model=schemas.Marked)
def mark_ready(batch: int, me: Admin):
    """Releases every tested bulb of a batch for sale. Untested bulbs are left out."""
    with db.pool.connection() as c:
        count = c.execute("UPDATE devices SET status = 'ready' WHERE batch_id = %s AND status = 'made' "
                          "AND first_seen_at IS NOT NULL", (batch,)).rowcount
        if count:
            audit(c, me["email"], "marked ready", f"batch {batch}: {count} bulbs")
    return {"marked": count}


@router.post("/bulbs/{device}/block", status_code=204)
def block_bulb(device: str, me: Admin):
    """For stolen or hacked bulbs. Can't be undone."""
    try:
        with db.pool.connection() as c:
            row = c.execute("UPDATE devices SET status = 'blocked', owner = NULL, online = false "
                            "WHERE id = %s RETURNING certificate", (device,)).fetchone()
            if not row:
                raise HTTPException(404, "No such bulb.")
            if row["certificate"]:
                broker.block(c, row["certificate"])
            audit(c, me["email"], "blocked", device)
    except (BotoCoreError, ClientError, OSError):
        log.exception("Could not block %s", device)
        raise HTTPException(502, "The broker could not block this bulb. Nothing was changed; try again.")
