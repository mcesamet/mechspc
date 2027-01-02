"""Local bearer grants. Authorization is checked at the start of each operation."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import time
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

Scope = Literal["materials.review", "calculations.review", "missions.read", "missions.write"]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Window(Strict):
    token_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    from_s: int = Field(ge=0)
    until_s: int = Field(le=253402300799)

    @model_validator(mode="after")
    def interval(self):
        if self.until_s <= self.from_s:
            raise ValueError("Empty interval")
        return self

    def active(self, now):
        return self.from_s <= now < self.until_s


class Member(Window):
    name: str = Field(pattern="^[A-Za-z0-9_.-]{1,80}$")
    scopes: list[Scope] = Field(min_length=1, max_length=4)


class Reader(Window):
    revision: str = Field(pattern="^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$")


class Policy(Strict):
    format: Literal["mechspc.access/1"]
    members: list[Member] = Field(max_length=256)
    readers: list[Reader] = Field(max_length=256)

    @model_validator(mode="after")
    def distinct(self):
        entries = self.members + self.readers
        if (len({entry.token_sha256 for entry in entries}) != len(entries)
                or len({m.name.casefold() for m in self.members}) != len(self.members)
                or len({r.revision for r in self.readers}) != len(self.readers)
                or any(len(set(m.scopes)) != len(m.scopes) for m in self.members)):
            raise ValueError("Duplicate grants")
        return self


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate key")
    return data


def current():
    source = os.getenv("MECHSPC_ACCESS_FILE")
    if source is None:
        return None
    path = Path(source)
    try:
        if (os.getenv("MECHSPC_REVIEWERS") or os.getenv("MECHSPC_MISSION_READERS")
                or not path.is_absolute() or path.is_symlink() or not path.is_file()):
            raise ValueError
        with path.open("rb") as f:
            raw = f.read(131073)
        if len(raw) > 131072:
            raise ValueError
        return Policy.model_validate(json.loads(raw.decode("utf-8"), object_pairs_hook=unique))
    except (OSError, ValueError, RecursionError):
        raise HTTPException(503, "Invalid access policy") from None


def configured():
    # An empty or expired policy must never re-enable self-reported approvals.
    return current() is not None or bool(reviewers())


def arithmetic_enabled():
    policy = current()
    if policy is None:
        return bool(reviewers())
    now = int(time.time())
    return any("calculations.review" in m.scopes and m.active(now) for m in policy.members)


def digest(authorization):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() == "bearer" and len(token) >= 32:
        return hashlib.sha256(token.encode()).hexdigest()
    raise HTTPException(401, "A valid token is required")


def authenticate(authorization, scope: Scope):
    policy = current()
    if policy is not None:
        supplied, now = digest(authorization), int(time.time())
        for member in policy.members:
            if hmac.compare_digest(member.token_sha256, supplied) and member.active(now):
                if scope not in member.scopes:
                    raise HTTPException(403, "Permission required for this operation")
                return member.name
    else:
        if scope in ("missions.read", "missions.write"):
            mission_readers()
        users = reviewers()
        if not users and not authorization:
            return None
        supplied = digest(authorization)
        for name, expected in users.items():
            if hmac.compare_digest(expected, supplied):
                return name
    raise HTTPException(401, "A valid reviewer token is required")


def calculation_reviewer(authorization):
    return authenticate(authorization, "calculations.review")


def authorize_summary(identifier, authorization):
    policy = current()
    if policy is None:
        readers = mission_readers()
    else:
        now = int(time.time())
        readers = {r.revision: r.token_sha256 for r in policy.readers if r.active(now)}
    if not readers:
        raise HTTPException(404, "Summary access is disabled")
    supplied = digest(authorization)
    expected = readers.get(identifier)
    if not expected or not hmac.compare_digest(expected, supplied):
        raise HTTPException(401, "A valid mission reader token is required")


# Compatibility for deployments using static reviewer and summary maps.
def reviewers():
    raw = os.getenv("MECHSPC_REVIEWERS", "")
    if not raw:
        return {}
    try:
        records = json.loads(raw, object_pairs_hook=unique)
        if (not isinstance(records, dict) or not records
                or not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name)
                           and isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
                           for name, value in records.items())
                or len({name.casefold() for name in records}) != len(records)
                or len(set(records.values())) != len(records)):
            raise ValueError
    except (ValueError, RecursionError):
        raise HTTPException(503, "Invalid reviewer configuration") from None
    return records


def mission_readers():
    raw = os.getenv("MECHSPC_MISSION_READERS", "")
    if not raw:
        return {}
    users = reviewers()
    try:
        readers = json.loads(raw, object_pairs_hook=unique)
        if (not users or not isinstance(readers, dict) or not readers
                or not all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h)
                           for h in readers.values())
                or len(set(readers.values())) != len(readers)
                or set(users.values()).intersection(readers.values())):
            raise ValueError
    except (ValueError, RecursionError):
        raise HTTPException(503, "Use separate reader tokens and configure reviewers") from None
    return readers
