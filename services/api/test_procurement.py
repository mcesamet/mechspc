"""Check purchasing, length balance and quote eligibility through shared workflows."""
import json

from fastapi.testclient import TestClient
from pytest import approx, mark, raises

from main import app
from science import Design, compare
from studies import Sweep, inspect_design, run_study
from test_quotes import quoted
from test_science import example
from materials import fingerprint

PACK = dict(bar_length_mm=100, bar_outer_mm=32, bar_inner_mm=0,
            trim_mm=4, kerf_mm=1, minimum_packs=3,
            shipping_usd=5, setup_usd=6, machining_usd=2)


def batch(**changes):
    data = quoted()
    data.update(quantity=7, budget_usd=85)
    data["stocks"][0]["pack"] = dict(PACK, **changes)
    return Design(**data)


def test_batch():
    d = batch()
    a, b, _ = inspect_design(d)["result"]["rows"]
    assert a["quote_status"] == "Valid quote" and not a["exceeded"] and not a["missing"]
    assert a["margins"][2] == 0 and a["cost_usd"] == 85
    assert a["procurement"] == dict(
        parts_per_pack=4, opened_packs=2, purchased_packs=3, unopened_packs=1,
        usable_per_pack_mm=96, cut_loss_mm=15, remnant_mm=45,
        utilization_pct=approx(14.765625), material_usd=36, machining_total_usd=14,
        unit_usd=approx(85/7))
    assert b["missing"] == ["Pack terms required"] and b["cost_usd"] is None
    d.purchase_date = "2024-04-01"
    row = compare(d)["rows"][0]
    assert row["missing"] == ["Quote expired"] and row["cost_usd"] is None
    assert "unit_usd" not in row["procurement"]
    assert fingerprint(d.stocks[0], {}) != fingerprint(batch(kerf_mm=2).stocks[0], {})


@mark.parametrize("kwargs", [dict(trim_mm=100), dict(bar_inner_mm=32), dict(minimum_packs=1.2),
                            dict(shipping_usd=-1), dict(kerf_mm=-1)])
def test_bad_pack(kwargs):
    with raises(ValueError):
        batch(**kwargs)


def test_sweep_and_fit():
    d = batch(minimum_packs=1)
    points = run_study(Sweep(design=d, parameter="length_mm", low=23, high=95, count=3))["points"]
    assert [p["cost_usd"] for p in points] == [73, 133, 133]
    assert points[0]["procurement"]["parts_per_pack"] == 4
    assert points[-1]["procurement"]["remnant_mm"] == 0
    for stock in (batch(bar_inner_mm=25), batch(bar_outer_mm=29), batch(trim_mm=80)):
        row = inspect_design(stock)["result"]["rows"][0]
        assert row["missing"] == [row["procurement"]["issue"]]
        assert row["margins"][2] is None and row["cost_usd"] is None


def test_decimal_boundary_and_supplier_comparison():
    data = example(quantity=3, length_mm=.2, shared_usd=0, budget_usd=.3)
    for item, price in zip(data["stocks"], [.1,.2,.3]):
        item.update(density_g_cm3=2, cte_um_mk=1, price_usd=price,
                    pack=dict(PACK, bar_length_mm=.9, kerf_mm=.1, trim_mm=0,
                              minimum_packs=1, machining_usd=0, shipping_usd=0, setup_usd=0))
    rows = inspect_design(Design(**data))["result"]["rows"]
    assert rows[0]["procurement"]["parts_per_pack"] == 3
    assert [r["dominated_by"] for r in rows] == [[], [0], [0,1]]
    data["stocks"][0]["pack"]["bar_length_mm"] = .8999999999999999
    assert compare(Design(**data))["rows"][0]["procurement"]["parts_per_pack"] == 2


def test_csv_to_revision(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path/"batch.db"))
    text = ("name,density_g_cm3,source,price_usd," + ",".join(PACK)
            + "\nSupplier B,2.7,Catalog,12," + ",".join(map(str, PACK.values())))
    with TestClient(app) as client:
        for bad in (text.replace(",3,5,",",3.5,5,"), text[:-1]):
            assert client.post("/api/catalog/preview", json=dict(text=bad)).json()["errors"]
        preview = client.post("/api/exchange/preview", json=dict(
            base=example(quantity=7), format="csv", text=text)).json()
        design = preview["design"]
        assert design["stocks"][-1]["pack"] == PACK
        snapshot = client.post("/api/revisions", json=design).json()
        assert snapshot["result"]["rows"][-1]["cost_usd"] == 85
        assert client.get("/api/revisions").json()[0] == snapshot
        restored = client.post("/api/exchange/preview", json=dict(
            base=example(), format="project", text=json.dumps(snapshot))).json()
        assert restored["design"] == design


def test_terms_bound_to_review_and_library(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path/"versions.db"))
    with TestClient(app) as client:
        data = batch().model_dump()
        decision = dict(author="A", reviewer="B", decision="accepted", notes="Sample")
        stock = client.post("/api/catalog/review", json=dict(
            stock=data["stocks"][0], decision=decision)).json()
        first = client.post("/api/materials", json=dict(stock=stock)).json()["stock"]
        data["stocks"][0] = first
        assert client.post("/api/compare", json=data).json()["rows"][0]["review_status"] == "accepted"
        first["pack"]["shipping_usd"] = 7
        second = client.post("/api/materials", json=dict(stock=first, expected_version=1)).json()
        assert second["stock"]["library_origin"]["version"] == 2
        row = client.post("/api/compare", json=data).json()["rows"][0]
        assert row["cost_usd"] == 87 and "Source review (stale)" in row["missing"]


def test_cut_plan_against_integer_cut_simulation():
    """Independent millimetre-by-millimetre reference for 1,000 small orders."""
    from random import Random

    rng = Random(2026)
    for _ in range(1000):
        length, trim, kerf = rng.randint(25, 200), rng.randint(0, 10), rng.randint(0, 5)
        required, minimum = rng.randint(1, 100), rng.randint(1, 10)
        piece = rng.randint(1, length - trim - kerf)
        d = batch(bar_length_mm=length, trim_mm=trim, kerf_mm=kerf, minimum_packs=minimum)
        d.quantity, d.length_mm = required, float(piece)
        row = compare(d)["rows"][0]
        plan = row["procurement"]
        opened = left = offcuts = 0
        for _ in range(required):
            if left < piece + kerf:
                offcuts += left
                opened += 1
                left = length - trim
            left -= piece + kerf
        assert plan["opened_packs"] == opened
        assert plan["remnant_mm"] == offcuts + left
        assert plan["cut_loss_mm"] + offcuts + left + required * piece == opened * length
        assert plan["unopened_packs"] == max(0, minimum - opened)
        assert 0 < plan["utilization_pct"] <= 100
        assert row["cost_usd"] == 12 * max(minimum, opened) + 35 + 2 * required
