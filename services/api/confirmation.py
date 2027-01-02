"""Authenticated decisions about the checked arithmetic, never equipment approval."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Header, HTTPException, Path
from pydantic import Field

from audit import RadioReport, verify, verify_radio
from evidence import Digest
from materials import Record
from access import arithmetic_enabled, calculation_reviewer as authenticate
from science import Design
from storage import database
from timing import TimingReport, verify_timing

router = APIRouter()


def initialize_confirmations(db):
    db.execute("""CREATE TABLE IF NOT EXISTS calculation_reviews (
        evidence TEXT NOT NULL, version INTEGER NOT NULL, recorded TEXT NOT NULL,
        reviewer TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,
        PRIMARY KEY (evidence, version)
    )""")


class Confirmation(Record):
    subject: Design | RadioReport | TimingReport
    evidence_id: Digest
    previous: int = Field(ge=0, lt=2**31-1)
    decision: Literal["approve", "withdraw"]
    reason: str = Field(min_length=1, max_length=300)


@router.get("/api/calculation-reviews/{evidence_id}")
def decisions(evidence_id: Annotated[str, Path(pattern="^[0-9a-f]{64}$")],
              authorization: str | None = Header(default=None)):
    detailed = authenticate(authorization) if authorization else None
    return history(evidence_id, detailed, arithmetic_enabled())


def history(evidence_id, detailed, enabled):
    with database() as (db, param):
        rows = db.execute(
            f"SELECT version,recorded,reviewer,decision,reason FROM calculation_reviews "
            f"WHERE evidence={param} ORDER BY version DESC LIMIT 50", (evidence_id,)
        ).fetchall()
    return dict(enabled=enabled, events=[
        dict(version=v, recorded=t, decision=decision, **(dict(reviewer=name, reason=reason) if detailed else {}))
        for v, t, name, decision, reason in rows
    ])


@router.post("/api/calculation-reviews", status_code=201)
def decide(record: Confirmation, authorization: str | None = Header(default=None)):
    reviewer = authenticate(authorization)
    if not reviewer:
        raise HTTPException(403, "Calculation review requires configured reviewers")
    subject = record.subject
    # Do not trust uploaded verdicts. Recompute against the current compiled checker.
    evidence = {Design: verify, RadioReport: verify_radio, TimingReport: verify_timing}[type(subject)](subject)
    if evidence["evidence_id"] != record.evidence_id:
        raise HTTPException(409, "Inputs or verification evidence changed")
    if record.decision == "approve" and (
        evidence["status"] != "agree" or
        isinstance(subject, TimingReport) and subject.bound_us > subject.tolerance_us
    ):
        raise HTTPException(409, "Only complete, matching, in-tolerance checks can be approved")
    with database() as (db, param):
        last = db.execute(
            f"SELECT version,decision FROM calculation_reviews WHERE evidence={param} "
            "ORDER BY version DESC LIMIT 1", (record.evidence_id,)
        ).fetchone()
        if (last or (0, "withdraw")) != (record.previous, "withdraw" if record.decision == "approve" else "approve"):
            raise HTTPException(409, "Review changed or duplicate decision")
        saved = db.execute(
            "INSERT INTO calculation_reviews (evidence,version,recorded,reviewer,decision,reason) VALUES ("
            + ",".join([param] * 6) + ") ON CONFLICT (evidence,version) DO NOTHING",
            (record.evidence_id, record.previous + 1, datetime.now(UTC).isoformat(),
             reviewer, record.decision, record.reason),
        )
        if saved.rowcount != 1:
            raise HTTPException(409, "A concurrent review was recorded")
    return history(record.evidence_id, reviewer, True)
