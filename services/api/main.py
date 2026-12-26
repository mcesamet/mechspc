import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from audit import check_result, verify, verify_radio
from equations import REGISTER
from identities import identities
from catalog_import import preview
from fastapi import FastAPI, HTTPException
from library import initialize_library, router
from materials import Decision, Review, Specification, fingerprint
from science import CATALOG, Design, Stock, compare, native
from storage import database
from studies import inspect_design, run_study


@asynccontextmanager
async def lifespan(app):
    with database() as (db, _):
        initialize_library(db)
        db.execute(
            "CREATE TABLE IF NOT EXISTS revisions (id TEXT PRIMARY KEY, created TEXT, snapshot TEXT)"
        )
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)
app.post("/api/compare")(compare)
app.post("/api/verify")(verify)
app.post("/api/verify-radio")(verify_radio)
app.get("/api/identities")(identities)
app.post("/api/inspect")(inspect_design)
app.post("/api/studies")(run_study)


@app.get("/api/equations")
def equations():
    return REGISTER


@app.get("/api/schema")
def schema():
    return app.openapi()


@app.get("/api/health")
def health():
    with database() as (db, _):
        db.execute("SELECT 1")
    return {"ready": True, "engine": "rust" if native else "python"}


@app.post("/api/revisions", status_code=201)
def save(design: Design):
    result = compare(design)
    try:
        evidence = check_result(design, result)
    except HTTPException as exc:
        if exc.status_code != 503:
            raise
        evidence = {"status": "unavailable"}
    snapshot = {
        "id": str(uuid4()),
        "created": datetime.now(UTC).isoformat(),
        "design": design.model_dump(),
        "result": result,
        "verification": evidence,
    }
    with database() as (db, param):
        db.execute(
            f"INSERT INTO revisions VALUES ({param},{param},{param})",
            (snapshot["id"], snapshot["created"], json.dumps(snapshot)),
        )
    return snapshot


@app.get("/api/revisions")
def history():
    with database() as (db, _):
        rows = db.execute(
            "SELECT snapshot FROM revisions ORDER BY created DESC LIMIT 50"
        ).fetchall()
    return [json.loads(row[0]) for row in rows]


@app.get("/api/catalog")
def catalog():
    return [Stock(**record, price_usd=None) for record in CATALOG.values()]


app.post("/api/catalog/preview")(preview)


@app.post("/api/catalog/review")
def record_review(stock: Stock, decision: Decision):
    if stock.provenance is None:
        raise HTTPException(422, "A review requires traceable stock")
    details = {
        **decision.model_dump(),
        "recorded": datetime.now(UTC).date().isoformat(),
    }
    record = Review(**details, snapshot=fingerprint(stock, details))
    return Stock(**{**stock.model_dump(), "review": record})


@app.post("/api/catalog/bounds")
def bounds(specification: Specification):
    return specification.bounds()
