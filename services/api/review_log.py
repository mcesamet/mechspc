"""Server-side reviewer authentication and append-only decisions."""

import hashlib
import hmac
import json
import os
import re
from pathlib import Path
from datetime import UTC, datetime

from fastapi import HTTPException
from storage import database


def reviewers():
    raw = os.getenv("MECHSPC_REVIEWERS", "")
    if not raw:
        return {}
    try:
        records = json.loads(raw)
        if (not isinstance(records, dict) or not records
                or not all(re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", name)
                           and isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
                           for name, value in records.items())
                or len({name.casefold() for name in records}) != len(records)
                or len(set(records.values())) != len(records)):
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Invalid reviewer configuration") from None
    return records


def authenticate(authorization):
    users = reviewers()
    if not users and not authorization:
        return None
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() == "bearer" and len(token) >= 32:
        digest = hashlib.sha256(token.encode()).hexdigest()
        for name, expected in users.items():
            if hmac.compare_digest(expected, digest):
                return name
    raise HTTPException(401, "A valid reviewer token is required")


def initialize_reviews(db, param):
    key = "INTEGER PRIMARY KEY AUTOINCREMENT" if param == "?" else "BIGSERIAL PRIMARY KEY"
    db.execute(f"""CREATE TABLE IF NOT EXISTS source_reviews (
        seq {key}, event TEXT UNIQUE NOT NULL, material TEXT NOT NULL,
        created TEXT NOT NULL, snapshot TEXT NOT NULL, decision TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS review_material ON source_reviews(material, seq)")


def append_review(material, review):
    with database() as (db, param):
        db.execute(
            "INSERT INTO source_reviews (event,material,created,snapshot,decision) VALUES ("
            + ",".join([param] * 5) + ")",
            (review.event_id, material, datetime.now(UTC).isoformat(), review.snapshot,
             review.model_dump_json()),
        )


def current_review(material, review):
    # Replay on a different workstation must not create an empty SQLite file
    # or accept an event without its original database.
    if not os.getenv("DATABASE_URL") and not Path(os.getenv("DB_PATH", "designs.db")).is_file():
        return False
    with database() as (db, param):
        if param == "?" and not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_reviews'"
        ).fetchone():
            return False
        row = db.execute(
            f"SELECT event,snapshot FROM source_reviews WHERE material={param} ORDER BY seq DESC LIMIT 1",
            (material,),
        ).fetchone()
    return row == (review.event_id, review.snapshot)


def history(material):
    with database() as (db, param):
        rows = db.execute(
            f"SELECT created,decision FROM source_reviews WHERE material={param} ORDER BY seq DESC LIMIT 50",
            (material,),
        ).fetchall()
    return [dict(created=created, review=json.loads(decision)) for created, decision in rows]


def mission_readers():
    raw = os.getenv("MECHSPC_MISSION_READERS", "")
    if not raw:
        return {}
    users = reviewers()
    try:
        readers = json.loads(raw)
        if (not users or not isinstance(readers, dict) or not readers
                or not all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h)
                           for h in readers.values())
                or len(set(readers.values())) != len(readers)
                or set(users.values()).intersection(readers.values())):
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Use separate reader tokens and configure reviewers") from None
    return readers


def mission_user(authorization):
    mission_readers()
    return authenticate(authorization)


def authorize_summary(identifier, authorization):
    readers = mission_readers()
    if not readers:
        raise HTTPException(404, "Summary access is disabled")
    scheme, _, token = (authorization or "").partition(" ")
    expected = readers.get(identifier)
    if (scheme.lower() != "bearer" or len(token) < 32 or not expected
            or not hmac.compare_digest(expected, hashlib.sha256(token.encode()).hexdigest())):
        raise HTTPException(401, "A valid mission reader token is required")
