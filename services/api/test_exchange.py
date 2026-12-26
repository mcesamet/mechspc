import json
from fastapi.testclient import TestClient
from main import app
from test_science import example, measured


def test_exchange(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path/"preview.db"))
    base = example()
    with TestClient(app) as client:
        def post(kind, value, status=200):
            text = value if isinstance(value,str) else json.dumps(value)
            res = client.post("/api/exchange/preview",json=dict(format=kind,text=text,base=base))
            assert res.status_code == status, res.text
            return res.json()

        imported = measured()
        imported["stocks"][0]["library_origin"] = dict(id="a"*32,version=1)
        imported["stocks"][0]["review"] = dict(author="A", reviewer="B", decision="accepted",
                                                notes="sample", recorded="2025-01-01", snapshot="f"*64)
        project = dict(format="mechspc.project/1",design=imported,result={"fake":True})
        preview = post("project",project)
        assert preview["design"]["stocks"][0]["library_origin"] is None
        assert "result" not in preview and len(preview["warnings"]) == 3
        assert post("project",base)["changed"] == []
        post("project",'{"name":"a","name":"b"}',422)
        post("project",[],422)
        post("project",dict(format="unknown"),422)
        post("project",dict(outer_mm=1),422)
        post("patch",{"changes":{}},422)
        patch = dict(format="mechspc.patch/1",changes=dict(length_mm=5))
        assert post("patch",patch)["changed"] == ["length_mm"]
        post("patch",dict(patch,changes={"diameter":1}),422)
        assert post("patch",dict(patch,changes={"delta_k":0}))["design"]["length_mm"] == 20
        assert post("csv","name,density_g_cm3,source\nD,4,Example")["changed"] == ["stocks"]
        post("csv","bad",422)
        stock = dict(base["stocks"][0],name="Vendor")
        assert post("materials",dict(format="mechspc.materials/1",stocks=[stock]))["changed"] == ["stocks"]
        post("materials",{},422)
        post("materials",[],422)
        post("materials",[base["stocks"][0]],422)
        card = "[General]\nName=Alloy\n[Mechanical]\nDensity=2700 kg/m^3"
        assert post("fcmat",card)["design"]["stocks"][-1]["density_g_cm3"] == 2.7
        post("fcmat",card.replace("kg/m^3","unknown"),422)
        modern = """---
# Synthetic format test
General:
  Name: "Test"
  Author: "Lab"
  License: "Example"
Models:
  LinearElastic:
    PoissonRatio: "0.3"
    Density: "2700 kg/m^3"
  Thermal:
    ThermalExpansionCoefficient: "0.0000236 m/m/K"
"""
        imported = post("fcmat", modern)["design"]["stocks"][-1]
        assert imported["cte_um_mk"] == 23.6 and "Lab" in imported["source"]
        post("fcmat", modern.replace('"Test"', "42"),422)
        post("fcmat", "bad",422)
        post("dxf", "x"*500001,422)
        start = "0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n1\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n"
        circle = "0\nCIRCLE\n8\n0\n10\n1\n20\n0\n40\n"
        end = "0\nENDSEC\n0\nEOF\n"
        one = start + circle + "1\n"
        assert post("dxf",one+end)["design"]["outer_mm"] == 50.8
        assert post("dxf",one+circle+"0.5\n"+end)["design"]["inner_mm"] == 25.4
        for invalid in ["0\nBAD", "", start+end, one+"0\nLINE\n"+end, one+"40\n2\n"+end,
                        one+"210\n1\n"+end, one.replace("70","60")+end]:
            post("dxf",invalid,422)
        assert client.get("/api/revisions").json() == []


def test_runs():
    from math import pi
    import pytest
    from exchange import Exchange, exchange_preview

    base = example()
    stock = base["stocks"][0]["name"]
    def parse(data, fmt="lab", design=base):
        text = data if isinstance(data, str) else json.dumps(data)
        return exchange_preview(Exchange(format=fmt, base=design, text=text))["design"]

    def run(*rows):
        return dict(format="mechspc.lab/1", kind="measurement", stock=stock,
                    source="Bench", samples=list(rows))

    density = dict(quantity="density", unit="kg/m3", value=3000)
    fraction = dict(quantity="mass_fraction", unit="1", value=1, component="Al", molar_g_mol=27)
    temp = dict(quantity="temperature", unit="K", value=293.15)
    cte = dict(quantity="cte", unit="1/K", value=.00001)
    result = parse(run(density, fraction, temp, cte,
                       dict(quantity="conductivity", unit="W/m/K", value=20),
                       dict(quantity="specific_heat", unit="J/kg/K", value=400)))
    item = result["stocks"][0]
    assert item["thermal"]["temperature_c"] == 20 and item["composition"][0]["mass_pct"] == 100
    assert item["density_g_cm3"] == 3 and item["cte_um_mk"] == 10
    traced = measured()
    assert parse(dict(run(density), stock=traced["stocks"][0]["name"]), design=traced)["stocks"][0]["provenance"]["density"] is None
    for bad in (run(temp), run(density,density), run(dict(density,component="H")),
                run(dict(fraction,value=.1)), dict(run(density),stock="other"),run(dict(density,unit="Pa"))):
        with pytest.raises(ValueError):
            parse(bad)
    for field, sample in [(dict(min_c=0,max_c=100,end_cte=2),cte),
                          (dict(specification=dict(basis="mass",bands=[dict(name="Al",low=90,high=100)])),fraction)]:
        with pytest.raises(ValueError, match="Resolve"):
            parse(run(sample),design=example(stocks=[dict(base["stocks"][0],**field)]))
    header = "kind,source,stock,quantity,value,unit,component,molar_g_mol\n"
    row = f"measurement,Bench,{stock},mass_fraction,100,%,Al,27\n"
    assert parse(header+row,"lab_csv")["stocks"][0]["composition"] == item["composition"]
    for bad in ("missing",header+'"', header+row+row.replace("Bench","Other")):
        with pytest.raises(ValueError):
            parse(bad,"lab_csv")
    area = pi*(30**2-24**2)/4e6
    peak = .02/(8*area*20)
    field = dict(model="fixed-ends-1",dolfinx="test",stock=stock,length_m=.02,area_m2=area,
                 conductivity_w_mk=20,heat_w=1,peak_rise_k=peak,analytic_peak_k=peak,meshes=[],
                 rise_k=[peak*i*(64-i)/1024 for i in range(65)])
    assert parse(field,"fenics",result)["delta_k"] == pytest.approx(peak)
    for bad in (dict(field,length_m=1),dict(field,rise_k=[0]*65)):
        with pytest.raises(ValueError):
            parse(bad,"fenics",result)
