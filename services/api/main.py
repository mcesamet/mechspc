import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from uuid import uuid4

from audit import check_result, verify, verify_radio
from equations import REGISTER
from confirmation import initialize_confirmations, router as confirmation_router
from timing import verify_timing
from exchange import Exchange, exchange_preview
from identities import identities
from catalog_import import preview
from fastapi import FastAPI, HTTPException, Header
from review_log import append_review, history as review_history, initialize_reviews
from library import initialize_library, router
from materials import Decision, Review, Specification, fingerprint
from science import CATALOG, Design, Stock, compare, native
from storage import database
from mission import Mission, MissionKey, MissionSummary, evaluate_mission
from access import authenticate, authorize_summary
from studies import inspect_design, run_study


@asynccontextmanager
async def lifespan(app):
    with database() as (db, param):
        initialize_library(db)
        db.execute("CREATE TABLE IF NOT EXISTS missions (id TEXT PRIMARY KEY, "
                   "created TEXT, name TEXT, author TEXT, snapshot TEXT)")
        initialize_reviews(db, param)
        initialize_confirmations(db)
        db.execute(
            "CREATE TABLE IF NOT EXISTS revisions (id TEXT PRIMARY KEY, created TEXT, snapshot TEXT)"
        )
    yield


app = FastAPI(lifespan=lifespan)
app.include_router(router)
app.include_router(confirmation_router)
app.post("/api/compare")(compare)
app.post("/api/verify")(verify)
app.post("/api/verify-radio")(verify_radio)
app.post("/api/verify-timing")(verify_timing)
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
    reviewer = authenticate(authorization, "materials.review")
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
    if not authenticate(authorization, "materials.review"):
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

@app.post("/api/missions/preview")
def preview_mission(mission: Mission):
    return dict(mission=mission.model_dump(), result=evaluate_mission(mission))


@app.post("/api/missions", status_code=201)
def save_mission(mission: Mission, authorization: str | None = Header(default=None)):
    author = authenticate(authorization, "missions.write")
    snapshot = dict(id=str(uuid4()), created=datetime.now(UTC).isoformat(), author=author,
                    name=mission.name, mission=mission.model_dump(), result=evaluate_mission(mission))
    with database() as (db, param):
        db.execute("INSERT INTO missions VALUES (" + ",".join([param]*5) + ")",
                   (snapshot["id"], snapshot["created"], mission.name, author,
                    json.dumps(snapshot, allow_nan=False)))
    return snapshot


@app.get("/api/missions")
def mission_history(authorization: str | None = Header(default=None)):
    authenticate(authorization, "missions.read")
    with database() as (db, _):
        rows = db.execute("SELECT id,created,name,author FROM missions ORDER BY created DESC LIMIT 50")
        return [dict(id=i, created=c, name=n, author=a) for i,c,n,a in rows.fetchall()]


@app.get("/api/missions/{identifier}")
def mission_revision(identifier: str, authorization: str | None = Header(default=None)):
    authenticate(authorization, "missions.read")
    return read_mission(identifier)


def read_mission(identifier):
    with database() as (db, param):
        row = db.execute(f"SELECT snapshot FROM missions WHERE id={param}", (identifier,)).fetchone()
    if row is None:
        raise HTTPException(404, "Unknown mission revision")
    return json.loads(row[0])

@app.post("/api/mission-summary")
def mission_summary(key: MissionKey, authorization: str | None = Header(default=None)):
    authorize_summary(key.identifier, authorization)
    result = read_mission(key.identifier)["result"]
    return MissionSummary(identifier=key.identifier,
                          adjusted_margin_db=result["contact"]["adjusted_margin_db"],
                          reserve_margin_wh=result["battery"]["reserve_margin_wh"],
                          visibility_min=result["contact"]["visibility_min"],
                          issue_count=len(result["issues"])).model_dump()
