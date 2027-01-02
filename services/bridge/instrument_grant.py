"""An explicitly selected summary. Never open a project or a live device."""
from hashlib import sha256
import json
from pathlib import Path
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Summary(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["mechspc.channel-summary/1"]
    origin: Literal["serial", "gateway", "simulated"]
    unit: Literal["K", "°C", "V", "A", "W", "rpm", "N·m", "Pa", "unlisted"]
    accepted: int = Field(ge=1, le=5000)
    sequence_gaps: int = Field(ge=0, le=2**53 - 1)
    late: int = Field(ge=0, le=4999)
    unknown_utc: int = Field(ge=0, le=5000)
    missing_u: int = Field(ge=0, le=5000)


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    format: Literal["mechspc.channel-grant/1"]
    issued_s: int = Field(ge=0, le=2**53 - 1)
    expires_s: int = Field(ge=0, le=2**53 - 1)
    summary: Summary


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key")
    return result


def read_grant(source, expected):
    path = Path(source)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Invalid selection")
    with path.open("rb") as f:
        raw = f.read(4097)
    if len(raw) > 4096 or sha256(raw).hexdigest() != expected:
        raise ValueError("Unapproved bytes")
    grant = Grant.model_validate(json.loads(raw.decode("utf-8"), object_pairs_hook=unique))
    if not grant.issued_s <= int(time.time()) < grant.expires_s <= grant.issued_s + 900:
        raise ValueError("Invalid interval")
    s = grant.summary
    if s.accepted + s.late > 5000 or max(s.missing_u, s.unknown_utc) > s.accepted:
        raise ValueError("Inconsistent counts")
    return s.model_dump()
