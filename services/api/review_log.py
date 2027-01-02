"""Append-only material decisions."""

import json
import os
from pathlib import Path
from datetime import UTC, datetime

from storage import database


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
