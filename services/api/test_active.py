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
            assert len(value["checks"]) == 4 - len(value["skipped"])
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
                audit.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout=stdout)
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
        assert len(register["equations"]) == 17
        saved = client.post("/api/revisions", json=example()).json()
        trace = saved["result"]["equation_register"]
        assert trace["revision"] == register["revision"]
        assert trace["fields"]["mass_g"] == {"id": "physics.mass", "version": 1}
        assert set(trace["fields"]) == {
            "mass_g", "movement_um", "optical.shifts_um", "diffusivity_m2_s",
            "curve_result.end_cte", "curve_result.sensible_j_kg",
        }
        assert client.get("/api/revisions").json()[0] == saved
