import json

from fastapi.testclient import TestClient
from pytest import approx, raises

from evidence import Reading
from exchange import Exchange, exchange_preview, material_card
from main import app
from science import Design, compare
from series import HEADER
from test_contracts import reading
from test_science import example, measured
from test_temperature import profile


def preview(base, kind, value):
    doc = value if isinstance(value, str) else json.dumps(value)
    return exchange_preview(Exchange(base=base, format=kind, text=doc))["design"]


def batch(*items):
    return dict(format="mechspc.evidence/1", stock="A", readings=list(items))


def first(data):
    return compare(Design(**data))["rows"][0]


def test_compare_choose_and_recheck(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("DB_PATH",str(tmp_path/"sources.db"))
    second = dict(reading, source="Bench", value=2.8, unit="g/cm3", uncertainty=.01)
    cte = dict(reading, quantity="cte", value=.000023, unit="1/K", uncertainty=1e-6)
    data = preview(measured(), "evidence",batch(reading,second,cte))
    row = first(data)
    report, expansion = row["source_comparison"]
    assert report["flags"] == ["Uncertainty intervals do not overlap"]
    assert "Review density sources" in row["missing"]
    assert expansion["values"][0]["value"] == 23
    assert data["stocks"][0]["density_g_cm3"] == 2.7
    choice = dict(stock="A",quantity="density",index=1,rationale="Calibrated",snapshot=report["snapshot"])
    for kwargs in (dict(snapshot="0"*64), dict(index=2), dict(index=14),dict(rationale="")):
        with raises(ValueError):
            preview(data,"select_source",choice | kwargs)
    updated = preview(data,"select_source",choice)
    replaced = preview(updated, "lab", dict(format="mechspc.lab/1", kind="measurement",
        stock="A", source="Repeat", samples=[dict(quantity="density", unit="g/cm3", value=2.8)]))
    assert not first(replaced)["source_comparison"][0]["resolved"]
    check = first(updated)
    assert check["source_comparison"][0]["resolved"]
    assert check["mass_u_g"] == approx(.050893801,abs=1e-8)
    assert not updated["stocks"][0]["provenance"]["density"]
    selected = preview(updated,"select_source",dict(choice, quantity="cte",index=2,snapshot=expansion["snapshot"]))
    assert first(selected)["movement_u_um"] == approx(.8)
    changed = preview(updated,"evidence",batch(dict(reading,revision="B",conditions="40 C")))
    assert first(changed)["source_comparison"][0]["flags"] == ["Different conditions","Previous selection is stale"]
    with TestClient(app) as c:
        snapshot = c.post("/api/revisions",json=selected).json()
        assert snapshot["design"]["stocks"][0]["selections"][0]["rationale"] == "Calibrated"
        assert c.get("/api/revisions").json()[0] == snapshot
        assert c.post("/api/materials",json=dict(stock=selected["stocks"][0])).status_code == 201
        assert c.get("/api/materials?q=Bench").json()["items"][0]["stock"]["readings"][1]["value"] == 2.8


def test_limits_and_conditions():
    for bad in (dict(issued="2025-02-29"),dict(unit="Pa"),dict(value=0),dict(uncertainty=1e13)):
        with raises(ValueError):
            Reading(**(reading | bad))
    for doc in (batch(reading,reading),dict(batch(reading),stock="Other")):
        with raises(ValueError):
            preview(example(),"evidence",doc)
    with raises(ValueError):
        preview(profile(),"evidence",batch(dict(reading,quantity="cte",unit="ppm/K")))
    data = preview(example(),"evidence",batch(dict(reading,value=3000),dict(reading,value=3200,revision="B",uncertainty=None)))
    assert first(data)["source_comparison"][0]["flags"] == ["Values differ without uncertainty","Draft differs from sources"]
    data["stocks"][0].update(selections=[dict(quantity="density",index=1,snapshot="a"*64,rationale="Example")]*2)
    with raises(ValueError):
        Design(**data)
    card = material_card('''General:
  Name: "Test"
  License: "Example"
  Tags:
    - "A"
Models:
  Linear Elastic:
    Density: "2700 kg/m^3"
  ElasticArrays:
    Data:
      - [1,2]''')
    assert material_card('General:\n  Name: "PTFE"\nModels:\n  LinearElastic:\n    Density: "2 g/cm^3"').identity.key == "PTFE"
    assert card.readings[0].license == "Example"


def test_series():
    prefix = "A,Lab,A,Internal,DSC,Dry,independent,"
    a = prefix+"293.15,K,0.00001,0.000001,1/K,1.4,.02,W/cm/K,.75,.004,J/g/K"
    b = prefix+"60,degC,10,1,ppm/K,100,2,W/m/K,850,4,J/kg/K"
    csv = "\n".join([HEADER,a,b])
    data = preview(measured(),"series",csv)
    p = data["stocks"][0]["curve"]["points"][0]
    assert p["temperature_c"] == 20 and p["conductivity_w_mk"] == 140
    assert p["heat_capacity_j_kgk"] == 750 and p["heat_capacity_u"] == 4
    assert first(data)["movement_um"] == approx(8)
    with raises(ValueError):
        preview(data,"series",csv)
    simple = "\n".join([HEADER]+[prefix+f"{v},degC,10,,ppm/degC,,,,,," for v in (20,60)])
    assert first(preview(example(),"series",simple))["movement_um"] == approx(8)
    for bad in ("bad", HEADER, csv.replace("K,0.00001","R,0.00001"),
                csv.replace("293.15","abc"),csv.replace("Lab,A","Lab,B",1),
                csv.replace("60,degC","10,degC"),csv+("\n"+b)*100):
        with raises(ValueError):
            preview(example(),"series",bad)


def test_untraced_choice():
    data = preview(example(),"evidence",batch(reading))
    report = first(data)["source_comparison"][0]
    chosen = preview(data,"select_source",dict(stock="A",quantity="density",index=0,
                                               snapshot=report["snapshot"],rationale="Matched"))
    assert first(chosen)["source_comparison"][0]["resolved"]
