"""Dated purchasing scenarios. All dates and prices are illustrative."""

from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest import mark, raises

from main import app
from science import Design, compare
from studies import inspect_design, run_study, Sweep
from test_science import sourced


def quoted(day="2024-03-31"):
    data = sourced()
    data["purchase_date"] = day
    data["stocks"][0]["provenance"]["quote_valid_until"] = "2024-03-31"
    return data


@mark.parametrize(
    "day, status",
    [
        (None, "Purchase date required"),
        ("2024-02-28", "Quote not yet valid"),
        ("2024-02-29", "Valid quote"),
        ("2024-03-15", "Valid quote"),
        ("2024-03-31", "Valid quote"),
        ("2024-04-01", "Quote expired"),
    ],
)
def test_purchase_window(day, status):
    design = Design(**quoted(day))
    row = inspect_design(design)["result"]["rows"][0]
    assert row["quote_status"] == status
    valid = status == "Valid quote"
    assert row["cost_usd"] == (36 if valid else None)
    assert row["margins"][2] == (14 if valid else None)
    assert row["missing"] == ([] if valid else [status])
    study = Sweep(design=design, parameter="length_mm", low=10, high=20, count=3)
    for point in run_study(study)["points"]:
        assert point["quote_status"] == status
        assert point["cost_usd"] == row["cost_usd"]


@mark.parametrize(
    "field,value",
    [
        ("quote_valid_until", "2024-02-28"),
        ("quote_valid_until", "2024-02-30"),
        ("quote_date", None),
        ("purchase_date", "2023-02-29"),
        ("purchase_date", "20240301"),
        ("purchase_date", 0),
    ],
)
def test_invalid_dates(field, value):
    data = quoted()
    target = data if field == "purchase_date" else data["stocks"][0]["provenance"]
    target[field] = value
    with raises(ValidationError):
        Design(**data)


def test_estimates_and_decimal_budget():
    data = sourced()
    data.update(shared_usd=0.1, budget_usd=0.3)
    stock = data["stocks"][0]
    stock["price_usd"] = 0.2
    row = compare(Design(**data))["rows"][0]
    assert row["cost_usd"] == 0.3 and row["exceeded"] == []
    assert row["quote_status"] == "Estimate"
    data["purchase_date"] = "2024-02-29"
    data["stocks"][2]["price_usd"] = None
    a, b, c = compare(Design(**data))["rows"]
    assert [r["quote_status"] for r in (a, b, c)] == [
        "Quote expiry unknown",
        "Quote required",
        "Unpriced",
    ]
    assert all(r["cost_usd"] is None for r in (a, b, c))
    stock["provenance"]["quote_valid_until"] = "2024-02-29"
    stock["price_usd"] = 0
    assert compare(Design(**data))["rows"][0]["cost_usd"] == 0.1


def test_historical_cost_and_review(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path / "quotes.db"))
    with TestClient(app) as c:
        data = quoted()
        decision = dict(author="A", reviewer="B", decision="accepted", notes="Example")
        stock = c.post(
            "/api/catalog/review", json=dict(stock=data["stocks"][0], decision=decision)
        ).json()
        saved = c.post("/api/materials", json={"stock": stock}).json()
        data["stocks"][0] = saved["stock"]
        old = c.post("/api/revisions", json=data).json()
        assert old["result"]["rows"][0]["cost_usd"] == 36
        assert old["result"]["rows"][0]["review_status"] == "accepted"
        stock["provenance"]["quote_valid_until"] = "2024-03-30"
        updated = c.post(
            "/api/materials", json={"stock": stock, "expected_version": 1}
        ).json()
        assert updated["status"] == "stale"
        data["stocks"][0] = updated["stock"]
        assert c.post("/api/compare", json=data).json()["rows"][0]["missing"] == [
            "Quote expired",
            "Source review (stale)",
        ]
        assert c.get("/api/revisions").json() == [old]
