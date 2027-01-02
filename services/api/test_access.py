"""Exercise one process while the host atomically replaces the policy."""
import hashlib
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

import access
from main import app
from test_contracts import decision, mission, timing
from test_science import measured


def token(name):
    return ("fixture-" + name) * 5


def auth(name):
    return {"Authorization": "Bearer " + token(name)}


def window(name):
    return dict(from_s=100, until_s=110, token_sha256=hashlib.sha256(token(name).encode()).hexdigest())


def member(name, *scopes):
    return dict(window(name), name=name, scopes=list(scopes))


def install(path, *members, readers=()):
    temp = path.with_suffix(".new")
    temp.write_text(json.dumps(dict(format="mechspc.access/1", members=members, readers=readers)))
    temp.replace(path)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    path = tmp_path / "access.json"
    for key in ("DATABASE_URL", "MECHSPC_REVIEWERS", "MECHSPC_MISSION_READERS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "access.db"))
    monkeypatch.setenv("MECHSPC_ACCESS_FILE", str(path))
    clock = SimpleNamespace(now=100)
    monkeypatch.setattr(access, "time", SimpleNamespace(time=lambda: clock.now))
    with TestClient(app) as client:
        yield client, path, clock


def test_live_revocation_and_separation(setup):
    client, path, clock = setup
    source = member("B", "materials.review")
    calc = member("math", "calculations.review")
    writer = member("archive", "missions.write")
    install(path, source, calc, writer)
    stock = measured()["stocks"][0]
    request = dict(stock=stock, decision=decision)
    review = "/api/catalog/review"
    assert client.post(review, headers=auth("B"), json=request).json()["review"]["event_id"]
    assert client.post(review, headers=auth("math"), json=request).status_code == 403
    assert client.get("/api/missions", headers=auth("B")).status_code == 403
    assert client.get("/api/missions", headers=auth("archive")).status_code == 403
    assert client.post("/api/missions", headers=auth("math"), json=mission).status_code == 403
    saved = client.post("/api/missions", headers=auth("archive"), json=mission).json()
    assert saved["author"] == "archive"
    evidence = client.post("/api/verify-timing", json=timing).json()["evidence_id"]
    record = dict(subject=timing, evidence_id=evidence, previous=0, decision="approve", reason="synthetic")
    route = "/api/calculation-reviews"
    assert client.post(route, json=record, headers=auth("B")).status_code == 403
    assert client.post(route, json=record, headers=auth("math")).status_code == 201
    history = route + "/" + evidence
    assert client.get(history, headers=auth("archive")).status_code == 403
    assert client.get(history).json()["enabled"]
    assert client.get(history, headers=auth("math")).json()["events"][0]["reviewer"] == "math"
    reader = dict(window("summary"), revision=saved["id"])
    install(path, member("archive", "missions.read"), readers=[reader])
    assert client.get(history, headers=auth("math")).status_code == 401
    assert client.post(review, headers=auth("B"), json=request).status_code == 401
    assert client.get("/api/missions", headers=auth("archive")).status_code == 200
    assert client.get("/api/missions", headers=auth("summary")).status_code == 401
    assert client.post("/api/missions", json=mission, headers=auth("archive")).status_code == 403
    route = "/api/mission-summary"
    key = dict(identifier=saved["id"])
    assert client.post(route, json=key, headers=auth("archive")).status_code == 401
    assert client.post(route, json=key, headers=auth("summary")).status_code == 200
    clock.now = 110
    assert client.post(route, json=key, headers=auth("summary")).status_code == 404
    install(path, calc)
    for clock.now in (99, 110):
        assert client.get(history, headers=auth("math")).status_code == 401
        assert not client.get(history).json()["enabled"]
    clock.now = 109
    assert client.get(history, headers=auth("math")).status_code == 200
    install(path)
    assert access.configured()
    assert client.get("/api/missions").status_code == 401
    assert client.post(review, json=request).status_code == 401
    assert client.post(review, json=request, headers=auth("B")).status_code == 401
    assert "reviewer" not in client.get(history).json()["events"][0]


def test_fail_closed(setup, monkeypatch):
    client, path, _ = setup

    def rejected():
        response = client.get("/api/missions", headers=auth("B"))
        assert response.status_code == 503
        assert response.json() == {"detail": "Invalid access policy"}

    rejected()
    for raw in [b"", b"{}" + b" " * 131071, b"\xff", b'{"members":[],"members":[]}', b"[" * 1300]:
        path.write_bytes(raw)
        rejected()
    good = member("B", "materials.review")
    reader = dict(window("B"), revision="12345678-1234-1234-1234-123456789012")
    for bad in [dict(good, until_s=100), dict(good, name="bad id"), dict(good, from_s=True),
                dict(good, token_sha256="x"*64), dict(good, scopes=["admin"]), dict(good, raw="secret"),
                dict(good, scopes=good["scopes"] * 2), dict(good, scopes=[])]:
        install(path, bad)
        rejected()
    install(path, good, member("b", "missions.read"))
    rejected()
    install(path, good, readers=[reader])
    rejected()
    install(path, readers=[reader, dict(reader, **window("other"))])
    rejected()
    install(path, good)
    for env in ("MECHSPC_REVIEWERS", "MECHSPC_MISSION_READERS"):
        monkeypatch.setenv(env, "{}")
        rejected()
        monkeypatch.delenv(env)
    for value in ("", "relative.json", str(path.parent)):
        monkeypatch.setenv("MECHSPC_ACCESS_FILE", value)
        rejected()
