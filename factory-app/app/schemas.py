"""Request and response bodies."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Code = Annotated[str, Field(pattern=r"^[0-9]{6}$")]
Token = Annotated[str, Field(max_length=100)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class InviteToken(Body):
    token: Token


class Accept(Body):
    token: Token
    password: str = Field(min_length=12, max_length=200)
    code: Code


class Login(Body):
    email: Email
    password: str = Field(max_length=200)
    code: Code


class NewStaff(Body):
    email: Email


class NewBatch(Body):
    model: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9 ._-]{1,40}$")]
    count: int = Field(ge=1, le=200)


class InviteOut(BaseModel):
    email: str
    secret: str
    qr_svg: str


class SessionOut(BaseModel):
    token: str


class StaffOut(BaseModel):
    id: UUID
    email: str
    active: bool


class BatchOut(BaseModel):
    id: int
    model: str
    created_at: datetime
    created_by: str
    total: int
    tested: int
    ready: int
    added: int
    blocked: int


class BulbOut(BaseModel):
    id: str
    batch_id: int | None
    model: str | None
    status: Literal["made", "ready", "blocked"]
    tested: bool
    online: bool
    added: bool
    firmware: str | None


class Marked(BaseModel):
    marked: int


class AuditOut(BaseModel):
    at: datetime
    who: str
    action: str
    detail: str
