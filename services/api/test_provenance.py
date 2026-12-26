import hashlib
import json
import secrets
from fastapi.testclient import TestClient
from main import app
from test_contracts import step, certificate, decision
from test_science import measured


def test_batch_evidence_and_history(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "lot.db"))
    monkeypatch.delenv("MECHSPC_REVIEWERS", raising=False)
    data = measured()
    stock = data["stocks"][0]
    p = stock["provenance"]
    with TestClient(app) as client:
        def compare():
            return client.post("/api/compare", json=data)

        for patch in [
            dict(processes=[step], lot=None),
            dict(processes=[dict(step, duration_min=None)]),
            dict(processes=[dict(step, performed="2024-03-01"), step]),
            dict(certificates=[dict(certificate, lot="other")]),
            dict(certificates=[certificate, certificate]),
        ]:
            stock["provenance"] = {**p, **patch}
            assert compare().status_code == 422
        stock["provenance"] = dict(p, processes=[step], certificates=[certificate])
        profile = compare().json()["rows"][0]["evidence_profile"]
        assert profile["density"]["basis"] == "measurement with uncertainty"
        assert profile["density"]["certificates"] == ["C-01"]
        assert not profile["thermal"]["available"]
        for v in range(2):
            stock["provenance"]["processes"][0] = dict(step, duration_min=120+v)
            saved = client.post("/api/materials", json=dict(stock=stock, expected_version=v))
            assert saved.status_code == 201
        origin = saved.json()["stock"]["library_origin"]
        assert client.get("/api/materials?q=Furnace+C-01").json()["items"]
        rows = client.get("/api/materials", params={"history":origin["id"]}).json()["items"]
        assert [r["stock"]["provenance"]["processes"][0]["duration_min"] for r in rows] == [121,120]


def test_authenticated_reviews(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "auth.db"))
    monkeypatch.delenv("MECHSPC_REVIEWERS", raising=False)
    data = measured()
    data["require_review"] = True
    stock = data["stocks"][0]
    stock["provenance"]["certificates"] = [certificate]
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    config = json.dumps({"B":digest})
    headers = {"Authorization": "Bearer " + token}
    with TestClient(app) as client:
        def review(auth=None, **updates):
            return client.post("/api/catalog/review", headers=auth,
                               json=dict(stock=stock,decision={**decision, **updates}))

        def row(s):
            response = client.post("/api/compare",json=dict(data, stocks=[s]))
            return response.json()["rows"][0]

        def log(auth=None):
            return client.post("/api/catalog/reviews", headers=auth, json=stock)

        assert log().status_code == 401
        assert review(headers).status_code == 401
        legacy = review().json()
        assert "event_id" not in legacy["review"]
        assert not row(legacy)["review_authenticated"]
        for raw in ["invalid", "{}", json.dumps({"B":digest,"C":digest})]:
            monkeypatch.setenv("MECHSPC_REVIEWERS",raw)
            assert review(headers).status_code == 503
        monkeypatch.setenv("MECHSPC_REVIEWERS",config)
        assert row(legacy)["review_status"] == "stale"
        assert review().status_code == log().status_code == 401
        assert review({"Authorization":"Bearer " + "z"*40}).status_code == 401
        assert review(headers,reviewer="Other").status_code == 403
        accepted = review(headers).json()
        assert row(accepted)["review_authenticated"]
        assert row(accepted)["review_status"] == "accepted"
        changed = json.loads(json.dumps(accepted))
        changed["provenance"]["certificates"][0]["number"] = "different"
        assert row(changed)["review_status"] == "stale"
        disputed = review(headers,decision="disputed").json()
        assert row(accepted)["review_status"] == "stale"
        assert row(disputed)["review_status"] == "disputed"
        assert token not in log(headers).text and digest not in log(headers).text
    with TestClient(app) as client:
        assert [x["review"]["decision"] for x in log(headers).json()] == ["disputed","accepted"]
    missing = tmp_path / "missing.db"
    monkeypatch.setenv("DB_PATH", str(missing))
    from science import Stock, review_status

    assert review_status(Stock(**accepted)) == "stale"
    assert not missing.exists()
    missing.touch()
    assert review_status(Stock(**accepted)) == "stale"
