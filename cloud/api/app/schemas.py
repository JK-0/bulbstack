"""Request and response bodies."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Email = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")]
Password = Annotated[str, Field(min_length=10, max_length=200)]
Token = Annotated[str, Field(max_length=100)]
Channel = Annotated[int, Field(ge=0, le=255)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Credentials(Body):
    email: Email
    password: Password


class EmailOnly(Body):
    email: Email


class EmailToken(Body):
    token: Token


class NewPassword(Body):
    token: Token
    password: Password


class ChangePassword(Body):
    current: str = Field(max_length=200)
    password: Password


class Claim(Body):
    id: str = Field(max_length=40)
    code: str = Field(max_length=64)


class Rename(Body):
    name: str = Field(min_length=1, max_length=40)


class Changes(Body):
    """Send only what should change."""
    on: bool = None
    brightness: int = Field(None, ge=1, le=100)
    mode: Literal["white", "color"] = None
    kelvin: int = Field(None, ge=2700, le=6500)
    color: list[Channel] = Field(None, min_length=3, max_length=3)


class SessionOut(BaseModel):
    token: str


class Message(BaseModel):
    message: str


class DeviceOut(BaseModel):
    id: str
    name: str
    online: bool
    state: dict | None


class AccountOut(BaseModel):
    email: str
    created_at: datetime


class Export(AccountOut):
    sessions_expire: list[datetime]
    bulbs: list[DeviceOut]


class Sent(BaseModel):
    sent: dict
