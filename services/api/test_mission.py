from hashlib import sha256
import json
from math import pi
from fastapi.testclient import TestClient
from pytest import approx, raises

from main import app
from mission import Mission, evaluate_mission
from test_contracts import mission


def test_mechanical_and_energy():
    result = evaluate_mission(Mission(**mission))
    assert result["issues"] == ["Transmission exceeds ideal overhead pass"]
    assert result["link"]["bus_w"] == 6
    assert result["contact"]["visibility_min"] == approx(7.941309182)
    assert result["contact"]["rate_limit_kbps"] == 500
    low = 15 - (2 * 35 + 8 * 6) / 60 / 0.9
    assert result["battery"]["minimum_wh"] == approx(low)
    assert result["battery"]["end_wh"] == approx(low + 6.4 * 0.9)
    assert result["structure"]["stress_mpa"] == approx(20 / (81 * pi))
    assert result["environment"]["erosion_um"] == approx(0.3)
    assert result["optics"]["matrix"] == [0.25, 75, 0, 4]
    assert result["optics"]["back_focus_mm"] is None
    assert result["payload"]["bench"]["status"] == "compared"
    assert result["lightest_first"][0]["movement_um"] == approx(18.4)


def test_limiting_cases():
    r = dict(mission["radio"], range_km=0.001, channel_khz=0.001, losses_db=300)
    d = dict(mission["design"], length_mm=22)
    case = Mission(
        **dict(
            mission,
            design=d,
            radio=r,
            capacity_wh=1,
            force_n=1e9,
            lenses=mission["lenses"][:1],
            exposure=None,
        )
    )
    result = evaluate_mission(case)
    assert len(result["issues"]) == 11
    assert result["optics"]["back_focus_mm"] == 100
    assert result["battery"]["minimum_wh"] < 0
    assert result["battery"]["end_wh"] == 1
    other = Mission(
        **dict(
            mission,
            exposure=dict(mission["exposure"], tml_pct=1.1),
            altitude_km=1000,
            elevation_deg=0,
        )
    )
    assert evaluate_mission(other)["issues"] == ["Exposure limit exceeded"]
    for change in [
        dict(schedule=[dict(minutes=5, transmit_min=8, solar_pct=0, load_w=1)]),
        dict(schedule=mission["schedule"][1:]),
        dict(schedule=mission["schedule"] * 20),
        dict(lenses=[dict(focal_mm=0, gap_before_mm=2)]),
    ]:
        with raises(ValueError):
            Mission(**(mission | change))


def test_archive_and_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "records.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    token = "example" * 6
    monkeypatch.setenv(
        "MECHSPC_REVIEWERS",
        json.dumps({"engineer": sha256(token.encode()).hexdigest()}),
    )
    with TestClient(app) as client:
        path = "/api/missions"
        expected = client.post(path + "/preview", json=mission).json()["result"]
        assert (
            client.post(path, json=mission).status_code
            == client.get(path).status_code
            == 401
        )
        client.headers["Authorization"] = "Bearer " + token
        assert client.get(path + "/absent").status_code == 404
        record = client.post(path, json=mission).json()
        assert record["author"] == "engineer"
        assert client.get(path).json()[0]["id"] == record["id"]
        saved = client.get(path + "/" + record["id"]).json()
        assert (
            saved["result"]
            == expected
            == client.post(path + "/preview", json=saved["mission"]).json()["result"]
        )
        assert token not in str(saved)


def test_contact_span():
    slots = [dict(s, transmit_min=4) for s in mission["schedule"]]
    case = Mission(**dict(mission, schedule=slots))
    assert evaluate_mission(case)["contact"]["span_min"] == 39


def test_scoped_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "restricted.db"))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MECHSPC_MISSION_READERS", raising=False)
    user, reader = "writer" * 6, "reader" * 6
    user_hash = sha256(user.encode()).hexdigest()
    reader_hash = sha256(reader.encode()).hexdigest()
    monkeypatch.setenv("MECHSPC_REVIEWERS", json.dumps({"team": user_hash}))
    with TestClient(app) as client:
        path = "/api/mission-summary"
        client.headers["Authorization"] = "Bearer " + user
        item = client.post("/api/missions", json=mission).json()
        identifier = item["id"]
        key = dict(identifier=identifier)
        assert client.post(path, json=key).status_code == 404
        for invalid in [
            "{",
            "[]",
            "{}",
            json.dumps({identifier: user_hash}),
            json.dumps({identifier: reader_hash, "other": reader_hash}),
        ]:
            monkeypatch.setenv("MECHSPC_MISSION_READERS", invalid)
            assert client.get("/api/missions").status_code == 503
        monkeypatch.setenv(
            "MECHSPC_MISSION_READERS", json.dumps({identifier: reader_hash})
        )
        assert client.post(path, json=key).status_code == 401
        client.headers["Authorization"] = "Bearer " + reader
        assert client.get("/api/missions/" + identifier).status_code == 401
        assert client.post("/api/missions", json=mission).status_code == 401
        assert (
            client.post(
                path, json=dict(identifier="00000000-0000-0000-0000-000000000000")
            ).status_code
            == 401
        )
        data = client.post(path, json=key).json()
        assert set(data) == {
            "identifier",
            "issue_count",
            "adjusted_margin_db",
            "reserve_margin_wh",
            "visibility_min",
        }
        assert data["issue_count"] == 1 and data["identifier"] == identifier
        monkeypatch.delenv("MECHSPC_REVIEWERS")
        client.headers.clear()
        assert client.get("/api/missions").status_code == 503
