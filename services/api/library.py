"""Immutable, explicitly saved stock versions independent of design revisions."""

import json
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Response
from materials import Record, review_status
from pydantic import Field
from science import Stock
from storage import database

router = APIRouter(prefix="/api/materials", tags=["Material library"])


def initialize_library(db):
    db.execute("""
        CREATE TABLE IF NOT EXISTS material_versions (
          id TEXT PRIMARY KEY,
          name_key TEXT NOT NULL,
          version INTEGER NOT NULL CHECK (version > 0),
          created TEXT NOT NULL,
          terms TEXT NOT NULL,
          review_state TEXT NOT NULL,
          price DOUBLE PRECISION,
          snapshot TEXT NOT NULL,
          UNIQUE (name_key, version)
        )
    """)


class SaveMaterial(Record):
    stock: Stock
    expected_version: int = Field(default=0, ge=0, le=2147483646)


def search_terms(stock):
    terms = [stock.name, stock.source]
    for r in stock.readings:
        terms.extend([r.source, r.revision, r.license, r.conditions])
    if stock.identity:
        terms.extend([stock.identity.key, stock.identity.formula])
    if stock.polymer:
        terms.extend([stock.polymer.grade, stock.polymer.reference, stock.polymer.conditions])
    if stock.curve:
        terms.append(stock.curve.reference)
    if stock.provenance:
        p = stock.provenance
        terms.extend([p.grade, p.condition, p.reference, p.supplier, p.lot])
        for step in p.processes:
            terms.extend([step.operation, step.facility, step.record])
        for cert in p.certificates:
            terms.extend([cert.number, cert.issuer, cert.reference])
    if stock.optics:
        terms.append(stock.optics.vendor)
    terms.extend(c.name for c in stock.composition)
    if stock.specification:
        terms.extend(b.name for b in stock.specification.bands)
        terms.append(stock.specification.balance)
    return " ".join(t for t in terms if t).casefold()


def entry(row):
    identifier, version, created, status, snapshot = row
    return {
        "created": created,
        "status": status,
        "stock": {
            "curve": None,
            **json.loads(snapshot),
            "library_origin": {"id": identifier, "version": version},
        },
    }


COLUMNS = "id, version, created, review_state, snapshot"


@router.post("")
def save_material(request: SaveMaterial, response: Response):
    stock = request.stock
    key = stock.name.casefold()
    snapshot = stock.model_dump(exclude={"library_origin"})
    if stock.curve is None:
        snapshot.pop("curve", None)
    terms = search_terms(stock)
    if "\x00" in terms:
        raise HTTPException(422, "Material text cannot contain a null character")
    with database() as (db, param):

        def latest():
            return db.execute(
                f"SELECT {COLUMNS} FROM material_versions WHERE name_key={param} ORDER BY version DESC LIMIT 1",
                (key,),
            ).fetchone()

        current = latest()
        if current and json.loads(current[-1]) == snapshot:
            return entry(current)
        if (current[1] if current else 0) != request.expected_version:
            raise HTTPException(409, {"latest": entry(current) if current else None})
        values = (
            uuid4().hex,
            key,
            request.expected_version + 1,
            datetime.now(UTC).isoformat(),
            terms,
            review_status(stock),
            stock.price_usd,
            json.dumps(snapshot),
        )
        # The unique constraint resolves concurrent saves against the same head.
        inserted = db.execute(
            "INSERT INTO material_versions (id,name_key,version,created,terms,review_state,price,snapshot) "
            f"VALUES ({','.join([param] * len(values))}) ON CONFLICT (name_key,version) DO NOTHING RETURNING {COLUMNS}",
            values,
        ).fetchone()
        if not inserted:
            winner = latest()
            if json.loads(winner[-1]) == snapshot:
                return entry(winner)
            raise HTTPException(409, {"latest": entry(winner)})
        response.status_code = 201
        return entry(inserted)


@router.get("")
def search_materials(
    response: Response,
    q: str = Query("", max_length=160),
    status: Literal["accepted", "unreviewed", "disputed", "stale"] | None = None,
    priced: bool = False,
    max_price: float | None = Query(None, ge=0, le=1e7),
    history: str | None = Query(None, pattern=r"^[0-9a-f]{32}$"),
    offset: int = Query(0, ge=0, le=10000000),
    limit: int = Query(12, ge=1, le=50),
):
    response.headers["Cache-Control"] = "no-store"
    if "\x00" in q:
        raise HTTPException(422, "Invalid search text")
    with database() as (db, param):
        args = []
        filters = []
        if history:
            filters.append(
                f"name_key=(SELECT name_key FROM material_versions WHERE id={param})"
            )
            args.append(history)
        else:
            # Apply filters to the latest data, never promote an old accepted quote.
            filters.append(
                "NOT EXISTS (SELECT 1 FROM material_versions newer WHERE newer.name_key=v.name_key AND newer.version>v.version)"
            )
        contains = "instr" if param == "?" else "strpos"
        for token in q.casefold().split():
            filters.append(f"{contains}(terms,{param})>0")
            args.append(token)
        if status:
            filters.append(f"review_state={param}")
            args.append(status)
        if priced:
            filters.append("price IS NOT NULL")
        if max_price is not None:
            filters.append(f"price<={param}")
            args.append(max_price)
        rows = db.execute(
            f"SELECT {COLUMNS} FROM material_versions v WHERE {' AND '.join(filters)} "
            f"ORDER BY name_key, version DESC LIMIT {param} OFFSET {param}",
            (*args, limit + 1, offset),
        ).fetchall()
    return {"items": [entry(r) for r in rows[:limit]], "more": len(rows) > limit}
