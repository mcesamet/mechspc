"""Synthetic evidence, identity conflicts and operating boundaries."""
import json
from fastapi.testclient import TestClient
from pytest import mark, raises
from main import app
from science import Design, Stock, compare
from polymers import MaterialIdentity, lookup
from studies import Sweep, run_study, inspect_design
from test_science import example, sourced, glass_design
from test_procurement import PACK

LINK = dict(kind="polymer", key="PEEK", formula="C19H12O3")
GRADE = dict(family="PEEK", grade="Trial", basis="measurement", method="DSC",
             reference="Synthetic report", conditions="Conditioned sample", lower_c=-5, upper_c=80,
             min_rh_pct=20, max_rh_pct=65, tg_c=74.1, tg_uncertainty_k=4.1, degradation_c=210)


def trial(**changes):
    data = example(humidity_pct=20, **changes)
    data["stocks"][0].update(identity=LINK, polymer=GRADE)
    return data


@mark.parametrize(("key","formula"), [
    ("7732-18-4","H2O"), ("2099437000-00-0",None), ("7732-18-5","H2O2"), ("11-11-8",None)])
def test_chemical_rejections(key, formula):
    with raises(ValueError):
        MaterialIdentity(kind="chemical",key=key,formula=formula)


def test_exact_links():
    data = example()
    data["stocks"][0]["identity"] = dict(kind="chemical", key="7732-18-5", formula="H2O")
    data["stocks"][1]["identity"] = dict(kind="polymer", key="PE", formula="C2H4")
    data["stocks"][2]["identity"] = dict(kind="polymer", key="HDPE", formula="C2H4")
    a,b,c = compare(Design(**data))["rows"]
    assert a["identity_report"]["name"] == "water"
    assert b["identity_report"]["name"] != c["identity_report"]["name"]
    assert "Polymer grade evidence required" in b["missing"]
    assert len(lookup("polymer")) == 107
    for key in ("C2H4","peek"):
        with raises(ValueError, match="Unknown"):
            MaterialIdentity(kind="polymer", key=key)
    with raises(ValueError, match="Formula"):
        MaterialIdentity(kind="polymer", key="ABS", formula="C3H6")


@mark.parametrize("changes", [
    dict(upper_c=-5), dict(min_rh_pct=66), dict(tg_uncertainty_k=500),
    dict(degradation_c=74), dict(family="PET")])
def test_grade_conflicts(changes):
    with raises(ValueError):
        Stock(**dict(trial()["stocks"][0], polymer=dict(GRADE, **changes)))


def test_grade_and_review():
    data = sourced()
    stock = dict(data["stocks"][0], identity=LINK, polymer=GRADE)
    with raises(ValueError, match="provenance"):
        Stock(**stock)
    with raises(ValueError, match="family"):
        Stock(**dict(stock, identity=None))
    # Prices and pack terms are local inputs even on read-only glass records.
    glass = glass_design().stocks[0].model_dump()
    assert Stock(**dict(glass, pack=PACK)).pack.minimum_packs == 3


def test_screen():
    data = trial()
    def row(**kw):
        return inspect_design(Design(**(data | kw)))["result"]["rows"][0]
    assert row()["identity_report"]["tg_margin_k"] == 10
    assert not row(humidity_pct=65)["missing"]
    assert "Relative humidity required" in row(humidity_pct=None)["missing"]
    assert "Outside grade humidity evidence" in row(humidity_pct=66)["missing"]
    assert "Outside grade temperature evidence" in row(delta_k=-26)["missing"]
    assert not row(delta_k=-25)["missing"]
    assert "Reported degradation onset" in row(delta_k=190)["exceeded"]
    assert row(start_c=70, delta_k=-50)["identity_report"]["tg_margin_k"] == 0
    points = run_study(Sweep(design=Design(**data), parameter="delta_k", low=49, high=51, count=3))["points"]
    assert [p["identity_report"]["tg_margin_k"] for p in points] == [1,0,-1]
    assert not points[0]["missing"] and "Glass transition requires engineering review" in points[1]["missing"]


def test_grade_exchange(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path/"poly.db"))
    data = trial()
    with TestClient(app) as c:
        def preview(stock="A", **changes):
            doc = dict(format="mechspc.polymer/1", stock=stock, evidence=GRADE | changes)
            return c.post("/api/exchange/preview", json=dict(
                base=data, format="polymer", text=json.dumps(doc)))
        for bad in (dict(stock="B"),dict(grade="Different"),dict(family="PET"),dict(price_usd=1)):
            assert preview(**bad).status_code == 422
        assert not c.get("/api/revisions").json()
        proposal = preview(basis="model").json()["design"]
        result = c.post("/api/compare",json=proposal).json()["rows"][0]
        assert "Verify model-extracted grade evidence" in result["missing"]
        data["stocks"][0].pop("polymer")
        validated = preview().json()["design"]
        assert "SHA256" in validated["last_lab_import"]
        saved = c.post("/api/revisions",json=validated).json()
        assert saved["design"]["stocks"][0]["polymer"] == GRADE
        assert c.get("/api/revisions").json()[0] == saved


def test_catalog_and_versioned_search(monkeypatch, tmp_path):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH", str(tmp_path/"library.db"))
    with TestClient(app) as c:
        csv = ("name,density_g_cm3,source,identity_kind,identity_key,identity_formula\n"
               "Demo,1.3,Example,polymer,PEEK,C19H12O3")
        response = c.post("/api/catalog/preview",json=dict(text=csv)).json()
        assert response["items"][0]["identity"] == LINK
        assert c.post("/api/catalog/preview",json=dict(text=csv.replace("C19","C20"))).json()["errors"]
        record = trial()["stocks"][0]
        record["provenance"] = dict(grade="Trial",condition="Conditioned",reference="Report")
        decision = dict(author="A", reviewer="B", decision="accepted", notes="Test")
        approved = c.post("/api/catalog/review",json=dict(stock=record,decision=decision)).json()
        assert c.post("/api/materials",json=dict(stock=approved)).status_code == 201
        for term in ("PEEK","Trial","Synthetic report","C19H12O3"):
            assert c.get("/api/materials",params=dict(q=term)).json()["items"][0]["stock"]["polymer"] == GRADE
        approved["polymer"]["conditions"] = "New test"
        assert compare(Design(**example(stocks=[approved])))["rows"][0]["review_status"] == "stale"
