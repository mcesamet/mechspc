from itertools import product
from fastapi.testclient import TestClient
from pytest import approx, mark, raises
from pydantic import ValidationError
from main import app
from materials import Specification
from science import Design, compare
from test_science import sourced


def spec(*bands, balance=None, basis="mass"):
    return dict(
        basis=basis,
        bands=[dict(name=n, low=a, high=b) for n, a, b in bands],
        balance=balance,
    )


def test_projection_against_enumeration():
    for limits in product([(0, 80), (10, 40), (40, 80), (10, 10)], repeat=3):
        rows = [(str(i), a, b) for i, (a, b) in enumerate(limits)]
        candidates = [
            x
            for x in product(*(range(a, b + 1, 10) for a, b in limits))
            if sum(x) == 100
        ]
        if candidates:
            bounds = Specification(**spec(*rows)).bounds()
            assert [(b["low"], b["high"]) for b in bounds] == [
                (min(x), max(x)) for x in zip(*candidates)
            ]
        else:
            with raises(ValidationError):
                Specification(**spec(*rows))


def test_atomic_balance_and_units():
    data = sourced()
    stock = data["stocks"][0]
    stock["specification"] = spec(
        ("Mg", 0.8, 1.2), ("Si", 0.4, 0.8), balance="Al", basis="atomic"
    )
    stock["thermal"] = dict(
        conductivity_w_mk=135,
        heat_capacity_j_kgk=1000,
        temperature_c=20,
        reference="Test",
    )
    row = compare(Design(**data))["rows"][0]
    assert row["composition_bounds"][-1] == dict(name="Al", low=98, high=98.8)
    assert row["atomic_pct"] == {}
    assert row["diffusivity_m2_s"] == approx(5e-5)
    stock["thermal"]["heat_capacity_j_kgk"] = 0
    with raises(ValidationError):
        Design(**data)


@mark.parametrize(
    "invalid",
    [
        spec(("A", 9, 8)),
        spec(("A", 0, 2), balance="a"),
        spec(("A", 100, 100), ("B", 1, 2)),
        spec(("A", 0, 20), ("B", 0, 70)),
        spec(("A", 0, 101)),
        spec(("A", 0, 100), basis="volume"),
    ],
)
def test_invalid_intervals(invalid):
    with TestClient(app) as client:
        assert client.post("/api/catalog/bounds", json=invalid).status_code == 422


def test_no_conflicting_assay():
    data = sourced()
    data["stocks"][0].update(
        specification=spec(("A", 0, 100)),
        composition=[dict(name="A", mass_pct=100, molar_g_mol=10)],
    )
    with raises(ValidationError):
        Design(**data)


def test_review_and_staleness(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "evidence.db"))
    data = sourced()
    data["require_review"] = True
    decision = dict(
        author="A", reviewer=" a ", decision="accepted", notes="Compared supplier sheet"
    )
    with TestClient(app) as client:

        def review():
            return client.post(
                "/api/catalog/review",
                json=dict(stock=data["stocks"][0], decision=decision),
            )

        def row():
            return client.post("/api/inspect", json=data).json()["result"]["rows"][0]

        assert row()["missing"] == ["Source review (unreviewed)"]
        assert review().status_code == 422
        decision["reviewer"] = "B"
        data["stocks"][0] = review().json()
        assert row()["missing"] == []
        assert client.post("/api/revisions", json=data).status_code == 201
        data["stocks"][0]["price_usd"] = 11
        assert row()["review_status"] == "stale"
        data["require_review"] = False
        assert row()["missing"] == ["Source review (stale)"]
        decision["decision"] = "disputed"
        data["stocks"][0] = review().json()
        assert row()["missing"] == ["Source review (disputed)"]
        data["stocks"][0]["review"]["decision"] = "accepted"
        assert row()["review_status"] == "stale"
        saved = client.get("/api/revisions").json()[0]
        assert saved["result"]["rows"][0]["review_status"] == "accepted"


def test_preview_rows_and_conflicts():
    with TestClient(app) as client:

        def preview(text, existing=None):
            return client.post(
                "/api/catalog/preview", json=dict(text=text, existing=existing or [])
            ).json()

        header = "name,density_g_cm3,source,price_usd\n"
        data = preview(
            "\ufeff" + header + 'A,2,"Lab, record",\na,3,Q,1\nB,nan,R,2\nC,4,R,0\n'
        )
        assert len(data["errors"]) == 2
        assert "Line 3" in data["errors"][0]
        assert "Line 4" in data["errors"][1]
        assert data["items"][0]["source"] == "Lab, record"
        assert [x["price_usd"] for x in data["items"]] == [None, 0]
        assert preview(header + "A,3,Q,", ["a"])["errors"]
        assert preview(header + "A,3,Q,", list(map(str, range(30))))["errors"]
        for invalid in [
            "name,density,source",
            header + "X,3",
            header + "X,3,,1",
            header + 'X,3,"Q,1',
            header.strip() + ",name",
            header + "X,3,Q,-1",
        ]:
            assert preview(invalid)["errors"]
