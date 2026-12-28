"""Real compiled timing checks plus failure, authorization and invalidation controls."""

from contextlib import contextmanager
from copy import deepcopy
from fractions import Fraction
import hashlib
import json
from math import floor, ceil
from random import Random
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

import audit
import confirmation
from equations import REGISTER
from main import app
from test_contracts import timing, clock, observation, scenario, budget
from test_science import example
from test_temperature import profile


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MECHSPC_REVIEWERS", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "checks.db"))
    with TestClient(app) as session:
        yield session


def test_timing_lean_exact_and_disagreement(client, monkeypatch):
    def check(data):
        return client.post("/api/verify-timing", json=data)

    ok = check(timing).json()
    assert ok["lean_version"] == "4.37.1"
    assert ok["status"] == "agree" and ok["relative_tolerance"] == 0
    assert [c["reference"] for c in ok["checks"]] == [541, 1, 10987, 11011, 10470, 10550]
    changed = deepcopy(timing)
    changed["channels"][0]["lower_us"] += 1
    changed["bound_us"] = 1200
    result = check(changed).json()
    assert result["status"] == "mismatch"
    assert [c["quantity"] for c in result["checks"] if not c["agrees"]] == [
        "bound_us", "within_tolerance", "channel_1_lower_us",
    ]
    assert check(dict(timing, expected_channels=3)).status_code == 422
    for change in [
        {"age_ms": 2001}, {"uncertainty_us": 0}, {"sync": None},
        {"lower_us": 12000}, {"t_us": 500}, {"t_us": 22000},
        {"sync": dict(clock, method="trigger")}, {"sync": dict(clock, event="invalid")},
        {"sync": dict(clock, method="trigger", event="edge-1")},
        {"sync": dict(clock, utc_us=2**53-1)},
        {"sync": dict(clock, rate_ppb=1_000_001)},
    ]:
        invalid = deepcopy(timing)
        invalid["channels"][0].update(change)
        assert check(invalid).status_code == 422, change
    trigger = dict(observation, sync=dict(clock, method="trigger", event="edge-1"))
    pair = dict(timing, channels=[trigger, trigger], bound_us=24)
    assert check(pair).json()["status"] == "agree"
    for version, value in [("4.37.0", "1/1"), ("4.37.1", "1/2")]:
        monkeypatch.setattr(audit.subprocess, "run",
                            lambda *a, **kw: SimpleNamespace(stdout=version + "\n" + (value + "\n") * 6))
        assert check(timing).status_code == 503


def test_timing_fraction_reference(client):
    # Compute the two extreme instants as fractions independently of the integer rounding in Lean.
    rand = Random(41)
    for _ in range(12):
        channels = []
        for _ in range(64):
            t = rand.randrange(86_400_000_001)
            rate = rand.randint(-1_000_000, 1_000_000)
            residual = rand.randrange(1_000_001)
            base = 1_800_000_000_000_000
            error = rand.randrange(500)
            exact = base + t + Fraction(rate*t, 10**9)
            total = error + Fraction(residual*t, 10**9)
            center = floor(exact)
            radius = ceil(max(center - (exact - total), exact + total - center))
            basis = dict(clock, method="ntp", anchor_us=0, utc_us=base, rate_ppb=rate,
                         uncertainty_us=error, residual_ppb=residual, valid_for_us=86_400_000_000)
            channels.append(dict(observation, sync=basis, t_us=t,
                                 lower_us=center-radius, upper_us=center+radius))
        span = max(c["upper_us"] for c in channels) - min(c["lower_us"] for c in channels)
        data = dict(timing, channels=channels, expected_channels=64, bound_us=span, tolerance_us=span)
        checked = client.post("/api/verify-timing", json=data)
        assert checked.status_code == 200, checked.text
        assert checked.json()["status"] == "agree"


def test_confirmations_are_bound_to_checks(client, monkeypatch):
    subject = deepcopy(timing)
    route = "/api/calculation-reviews"
    token = "fixture-" * 6
    auth = {"Authorization": "Bearer " + token}
    identity = client.post("/api/verify-timing", json=subject).json()["evidence_id"]
    record = dict(subject=subject, evidence_id=identity, previous=0, decision="approve", reason="Arithmetic only")

    def post(**changes):
        return client.post(route, json=dict(record, **changes), headers=auth)

    def read():
        return client.get(route + "/" + identity).json()

    assert read() == {"events": [], "enabled": False}
    assert client.post(route, json=record).status_code == 403
    monkeypatch.setenv("MECHSPC_REVIEWERS", json.dumps({"Reviewer1": hashlib.sha256(token.encode()).hexdigest()}))
    assert client.post(route, json=record).status_code == 401
    assert post(decision="withdraw").status_code == 409
    assert post().status_code == 201
    event = read()["events"][0]
    assert event["decision"] == "approve" and "reviewer" not in event and "reason" not in event
    private = client.get(route + "/" + identity, headers=auth).json()["events"][0]
    assert private["reviewer"] == "Reviewer1" and private["reason"] == "Arithmetic only"
    assert client.get(route + "/" + identity, headers={"Authorization": "Bearer bad"}).status_code == 401
    assert post().status_code == 409
    assert post(previous=1).status_code == 409
    assert post(subject=dict(subject, capture_sha256="0"*64)).status_code == 409
    assert post(decision="withdraw", previous=1).status_code == 201
    assert [e["decision"] for e in read()["events"]] == ["withdraw", "approve"]

    for data, path, code in [
        (dict(subject, bound_us=0), "verify-timing", 409),
        (dict(subject, tolerance_us=540), "verify-timing", 409),
        (example(), "verify", 409),  # Missing thermal data.
        (profile(), "verify", 201),
        (dict(solver="free-space-3", scenario=scenario, budget=budget,
              equation_register=dict(revision=REGISTER["revision"])), "verify-radio", 201),
    ]:
        result = client.post("/api/" + path, json=data).json()
        assert post(subject=data, evidence_id=result["evidence_id"]).status_code == code
    monkeypatch.setattr(audit, "BINARY", audit.BINARY.parent / "missing")
    assert post(previous=2).status_code == 503


def test_no_lost_decision(client, monkeypatch):
    data = client.post("/api/verify-timing", json=timing).json()
    record = dict(subject=timing, evidence_id=data["evidence_id"], previous=0,
                  decision="approve", reason="Review")
    monkeypatch.setattr(confirmation, "authenticate", lambda _: "Reviewer1")
    database = confirmation.database

    @contextmanager
    def competing_writer():
        with database() as (db, param):
            class Session:
                def execute(self, sql, args):
                    if sql.startswith("INSERT"):
                        db.execute(sql, args)
                    return db.execute(sql, args)
            yield Session(), param

    monkeypatch.setattr(confirmation, "database", competing_writer)
    assert client.post("/api/calculation-reviews", json=record).status_code == 409


def test_context_edits_invalidate_radio_reviews(client):
    body = dict(solver="free-space-3", scenario=dict(scenario, tx_dbi=3, channel_khz=None),
                budget=dict(budget, margin_db=-12, bandwidth_ok=True),
                equation_register=dict(revision=REGISTER["revision"]))

    def check():
        reply = client.post("/api/verify-radio", json=body)
        assert reply.status_code == 200
        value = reply.json()
        assert value["status"] == "agree" and len(value["checks"]) == 15
        return value["evidence_id"]

    first = check()
    body["scenario"]["tx_dbi"] += 1
    second = check()
    body["budget"]["margin_db"] += 1
    assert len({first, second, check()}) == 3


def test_timing_replay_refuses_edited_report(client, tmp_path):
    from pathlib import Path
    import subprocess
    import sys

    report = client.post("/api/verify-timing", json=timing).json()
    original = dict(input=deepcopy(timing), verification=report)
    path = tmp_path / "timing.json"
    command = [sys.executable, str(Path(__file__).resolve().parents[2] / "tools/replay.py"), str(path)]
    for code in [0, 1]:
        path.write_text(json.dumps(original))
        replay = subprocess.run(command, capture_output=True)
        assert replay.returncode == code, replay.stderr
        result = json.loads(replay.stdout)
        assert result["same_evidence"] == (code == 0)
        assert result["scope"] == "submitted timing intervals"
        original["input"]["capture_sha256"] = "f" * 64


def test_catalog_supplement_is_separate_and_bound_to_the_review(client, monkeypatch):
    catalog = client.get("/api/catalog").json()
    glass = catalog[0]
    thermal = dict(conductivity_w_mk=1, heat_capacity_j_kgk=800, temperature_c=20,
                   reference="Synthetic arithmetic fixture")
    supplement = dict(thermal, glass=glass["name"], basis="example")
    case = example(shape="window", inner_mm=0, length_mm=2, stocks=[dict(glass, thermal=supplement)])

    def verify(stock):
        return client.post("/api/verify", json=dict(case, stocks=[stock]))

    partial = verify(glass).json()
    assert partial["status"] == "partial" and partial["skipped"] == ["diffusivity_m2_s"]
    complete = verify(case["stocks"][0]).json()
    assert complete["status"] == "agree" and len(complete["checks"]) == 8
    result = client.post("/api/compare", json=case).json()["rows"][0]
    assert result["evidence_profile"]["thermal"]["basis"] == "supplemental example"
    assert result["diffusivity_m2_s"] == pytest.approx(1 / (2510 * 800), rel=1e-13, abs=0)
    assert result["missing"] == ["Cost"]
    assert client.get("/api/catalog").json() == catalog
    for invalid in [
        dict(glass, thermal=thermal),
        dict(glass, thermal=dict(supplement, glass=catalog[1]["name"])),
        dict(glass, thermal=dict(supplement, basis="approved")),
        dict(glass, thermal=dict(supplement, reference=" ")),
        dict(glass, thermal=supplement, density_g_cm3=3),
        dict(glass, thermal=supplement, optics=dict(glass["optics"], n_d=1.519)),
        dict(glass, thermal=supplement, source="Reassigned"),
        dict(example()["stocks"][0], thermal=supplement),
    ]:
        assert verify(invalid).status_code == 422

    token = "glass-fixture-" * 4
    auth = {"Authorization": "Bearer " + token}
    monkeypatch.setenv("MECHSPC_REVIEWERS", json.dumps({"Reviewer1": hashlib.sha256(token.encode()).hexdigest()}))
    route = "/api/calculation-reviews"
    record = dict(subject=case, evidence_id=complete["evidence_id"], previous=0,
                  decision="approve", reason="Test arithmetic only")
    assert client.post(route, json=record, headers=auth).status_code == 201
    for change in [dict(reference="Another source"), dict(basis="design"), dict(temperature_c=40)]:
        changed = dict(glass, thermal=dict(supplement, **change))
        fresh = verify(changed).json()
        assert fresh["checks"] == complete["checks"]
        assert fresh["evidence_id"] != complete["evidence_id"]
        assert client.get(route + "/" + fresh["evidence_id"]).json()["events"] == []
        assert client.post(route, json=dict(record, subject=dict(case, stocks=[changed])), headers=auth).status_code == 409
    assert client.post(route, json=dict(record, previous=1, decision="withdraw"), headers=auth).status_code == 201


def test_glass_thermal_lab_preview_preserves_source_and_grade(client):
    glass = client.get("/api/catalog").json()[0]
    base = example(shape="window", inner_mm=0, length_mm=2, stocks=[glass])
    lab = dict(format="mechspc.lab/1", kind="simulation", source="Synthetic lab run",
               stock=glass["name"], samples=[
                   dict(quantity="conductivity", value=1, unit="W/m/K"),
                   dict(quantity="specific_heat", value=800, unit="J/kg/K"),
                   dict(quantity="temperature", value=293.15, unit="K"),
               ])
    preview = client.post("/api/exchange/preview", json=dict(format="lab", base=base, text=json.dumps(lab)))
    assert preview.status_code == 200, preview.text
    response = preview.json()
    assert any("glass catalog" in warning for warning in response["warnings"])
    result = response["design"]["stocks"][0]
    assert result["thermal"] == dict(glass=glass["name"], basis="simulation", reference=lab["source"],
                                     conductivity_w_mk=1, heat_capacity_j_kgk=800, temperature_c=20)
    assert dict(result, thermal=None) == glass
    assert client.post("/api/verify", json=response["design"]).json()["status"] == "agree"
