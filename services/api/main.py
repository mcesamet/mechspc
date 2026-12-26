import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from audit import check_result, verify, verify_radio
from equations import REGISTER
from exchange import Exchange, exchange_preview
from identities import identities
from catalog_import import preview
from fastapi import FastAPI, HTTPException, Header
from review_log import append_review, authenticate, history as review_history, initialize_reviews
from library import initialize_library, router
from materials import Decision, Review, Specification, fingerprint
from science import CATALOG, Design, Stock, compare, native
from storage import database
from studies import inspect_design, run_study


@asynccontextmanager
async def lifespan(app):
    with database() as (db, param):
        initialize_library(db)
        initialize_reviews(db, param)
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
def record_review(stock: Stock, decision: Decision, authorization: str | None = Header(None)):
    reviewer = authenticate(authorization)
    if reviewer and reviewer != decision.reviewer:
        raise HTTPException(403, "Reviewer must match the token owner")
    if stock.provenance is None:
        raise HTTPException(422, "A review requires traceable stock")
    details = {
        **decision.model_dump(),
        "recorded": datetime.now(UTC).date().isoformat(),
    }
    if reviewer:
        details["event_id"] = uuid4().hex
    record = Review(**details, snapshot=fingerprint(stock, details))
    if reviewer:
        append_review(fingerprint(stock, {}), record)
    return Stock(**{**stock.model_dump(), "review": record})


@app.post("/api/catalog/reviews")
def source_history(stock: Stock, authorization: str | None = Header(None)):
    if not authenticate(authorization):
        raise HTTPException(401, "Configure reviewer tokens to access the review log")
    return review_history(fingerprint(stock, {}))


@app.post("/api/catalog/bounds")
def bounds(specification: Specification):
    return specification.bounds()


@app.post("/api/exchange/preview")
def preview_exchange(request: Exchange):
    try:
        return exchange_preview(request)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
