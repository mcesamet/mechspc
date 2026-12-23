"""Isolate all data, including the old revision table, in temporary SQLite."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
from main import app, catalog
from pytest import fixture, mark
from test_science import measured

URL = "/api/materials"


@fixture
def path(monkeypatch, tmp_path):
    db = str(tmp_path / "stock.db")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", db)
    return db


def save(client, stock, version=0):
    return client.post(URL, json={"stock": stock, "expected_version": version})


def items(client, **params):
    res = client.get(URL, params=params)
    assert res.status_code == 200
    assert res.headers["cache-control"] == "no-store"
    return res.json()["items"]


def test_upgrade_restart_and_history(path):
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE revisions (id TEXT PRIMARY KEY, created TEXT, snapshot TEXT)"
        )
        conn.execute(
            """INSERT INTO revisions VALUES ('prior','2025','{"id":"prior"}')"""
        )
    data = measured()
    with TestClient(app) as client:
        assert client.get("/api/revisions").json() == [{"id": "prior"}]
        assert items(client) == []
        first = save(client, data["stocks"][0])
        assert first.status_code == 201
        stock = first.json()["stock"]
        assert stock["library_origin"]["version"] == 1
        data["stocks"][0] = stock
        assert client.post("/api/revisions", json=data).status_code == 201
        duplicate = save(client, stock)
        assert duplicate.status_code == 200 and duplicate.json() == first.json()
        changed = dict(stock, price_usd=20, name="a")
        conflict = save(client, changed)
        assert conflict.status_code == 409
        assert conflict.json()["detail"]["latest"] == first.json()
        second = save(client, changed, 1)
        assert (
            second.status_code == 201
            and second.json()["stock"]["library_origin"]["version"] == 2
        )
    with TestClient(app) as client:
        assert items(client) == [second.json()]
        assert items(client, history=stock["library_origin"]["id"]) == [
            second.json(),
            first.json(),
        ]
        assert items(client, max_price=15) == []
        assert client.get("/api/revisions").json()[0]["design"]["stocks"][0] == stock


def test_preserve_review_and_filter_latest(path):
    stock = measured()["stocks"][0]
    stock["specification"] = {
        "basis": "mass",
        "bands": [{"name": "Mg", "low": 1, "high": 2}],
        "balance": "Al",
    }
    with TestClient(app) as client:
        reviewed = client.post(
            "/api/catalog/review",
            json={
                "stock": stock,
                "decision": {
                    "author": "Alex",
                    "reviewer": "Bea",
                    "notes": "Supplier data",
                    "decision": "accepted",
                },
            },
        ).json()
        saved = save(client, reviewed).json()
        assert items(client, status="accepted", q="6061 T6 Mill AA-1 Mg") == [saved]
        data = measured()
        data["stocks"][0] = saved["stock"]
        row = client.post("/api/compare", json=data).json()["rows"][0]
        assert row["review_status"] == "accepted"
        changed = save(client, dict(saved["stock"], density_g_cm3=3), 1).json()
        assert items(client, status="accepted") == []
        assert items(client, status="stale") == [changed]


def test_literal_search_filters_and_paging(path):
    with TestClient(app) as client:
        stocks = measured()["stocks"]
        for s, name, price in zip(stocks, ["A%_", "Bär", "C"], [0, None, 2]):
            assert save(client, dict(s, name=name, price_usd=price)).status_code == 201
        assert len(items(client, priced=True)) == 2
        assert items(client, q="%_") == items(client, max_price=0)
        assert len(items(client, q="BÄR")) == 1
        page = client.get(URL, params={"limit": 2}).json()
        assert page["more"] and len(page["items"]) == 2
        tail = client.get(URL, params={"limit": 2, "offset": 2}).json()
        assert not tail["more"] and tail["items"] == items(client, q="C")


def test_parallel_updates_do_not_overwrite(path):
    with TestClient(app) as client:
        stock = save(client, measured()["stocks"][0]).json()["stock"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda price: save(client, dict(stock, price_usd=price), 1),
                    [15, 16],
                )
            )
        assert sorted(r.status_code for r in results) == [201, 409]
        assert len(items(client, history=stock["library_origin"]["id"])) == 2


def test_catalog_validation_and_version_reference(path):
    with TestClient(app) as client:
        stock = catalog()[0].model_dump()
        saved = save(client, stock).json()["stock"]
        assert save(client, saved).status_code == 200
        assert save(client, dict(saved, density_g_cm3=1), 1).status_code == 422
        assert (
            save(client, dict(saved, library_origin={"version": 0}), 1).status_code
            == 422
        )
        assert save(client, measured()["stocks"][0], 3).status_code == 409


@mark.parametrize(
    "params",
    [
        {"status": "unknown"},
        {"history": "bad"},
        {"limit": 51},
        {"offset": -1},
        {"max_price": -1},
    ],
)
def test_invalid_parameters(path, params):
    with TestClient(app) as client:
        assert client.get(URL, params=params).status_code == 422
