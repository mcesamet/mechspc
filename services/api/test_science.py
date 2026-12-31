from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest import approx, raises, mark
from main import app
from science import Design, compare


def example(**overrides):
    data = dict(
        name="Camera spacer",
        outer_mm=30,
        inner_mm=24,
        length_mm=20,
        delta_k=40,
        mass_limit_g=16,
        movement_limit_um=25,
        budget_usd=50,
        shared_usd=24,
        selected=0,
        stocks=[
            dict(
                name=name,
                density_g_cm3=density,
                cte_um_mk=cte,
                price_usd=price,
                source="example",
            )
            for name, density, cte, price in [
                ("A", 2.7, 23, 12),
                ("B", 1.18, 70, 5),
                ("C", 7.9, 17, 9),
            ]
        ],
    )
    return {**data, **overrides}


def test_camera():
    result = compare(Design(**example()))
    assert result["volume_mm3"] == approx(5089.3801, abs=0.0001)
    a, b, c = result["rows"]
    assert [x["mass_g"] for x in (a, b, c)] == approx([13.74, 6.01, 40.21], abs=0.005)
    assert [x["movement_um"] for x in (a, b, c)] == approx([18.4, 56, 13.6])
    assert [x["cost_usd"] for x in (a, b, c)] == [36, 29, 33]
    assert [x["exceeded"] for x in (a, b, c)] == [[], ["Drift"], ["Mass"]]


@mark.parametrize(
    "delta,drift,exceeded",
    [(0, 0, []), (-40, -18.4, []), (-60, -27.6, ["Drift"]), (60, 27.6, ["Drift"])],
)
def test_signed_movement(delta, drift, exceeded):
    row = compare(Design(**example(delta_k=delta, movement_limit_um=18.4)))["rows"][0]
    assert row["movement_um"] == approx(drift)
    assert row["exceeded"] == exceeded


@mark.parametrize(
    "override",
    [
        dict(outer_mm=24),
        dict(inner_mm=31),
        dict(inner_mm=0),
        dict(length_mm=-1),
        dict(length_mm=True),
        dict(delta_k=float("nan")),
        dict(outer_mm=float("inf")),
        dict(shared_usd=-1),
        dict(selected=3),
        dict(length_m=0.02),
    ],
)
def test_invalid(override):
    with raises(ValidationError):
        Design(**example(**override))


def test_missing_properties_are_unknown():
    data = example()
    data["stocks"][0].update(cte_um_mk=None, price_usd=None)
    row = compare(Design(**data))["rows"][0]
    assert row["missing"] == ["Drift", "Cost"]
    assert row["movement_um"] is None and row["cost_usd"] is None


def test_composition():
    data = example()
    mix = [
        dict(name="X", mass_pct=50, molar_g_mol=10),
        dict(name="Y", mass_pct=50, molar_g_mol=20),
    ]
    data["stocks"][0]["composition"] = mix
    row = compare(Design(**data))["rows"][0]
    assert row["atomic_pct"] == approx(dict(X=200 / 3, Y=100 / 3))
    mix[1]["mass_pct"] = 10
    with raises(ValidationError):
        Design(**data)
    mix[1].update(name="x", mass_pct=50)
    with raises(ValidationError):
        Design(**data)


def test_restart(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        assert client.get("/api/health").json()["ready"]
        assert client.post("/api/compare", json=example(inner_mm=35)).status_code == 422
        original = client.post("/api/revisions", json=example()).json()
        assert original["result"] == client.post("/api/compare", json=example()).json()
        latest = client.post("/api/revisions", json=example(selected=2)).json()
    with TestClient(app) as client:
        assert client.get("/api/revisions").json() == [latest, original]


def test_glass_source_is_utf8():
    # The API and isolated MCP interpreter can have different locale defaults.
    from science import CATALOG

    assert CATALOG["N-BK7"]["source"] == "SCHOTT · opticalglass 2.0.3 · SCHOTT.xls · sheet 1, row 30"


def glass_design(**changes):
    from main import catalog

    return Design(
        **(example(shape="window", inner_mm=0, length_mm=2, stocks=catalog()) | changes)
    )


def test_library_reference():
    with TestClient(app) as client:
        records = client.get("/api/catalog").json()
    assert len(records) == 12
    assert len(set(s["name"] for s in records)) == 12
    assert all(s["price_usd"] is None and s["source"] for s in records)
    ohara = next(s for s in records if s["name"] == "S-BSL 7")
    assert ohara["cte_um_mk"] == 7.2
    assert ohara["density_g_cm3"] == 2.52
    reference = records[0]
    reference["price_usd"] = 12
    assert client.post("/api/compare", json=example(stocks=records)).status_code == 200
    reference["density_g_cm3"] = 0.9
    assert client.post("/api/compare", json=example(stocks=records)).status_code == 422


def test_schott_window():
    result = compare(glass_design())
    assert result["volume_mm3"] == approx(1413.71669)
    row = result["rows"][0]
    assert row["missing"] == ["Cost"]
    assert row["mass_g"] == approx(3.54843, abs=0.0001)
    assert row["movement_um"] == approx(0.568)
    optics = row["optical"]
    assert optics["shifts_um"] == approx([686.268, 681.435, 679.275], abs=0.001)
    assert optics["abbe"] == approx(64.12, abs=0.01)
    assert optics["reflectance_pct"] == approx(4.21646, abs=0.00001)
    assert optics["spread_um"] == approx(6.99237, abs=0.00001)
    for row in result["rows"]:
        assert row["optical"]["spread_um"] > 0


@mark.parametrize(
    "start,delta,known",
    [
        (70, -100, True),
        (-30, 100, True),
        (71, -2, False),
        (20, -51, False),
        (20, 51, False),
    ],
)
def test_no_extrapolation(start, delta, known):
    row = compare(glass_design(start_c=start, delta_k=delta))["rows"][0]
    assert (row["movement_um"] is not None) == known
    assert ("Drift" in row["missing"]) != known
    if not known:
        assert row["drift_issue"] == "Outside CTE range"


def test_linear_expansion():
    data = example(start_c=10, delta_k=20)
    data["stocks"][0].update(min_c=0, max_c=100, cte_um_mk=10, end_cte=20)
    row = compare(Design(**data))["rows"][0]
    assert row["mean_cte"] == 12
    assert row["movement_um"] == approx(4.8)
    data.update(start_c=30, delta_k=-20)
    assert compare(Design(**data))["rows"][0]["movement_um"] == approx(-4.8)


@mark.parametrize(
    "changes",
    [
        dict(min_c=25),
        dict(min_c=25, max_c=25),
        dict(end_cte=20),
        dict(min_c=-300, max_c=40),
    ],
)
def test_invalid_thermal_input(changes):
    data = example()
    data["stocks"][0].update(changes)
    with raises(ValidationError):
        Design(**data)


def test_shape_and_temperature():
    with raises(ValidationError):
        Design(**example(shape="window"))
    with raises(ValidationError):
        Design(**example(start_c=0, delta_k=-274))
    rows = compare(Design(**example(shape="window", inner_mm=0)))["rows"]
    assert all("Optics" in row["missing"] for row in rows)


def test_audit_margins_and_exclusions():
    from studies import inspect_design

    d = example(delta_k=-40)
    base = d["stocks"][0]
    d["stocks"].extend(
        [
            dict(base, name="Tie"),
            dict(base, name="Costly", price_usd=13),
            dict(base, name="Incomplete", price_usd=None, density_g_cm3=1),
            dict(base, name="Lighter", price_usd=14, density_g_cm3=2),
        ]
    )
    rows = inspect_design(Design(**d))["result"]["rows"]
    assert rows[0]["margins"] == approx([2.25867, 6.6, 14], abs=0.00001)
    assert rows[1]["margins"][1] == -31
    assert rows[5]["margins"][2] is None
    assert rows[4]["dominated_by"] == [0, 3]
    assert not any(r["dominated_by"] for i, r in enumerate(rows) if i != 4)


@mark.parametrize(
    "parameter,low,high",
    [
        ("delta_k", -80, 80),
        ("length_mm", 10, 40),
        ("outer_mm", 24.1, 35),
        ("start_c", -40, 85),
    ],
)
def test_sweep_consistency(parameter, low, high):
    from studies import Sweep, run_study

    d = Design(**example(selected=1))
    plan = Sweep(design=d, parameter=parameter, low=low, high=high, count=7)
    points = run_study(plan)["points"]
    assert (
        len(points) == 7 and points[0]["value"] == low and points[-1]["value"] == high
    )
    for point in points:
        ref = compare(Design(**example(**{parameter: point["value"]})))["rows"][1]
        assert point["mass_g"] == ref["mass_g"]
        assert point["movement_um"] == ref["movement_um"]
    assert d == Design(**example(selected=1))


def test_bounded_study():
    from studies import Sweep, run_study

    plan = Sweep(design=glass_design(), parameter="delta_k", low=-60, high=60, count=13)
    points = run_study(plan)["points"]
    assert points[0]["movement_um"] is None and points[-1]["movement_um"] is None
    assert points[1]["movement_um"] == approx(-0.71)
    assert points[11]["movement_um"] == approx(0.71)


@mark.parametrize(
    "change",
    [
        dict(count=1),
        dict(count=102),
        dict(count=True),
        dict(parameter="selected"),
        dict(low=70),
        dict(low=-310),
        dict(parameter="outer_mm", low=24),
    ],
)
def test_invalid_studies(change):
    from studies import Sweep

    with raises(ValidationError):
        Sweep(
            **(
                dict(
                    design=Design(**example()),
                    parameter="delta_k",
                    low=-10,
                    high=60,
                    count=10,
                )
                | change
            )
        )


def test_preview_does_not_save(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    with TestClient(app) as client:
        for endpoint in ("inspect", "studies"):
            assert "/api/" + endpoint in client.get("/api/schema").json()["paths"]
        assert (
            client.post("/api/inspect", json=example()).json()["design"]["shape"]
            == "spacer"
        )
        assert (
            client.post(
                "/api/studies",
                json=dict(
                    design=example(), parameter="delta_k", low=-80, high=80, count=33
                ),
            ).status_code
            == 200
        )
        assert client.get("/api/revisions").json() == []


def test_native_parity(monkeypatch):
    import science

    if science.native is None:
        import pytest

        pytest.skip("Requires the compiled PyO3 extension")
    for design in (
        glass_design(),
        glass_design(delta_k=-60),
        Design(**example()),
        Design(**example(delta_k=0)),
    ):
        rust = compare(design)
        with monkeypatch.context() as patch:
            patch.setattr(science, "native", None)
            reference = compare(design)
        assert rust.pop("engine") == "rust"
        assert reference.pop("engine") == "python"
        assert rust["volume_mm3"] == approx(reference["volume_mm3"])
        for row, other in zip(rust["rows"], reference["rows"], strict=True):
            optics = row.pop("optical")
            baseline = other.pop("optical")
            assert row == other
            if baseline:
                assert optics["shifts_um"] == approx(baseline["shifts_um"])
                for field in ("spread_um", "reflectance_pct", "abbe"):
                    assert optics[field] == approx(baseline[field])
            else:
                assert optics is None


def sourced():
    data = example()
    data["stocks"][0]["provenance"] = dict(
        grade="6061", condition="T6", reference="Rev 3, p. 2",
        supplier="Example Mill", lot="AA-1", quote_date="2024-02-29",
    )
    return data


@mark.parametrize("changes", [
    {"grade": " "}, {"condition": ""}, {"reference": ""},
    {"supplier": None}, {"quote_date": "2023-02-29"}, {"quote_date": "2024-2-1"},
])
def test_invalid_record(changes):
    data = sourced()
    data["stocks"][0]["provenance"].update(changes)
    with raises(ValidationError):
        Design(**data)


def test_source_and_price_required():
    for changes in ({"source": " "}, {"price_usd": None}):
        data = sourced()
        data["stocks"][0].update(changes)
        with raises(ValidationError):
            Design(**data)


def test_record_revisions(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "evidence.db"))
    with TestClient(app) as client:
        data = sourced()
        before = client.post("/api/revisions", json=data).json()
        assert before["result"] == compare(Design(**example()))
        data["stocks"][0]["provenance"]["lot"] = "AA-2"
        assert client.post("/api/revisions", json=data).status_code == 201
        history = client.get("/api/revisions").json()
        assert [r["design"]["stocks"][0]["provenance"]["lot"] for r in history] == [
            "AA-2", "AA-1"
        ]


def measured():
    data = sourced()
    evidence = dict(
        citation="Test report, rev 2, p. 4",
        method="Lab measurement",
        conditions="20 to 60 C",
        license="Example use only",
        direction="Axial",
    )
    data["stocks"][0]["provenance"].update(
        density=dict(evidence, standard_uncertainty=0.01),
        expansion=dict(evidence, standard_uncertainty=1.5),
    )
    return data


def test_material_uncertainty_and_screen():
    data = measured()
    data.update(mass_limit_g=13.75, movement_limit_um=19)
    with TestClient(app) as client:
        study = client.post("/api/inspect", json=data).json()
        assert study["design"]["stocks"][0]["provenance"]["density"]["direction"] == "Axial"
        row = study["result"]["rows"][0]
        assert row["mass_u_g"] == approx(0.050893801, abs=1e-8)
        assert row["movement_u_um"] == approx(1.2)
        assert row["missing"] == ["Mass margin at 1σ", "Drift margin at 1σ"]
        assert row["exceeded"] == []
        assert study["result"]["rows"][1]["mass_u_g"] is None
        data["delta_k"] = -40
        assert compare(Design(**data))["rows"][0]["movement_u_um"] == approx(1.2)


def test_uncertainty_outside_interval_and_zero():
    data = measured()
    stock = data["stocks"][0]
    stock.update(min_c=20, max_c=50)
    stock["provenance"]["density"]["standard_uncertainty"] = 0
    row = compare(Design(**data))["rows"][0]
    assert row["movement_u_um"] is None
    assert row["mass_u_g"] == 0
    assert row["missing"] == ["Drift"]


@mark.parametrize("changes", [
    {"license": " "}, {"standard_uncertainty": -1}, {"citation": ""},
    {"standard_uncertainty": float("inf")}, {"method": None}, {"conditions": ""},
])
def test_invalid_measurement(changes):
    data = measured()
    data["stocks"][0]["provenance"]["expansion"].update(changes)
    with raises(ValidationError):
        Design(**data)


@mark.parametrize("changes", [
    {"cte_um_mk": None}, {"end_cte": 24, "min_c": 0, "max_c": 100},
])
def test_invalid_expansion_evidence(changes):
    data = measured()
    data["stocks"][0].update(changes)
    with raises(ValidationError):
        Design(**data)
