import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager, closing
from datetime import datetime, timezone
from uuid import uuid4
import json

import psycopg
from fastapi import FastAPI
from science import Design, compare, CATALOG, Stock, native
from studies import inspect_design, run_study


@contextmanager
def database():
    url = os.getenv("DATABASE_URL")
    conn = (
        psycopg.connect(url)
        if url
        else sqlite3.connect(os.getenv("DB_PATH", "designs.db"))
    )
    with closing(conn), conn:
        yield conn, "%s" if url else "?"


@asynccontextmanager
async def lifespan(app):
    with database() as (db, _):
        db.execute(
            "CREATE TABLE IF NOT EXISTS revisions (id TEXT PRIMARY KEY, created TEXT, snapshot TEXT)"
        )
    yield


app = FastAPI(lifespan=lifespan)
app.post("/api/compare")(compare)
app.post("/api/inspect")(inspect_design)
app.post("/api/studies")(run_study)


@app.get("/api/schema")
def schema():
    return app.openapi()


@app.get("/api/health")
def health():
    with database() as (db, _):
        db.execute("SELECT 1")
    return {"ready": True,"engine":"rust" if native else "python"}


@app.post("/api/revisions", status_code=201)
def save(design: Design):
    snapshot = dict(
        id=str(uuid4()),
        created=datetime.now(timezone.utc).isoformat(),
        design=design.model_dump(),
        result=compare(design),
    )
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
