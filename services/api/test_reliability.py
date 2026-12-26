"""Exercise failure paths deterministically alongside normal end-to-end tests."""

import builtins
import runpy
from contextlib import contextmanager
from math import nextafter, inf, pi

from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest import mark, raises, approx, fixture

import library
import science
from catalog_import import ImportRequest, preview
from main import app
from science import Design, Stock, compare
from test_science import example
from test_temperature import profile, solve


@fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "audit.db"))
    with TestClient(app) as session:
        yield session


def test_catalog_limits():
    header = "name,density_g_cm3,source"
    assert (
        "Unknown columns"
        in preview(ImportRequest(text=header + ",mass_lb"))["errors"][0]
    )
    assert "data row" in preview(ImportRequest(text=header + "\n\n"))["errors"][0]
    rows = "".join(f"\nA{i},2.7,S" for i in range(31))
    result = preview(ImportRequest(text=header + rows))
    assert len(result["items"]) == 30 and "at most 30" in result["errors"][0]


def test_evidence_and_input_errors(client):
    stock = example()["stocks"][0]
    decision = dict(author="A", reviewer="B", notes="Evidence", decision="accepted")
    assert (
        client.post(
            "/api/catalog/review", json=dict(stock=stock, decision=decision)
        ).status_code
        == 422
    )
    with raises(ValidationError, match="traceable"):
        Stock(
            **stock, review=dict(**decision, snapshot="a" * 64, recorded="2025-01-01")
        )
    assert client.get("/api/materials", params={"q": "a\x00"}).status_code == 422
    assert (
        client.post(
            "/api/materials", json={"stock": dict(stock, name="a\x00")}
        ).status_code
        == 422
    )
    bounds = client.post(
        "/api/catalog/bounds",
        json=dict(basis="mass", bands=[dict(name="Mg", low=1, high=2)], balance="Al"),
    )
    assert bounds.json()[-1] == dict(name="Al", low=98, high=99)


@mark.parametrize("same", [True, False])
def test_competing_commit_after_initial_read(client, monkeypatch, same):
    # Simulate a stale first read. SQLite still performs the real unique insert and reread.
    stock = example()["stocks"][0]
    winner = client.post("/api/materials", json={"stock": stock}).json()
    database = library.database

    @contextmanager
    def stale_read():
        with database() as (conn, param):

            class Connection:
                first = True

                def execute(self, sql, args):
                    if self.first:
                        self.first = False
                        return conn.execute("SELECT 1 WHERE 0")
                    return conn.execute(sql, args)

            yield Connection(), param

    monkeypatch.setattr(library, "database", stale_read)
    if not same:
        stock["price_usd"] += 1
    response = client.post("/api/materials", json={"stock": stock})
    assert response.status_code == (200 if same else 409)
    assert (response.json() if same else response.json()["detail"]["latest"]) == winner


@mark.parametrize("missing", ["mechspc_native", "nested_dependency"])
def test_optional_native_import(monkeypatch, missing):
    real = builtins.__import__

    def unavailable(name, *args, **kwargs):
        if name == "mechspc_native":
            raise ModuleNotFoundError(name=missing)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", unavailable)
    if missing == "mechspc_native":
        module = runpy.run_path(science.__file__)
        assert module["compare"](module["Design"](**example()))["engine"] == "python"
    else:
        with raises(ModuleNotFoundError):
            runpy.run_path(science.__file__)


def test_secondary_peak_and_orphan_uncertainty():
    data = profile()
    points = [
        dict(temperature_c=t, cte_um_mk=a) for t, a in [(20, 100), (40, -100), (60, 10)]
    ]
    data["stocks"][0]["curve"]["points"] = points
    row = solve(data)
    assert row["curve_result"]["peak_c"] == approx(40 + 200 / 11)
    points[0]["conductivity_u"] = 1
    with raises(ValidationError, match="Thermal uncertainty"):
        Design(**data)


def test_earlier_peak_is_retained():
    data = profile()
    data["stocks"][0]["curve"]["points"] = [
        dict(temperature_c=t, cte_um_mk=a)
        for t, a in [(20, 100), (40, -100), (42, 100), (60, 0)]
    ]
    data["delta_k"] = 22
    assert solve(data)["curve_result"]["peak_c"] == approx(30)


def test_thin_wall_and_multiple_failures():
    outer = 1e6
    inner = nextafter(outer, 0)
    result = compare(Design(**example(outer_mm=outer, inner_mm=inner)))
    expected = pi * (outer - inner) * outer * 10
    assert result["volume_mm3"] == approx(expected, rel=1e-14)
    assert solve(example(mass_limit_g=1, movement_limit_um=1, budget_usd=1))[
        "exceeded"
    ] == ["Mass", "Drift", "Cost"]


@mark.parametrize(
    "field",
    [
        "outer_mm",
        "inner_mm",
        "length_mm",
        "delta_k",
        "start_c",
        "mass_limit_g",
        "movement_limit_um",
        "budget_usd",
        "shared_usd",
        "selected",
    ],
)
@mark.parametrize("bad", [float("nan"), inf, -inf, True, "1", None])
def test_bad_design_scalars(field, bad):
    with raises(ValidationError):
        Design(**example(**{field: bad}))


def test_adjacent_indices_and_diffusivity(monkeypatch):
    from fractions import Fraction
    red = 1.5
    d = nextafter(red, inf)
    blue = nextafter(d, inf)
    indices = science.Optics(vendor="Synthetic", n_f=blue, n_d=d, n_c=red)
    expected = float(2000 * (1 / Fraction(red) - 1 / Fraction(blue)))
    stock = example()["stocks"][0]
    stock.update(thermal=dict(conductivity_w_mk=120, heat_capacity_j_kgk=800,
                              temperature_c=20, reference="Synthetic"))
    for engine in (science.native, None):
        monkeypatch.setattr(science, "native", engine)
        assert science.plate(indices, 2)["spread_um"] == approx(expected, abs=0, rel=2e-15)
        assert solve(example(stocks=[stock]))["diffusivity_m2_s"] == approx(1 / 18000)
