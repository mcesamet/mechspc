"""Integration checks against a compiled Lean binary and the bundled data."""

import math
import subprocess
from types import SimpleNamespace
from fastapi.testclient import TestClient
import audit
from identities import index
from main import app
from science import Design
from test_science import example, glass_design
from test_temperature import profile


def test_actual_lean_checks():
    with TestClient(app) as client:
        for data in [
            example(),
            example(delta_k=-40),
            glass_design().model_dump(),
            profile(),
        ]:
            r = client.post("/api/verify", json=data)
            assert r.status_code == 200, r.text
            value = r.json()
            assert all(c["agrees"] for c in value["checks"])
            assert len(value["checks"]) == (8 if data.get("shape") == "window" else 4) - len(value["skipped"])
        assert value["status"] == "agree"
        assert client.post("/api/verify", json=example(outer_mm=1)).status_code == 422
    result = audit.verify(Design(**example(delta_k=-40)))
    assert result["checks"][2]["exact"] == "-92/5"
    assert result["status"] == "partial"
    stock = example()["stocks"][0]
    stock.update(
        cte_um_mk=None,
        thermal=dict(
            conductivity_w_mk=120,
            heat_capacity_j_kgk=800,
            temperature_c=20,
            reference="Example",
        ),
    )
    result = audit.verify(Design(**example(stocks=[stock])))
    assert result["skipped"] == ["movement_um"]
    assert result["checks"][-1]["exact"] == "1/18000"
    assert subprocess.run([str(audit.BINARY), "1/0"]).returncode == 2


def test_lean_never_silently_passes(monkeypatch):
    with TestClient(app) as client:
        for stdout in ["1/1\n" * 4, "", "1/0\n" * 4]:
            monkeypatch.setattr(
                audit.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout="4.37.1\n" + stdout)
            )
            result = client.post("/api/verify", json=example())
            if stdout.startswith("1/1"):
                assert result.json()["status"] == "mismatch"
            else:
                assert result.status_code == 503


def test_all_identities():
    groups = index()
    assert len(groups["chemical"]) == 74174
    assert len({r["cas"] for _, r in groups["chemical"]}) == 74174
    for _, r in groups["chemical"]:
        assert (
            r["name"] and r["cas"] and r["formula"] and 0 < r["molar_g_mol"] < math.inf
        )
    assert len({r["code"] for _, r in groups["polymer"]}) == 107
    assert len(groups["mixture"]) == 90
    for _, r in groups["mixture"]:
        for key in ("mass", "mole"):
            assert all(0 <= c[key] <= 1 for c in r["parts"])
            assert math.isclose(sum(c[key] for c in r["parts"]), 1, abs_tol=1e-4)


def test_search():
    with TestClient(app) as c:

        def search(**args):
            return c.get("/api/identities", params=args)

        assert (
            search(kind="chemical", q="7732-18-5").json()["items"][0]["formula"]
            == "H2O"
        )
        assert (
            search(kind="polymer", q="peek").json()["items"][0]["formula"] == "C19H12O3"
        )
        assert (
            search(kind="polymer", q="ether ether").json()["items"][0]["code"] == "PEEK"
        )
        assert search(kind="mixture", q="argON").json()["items"][0]["name"] == "Air"
        assert (
            search(kind="polymer", limit=1, offset=1).json()["items"][0]["code"]
            == "HDPE"
        )
        for args in [
            dict(kind="bad"),
            dict(kind="polymer", limit=26),
            dict(kind="chemical", q="x" * 101),
            dict(kind="mixture", offset=-1),
        ]:
            assert search(**args).status_code == 422


def test_equation_trace_survives_save():
    with TestClient(app) as client:
        register = client.get("/api/equations").json()
        assert len(register["equations"]) == 19
        saved = client.post("/api/revisions", json=example()).json()
        trace = saved["result"]["equation_register"]
        assert trace["revision"] == register["revision"]
        assert trace["fields"]["mass_g"] == {"id": "physics.mass", "version": 1}
        assert set(trace["fields"]) == {
            "mass_g", "movement_um", "optical.shifts_um", "optical.spread_um", "diffusivity_m2_s",
            "curve_result.end_cte", "curve_result.sensible_j_kg",
        }
        assert client.get("/api/revisions").json()[0] == saved


def test_binary_diameters_and_optical_checks():
    outer = 1e6
    result = audit.verify(Design(**example(outer_mm=outer, inner_mm=math.nextafter(outer, 0))))
    assert result["checks"][0]["agrees"]
    assert result["checks"][1]["agrees"]
    for selected in range(12):
        design = glass_design(selected=selected)
        result = audit.verify(design)
        assert [c["quantity"] for c in result["checks"][-4:]] == [
            "focus_F_um", "focus_d_um", "focus_C_um", "spread_um"
        ]
        assert all(c["agrees"] for c in result["checks"])
    changed = audit.compare(design)
    changed["rows"][selected]["optical"]["spread_um"] += 1
    assert audit.check_result(design, changed)["status"] == "mismatch"


def test_snapshot_evidence_and_unavailable_checker(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "evidence.db"))
    with TestClient(app) as client:
        saved = client.post("/api/revisions", json=example()).json()
        audit_data = saved["verification"]
        assert audit_data["status"] == "partial"
        assert len(audit_data["checker_sha256"]) == 64
        assert audit_data["register_revision"] == saved["result"]["equation_register"]["revision"]
        replay = subprocess.check_output([str(audit.BINARY), *audit_data["checker_arguments"]], text=True)
        assert replay.splitlines()[2] == "92/5"
        monkeypatch.setattr(audit, "BINARY", tmp_path / "unavailable")
        unavailable = client.post("/api/revisions", json=example()).json()
        assert unavailable["verification"] == {"status": "unavailable"}
        assert client.get("/api/revisions").json() == [unavailable, saved]
        def fail(*args):
            raise audit.HTTPException(422, "invalid")
        monkeypatch.setattr("main.check_result", fail)
        assert client.post("/api/revisions", json=example()).status_code == 422


def test_replay_preserves_original(tmp_path):
    import json
    from pathlib import Path
    import sys

    command = [sys.executable, str(Path(__file__).resolve().parents[2] / "tools/replay.py")]
    path = tmp_path / "revision.json"
    with TestClient(app) as client:
        original = client.post("/api/revisions", json=example()).json()
    for state in ("current", "stale", "unknown"):
        if state == "stale":
            original["result"]["equation_register"]["revision"] = "older"
            original["result"]["rows"][0]["mass_g"] = 0
            original["verification"]["checker_arguments"] = ["ignored"]
        if state == "unknown":
            del original["result"]["equation_register"]
            del original["verification"]
        text = json.dumps(original)
        path.write_text(text)
        run = subprocess.run([*command, str(path)], capture_output=True, text=True)
        assert run.returncode == (0 if state == "current" else 1), run.stderr
        answer = json.loads(run.stdout)
        assert answer["register"] == state
        assert answer["verification"]["checks"][0]["agrees"]
        assert ("rows" in answer["changed_result_fields"]) == (state != "current")
        assert path.read_text() == text


def test_radio_reference_and_discrepancies(tmp_path):
    import json
    from pathlib import Path
    import sys
    from equations import REGISTER

    from test_contracts import samples
    scenario = samples[audit.RadioInputs].copy()
    budget = samples[audit.RadioBudget].copy()
    report = dict(solver="free-space-3", scenario=scenario, budget=budget,
                  equation_register=dict(revision=REGISTER["revision"]))
    path = tmp_path / "report.json"
    command = [sys.executable, str(Path(__file__).resolve().parents[2] / "tools/replay.py"), str(path)]
    with TestClient(app) as client:
        def post():
            return client.post("/api/verify-radio", json=report)
        response = post()
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["status"] == "agree" and len(data["checks"]) == 15, data
        for code in [0, 1]:
            path.write_text(json.dumps(dict(input=report, verification=data)))
            assert subprocess.run(command, capture_output=True).returncode == code
            budget.update(tx_heat_w=1e-25, data_mb=36, doppler_hz=-1)
        checks = post().json()["checks"]
        assert {c["quantity"] for c in checks if not c["agrees"]} == {
            "tx_heat_w", "data_mb", "doppler_hz"}
        scenario["voltage_v"] = 0
        assert post().status_code == 422
        scenario["voltage_v"] = 12
        report["equation_register"]["revision"] = "old"
        assert post().status_code == 409
        assert subprocess.run([str(audit.BINARY), "radio", "1/1"]).returncode == 2
