from math import atan, asin, sin, tan, hypot, sqrt

from fastapi.testclient import TestClient
from pytest import approx, raises

from main import app
from science import compare, Design, CATALOG
from test_contracts import setup, bench, plate
from test_science import glass_design, example
from studies import inspect_design, run_study, Sweep


def test_ray_and_thickness():
    for aperture in (.5, 1.4, 4, 32, 256):
        d = glass_design(camera=dict(setup, f_number=aperture))
        r = compare(d)["rows"][0]
        theta = atan(1/(2*aperture))
        for i, key in enumerate(("n_f","n_d","n_c")):
            line = r["stack"]["lines"][i]
            n = CATALOG["N-BK7"]["optics"][key]
            ref = 4000*(1-tan(asin(sin(theta)/n))/tan(theta))
            assert line["marginal_um"] == approx(ref,abs=1e-9)
            assert line["paraxial_um"] == approx(2*r["optical"]["shifts_um"][i])
            assert line["tolerance_um"] == approx(30*(1-1/n))
        assert r["stack"]["spread_um"] == approx(2*r["optical"]["spread_um"])
    d = glass_design(camera=setup)
    points = run_study(Sweep(design=d, parameter="length_mm", low=1, high=2, count=2))["points"]
    assert points[0]["stack"]["lines"][1]["paraxial_um"] < points[1]["stack"]["lines"][1]["paraxial_um"]
    for invalid in (dict(tolerance_mm=2),dict(additional=[dict(plate,glass="Unknown")]),
                    dict(additional=[dict(plate,tolerance_mm=2)])):
        with raises(ValueError):
            glass_design(camera=setup | invalid)
    with raises(ValueError):
        Design(**example(camera=setup))


def test_readings_and_replay(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setenv("DB_PATH",str(tmp_path/"camera.db"))
    with TestClient(app) as c:
        for d,target in [(Design(**example()),"movement_um"),(glass_design(camera=setup),"focus_d_um")]:
            row = inspect_design(d)["result"]["rows"][0]
            payload = d.model_dump()
            payload["bench"] = dict(bench,stock=d.stocks[0].name,target=target,binding=row["binding"],
                                    readings_um=[10,11,12],scale=2)
            saved = c.post("/api/revisions",json=payload).json()
            r = saved["result"]["rows"][0]["bench"]
            assert r["observed_um"] == 20
            assert r["instrument_u_um"] == approx(hypot(2/sqrt(3),.2))
            expected = row["movement_um"] if target=="movement_um" else row["stack"]["lines"][1]["paraxial_um"]
            assert r["residual_um"] == approx(20-expected)
            assert c.post("/api/compare", json=saved["design"]).json()["rows"][0]["bench"] == r
            assert c.post("/api/compare",json=dict(payload,length_mm=5)).json()["rows"][0]["bench"]["status"] == "stale"
    d=Design(**example())
    report = dict(bench,target="focus_d_um",binding=inspect_design(d)["result"]["rows"][0]["binding"])
    assert compare(Design(**example(bench=report)))["rows"][0]["bench"]["status"] == "prediction unavailable"
