import csv
from fractions import Fraction
from pathlib import Path
from math import hypot, sqrt

from fastapi.testclient import TestClient
from pytest import approx, mark, raises
from pydantic import ValidationError

from main import app
from science import Design, compare
from studies import inspect_design
from test_science import measured


def profile():
    data = measured()
    stock = data["stocks"][0]
    stock["cte_um_mk"] = None
    stock["provenance"]["expansion"]["standard_uncertainty"] = None
    stock["curve"] = {
        "reference": "Synthetic response",
        "correlation": "independent",
        "points": [
            {
                "temperature_c": t,
                "cte_um_mk": a,
                "cte_u": 1,
                "conductivity_w_mk": k,
                "heat_capacity_j_kgk": cp,
                "conductivity_u": 2,
                "heat_capacity_u": 4,
            }
            for t, a, k, cp in [
                (20, 10, 140, 750),
                (40, 20, 120, 800),
                (60, 10, 100, 850),
            ]
        ],
    }
    return data


def solve(data):
    return compare(Design(**data))["rows"][0]


def test_integrate_and_propagate():
    data = profile()
    row = solve(data)
    assert row["movement_um"] == approx(12)
    # Weights 10,20,10 K. The middle measurement is shared by both segments.
    assert row["movement_u_um"] == approx(0.02 * sqrt(600))
    assert row["peak_um"] == approx(12)
    assert row["mean_cte"] == approx(15)
    thermal = row["curve_result"]
    assert thermal["sensible_j_kg"] == approx(32000)
    assert row["diffusivity_m2_s"] == approx(100 / (2700 * 850))
    assert thermal["diffusivity_u"] == approx(
        row["diffusivity_m2_s"] * hypot(2 / 100, 4 / 850, 0.01 / 2.7)
    )
    data["stocks"][0]["curve"]["correlation"] = "shared"
    data["movement_limit_um"] = 12.6
    correlated = solve(data)
    assert correlated["movement_u_um"] == approx(0.8)
    assert correlated["missing"] == ["Drift margin at 1σ"]


def test_clipped_segments_and_reversal():
    data = profile()
    data.update(start_c=30, delta_k=20)
    row = solve(data)
    assert row["mean_cte"] == approx(17.5)
    assert row["curve_result"]["conductivity_w_mk"] == approx(110)
    assert row["curve_result"]["heat_capacity_j_kgk"] == approx(825)
    assert row["curve_result"]["conductivity_u"] == approx(sqrt(2))
    assert row["movement_u_um"] == approx(hypot(2.5, 15, 2.5) * 0.02)
    data.update(start_c=50, delta_k=-20)
    back = solve(data)
    assert back["movement_um"] == approx(-row["movement_um"])
    assert back["curve_result"]["sensible_j_kg"] == approx(-16000)
    assert back["movement_u_um"] == approx(row["movement_u_um"])


def test_stationary_point_not_hidden_by_cancellation():
    data = profile()
    data["movement_limit_um"] = 3
    data["stocks"][0]["curve"]["points"] = [
        {"temperature_c": 20, "cte_um_mk": 20},
        {"temperature_c": 60, "cte_um_mk": -20},
    ]
    for start, delta in [(20, 40), (60, -40)]:
        data.update(start_c=start, delta_k=delta)
        row = inspect_design(Design(**data))["result"]["rows"][0]
        assert row["movement_um"] == approx(0)
        assert row["peak_um"] == approx(4)
        assert row["curve_result"]["peak_c"] == approx(40)
        assert row["margins"][1] == approx(-1)
        assert row["exceeded"] == ["Drift"]
        assert row["movement_u_um"] is None
        assert row["diffusivity_m2_s"] is None


def test_zero_change_and_unavailable_uncertainty():
    data = profile()
    data.update(start_c=40, delta_k=0)
    points = data["stocks"][0]["curve"]["points"]
    points[2]["cte_u"] = None
    points[2]["heat_capacity_u"] = None
    row = solve(data)
    assert row["mean_cte"] == 20
    assert row["movement_u_um"] == 0
    assert row["curve_result"]["diffusivity_u"] is not None
    data.update(delta_k=10)
    assert solve(data)["movement_u_um"] is None
    assert solve(data)["curve_result"]["diffusivity_u"] is None


@mark.parametrize("start,delta", [(19, 41), (20, 40.01), (60, -41), (61, 0)])
def test_no_extrapolation(start, delta):
    data = profile()
    data.update(start_c=start, delta_k=delta)
    row = solve(data)
    assert row["drift_issue"] == "Outside CTE range"
    assert row["missing"] == ["Drift"]
    for key in [
        "peak_um",
        "movement_um",
        "curve_result",
        "diffusivity_m2_s",
        "movement_u_um",
    ]:
        assert row[key] is None


@mark.parametrize(
    "change",
    [
        {"temperature_c": 20},
        {"temperature_c": 0},
        {"temperature_c": -274},
        {"cte_u": -1},
        {"heat_capacity_j_kgk": None},
        {"conductivity_w_mk": 0},
        {"cte_um_mk": float("nan")},
    ],
)
def test_invalid_points(change):
    data = profile()
    data["stocks"][0]["curve"]["points"][1].update(change)
    with raises(ValidationError):
        Design(**data)


def test_temperature_envelope_and_storage(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "curve.db"))
    data = profile()
    stock = data["stocks"][0]
    points = stock["curve"]["points"]
    points[0]["temperature_c"] = -200
    points[-1]["temperature_c"] = 200
    data.update(start_c=-200, delta_k=400)
    with TestClient(app) as client:
        saved = client.post("/api/materials", json={"stock": stock}).json()["stock"]
        assert saved["curve"] == stock["curve"]
        decision = {
            "author": "Data",
            "reviewer": "Team",
            "decision": "accepted",
            "notes": "Example",
        }
        reviewed = client.post(
            "/api/catalog/review", json={"stock": saved, "decision": decision}
        ).json()
        data["stocks"][0] = reviewed
        assert solve(data)["review_status"] == "accepted"
        studies = client.post(
            "/api/studies",
            json={
                "design": data,
                "parameter": "delta_k",
                "low": 0,
                "high": 500,
                "count": 6,
            },
        ).json()["points"]
        assert studies[4]["movement_um"] == approx(120)
        assert studies[-1]["movement_um"] is None
        assert client.post("/api/revisions", json=data).status_code == 201
        reviewed["curve"]["points"][0]["cte_um_mk"] = 8
        assert solve(data)["review_status"] == "stale"
        assert (
            client.get("/api/revisions").json()[0]["design"]["stocks"][0]["curve"]
            == stock["curve"]
        )


def test_invalid_mixed_properties():
    data = profile()
    data["stocks"][0]["cte_um_mk"] = 20
    with raises(ValidationError):
        Design(**data)


def test_peak_margin_despite_zero_final_drift():
    data = profile()
    data["movement_limit_um"] = 4.5
    data["stocks"][0]["curve"]["points"] = [
        {"temperature_c": 20, "cte_um_mk": 20, "cte_u": 1},
        {"temperature_c": 60, "cte_um_mk": -20, "cte_u": 1},
    ]
    row = solve(data)
    assert row["peak_um"] == approx(4)
    assert row["movement_um"] == approx(0)
    assert row["missing"] == ["Drift margin at 1σ"]


def test_decimal_endpoint_is_in_range():
    data = profile()
    data.update(start_c=0.1, delta_k=0.2)
    for point, t in zip(data["stocks"][0]["curve"]["points"], [0.1, 0.2, 0.3]):
        point["temperature_c"] = t
    assert solve(data)["mean_cte"] == approx(15)


def test_lean_thermal_vectors():
    fixture = Path(__file__).resolve().parents[2] / "verification/thermal.csv"
    with fixture.open() as f:
        rows = list(csv.reader(f))
    assert len(rows) >= 5
    for case in rows:
        a, b, k0, k1, cp0, cp1, rho, u, v, _, cp, k, dt, cte, diff, heat = (
            float(Fraction(x)) for x in case
        )
        data = profile()
        stock = data["stocks"][0]
        stock["density_g_cm3"] = rho
        points = stock["curve"]["points"]
        points.pop(1)
        for point, alpha, conductivity, capacity in zip(
            points, (a, b), (k0, k1), (cp0, cp1), strict=True
        ):
            point.update(cte_um_mk=alpha, conductivity_w_mk=conductivity,
                         heat_capacity_j_kgk=capacity)
        data.update(start_c=20 + 40 * u, delta_k=dt)
        result = solve(data)
        curve = result["curve_result"]
        assert curve["end_c"] == approx(20 + 40 * v, rel=2e-13, abs=0)
        for actual, expected in (
            (curve["end_cte"], cte),
            (curve["conductivity_w_mk"], k),
            (curve["heat_capacity_j_kgk"], cp),
            (result["diffusivity_m2_s"], diff),
            (curve["sensible_j_kg"], heat),
        ):
            assert actual == approx(expected, rel=2e-13, abs=0), case
