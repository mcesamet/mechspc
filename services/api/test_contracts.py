"""One explicit sample for each declared API input field, with negative controls."""

import json
from pathlib import Path
from mission import MissionKey, Exposure, Mission, Slot, Lens, Radio
from math import inf, nan, log10

from pydantic import ValidationError
from pytest import mark, raises

from catalog_import import ImportRequest
from library import SaveMaterial
from main import app
from exchange import Exchange
from camera import Bench, Camera, Plate
from evidence import Reading, Selection
from science import SourceLink
from procurement import Pack
from polymers import MaterialIdentity, PolymerEvidence
from audit import RadioInputs, RadioBudget, RadioReport, Revision
from timing import ClockBasis, ClockObservation, TimingReport
from confirmation import Confirmation
from materials import Band, Decision, Review, Specification, Thermal
from science import (
    ProcessStep, Certificate,
    Component,
    Design,
    LibraryOrigin,
    GlassThermal,
    Measurement,
    Optics,
    Provenance,
    Stock,
)
from studies import Sweep
from temperature import Sample, TemperatureCurve
from test_temperature import profile


pack = dict(bar_length_mm=100, bar_outer_mm=32, bar_inner_mm=0, trim_mm=4,
            kerf_mm=1, minimum_packs=3, shipping_usd=5, setup_usd=6, machining_usd=2)
design = dict(
    profile(), quantity=7, humidity_pct=45,
    purchase_date="2024-03-01",
    require_review=False,
    shape="spacer",
    start_c=20,
)
stock = design["stocks"][0]
step = dict(performed="2024-01-01", operation="Age", facility="Mill",
            record="Furnace 1", temperature_c=160, duration_min=120)
certificate = dict(issued="2024-01-02", issuer="Mill", number="C-01", lot="AA-1",
                   property="density", reference="Page 3", sha256="1"*64)
identity = dict(stock["provenance"], quote_valid_until="2024-04-01",
                processes=[step], certificates=[certificate])
decision = dict(author="A", reviewer="B", decision="accepted", notes="Sample")
review = dict(decision, event_id="a"*32, recorded="2024-02-29", snapshot="a" * 64)
band = dict(name="Mg", low=1, high=2)
thermal = dict(
    conductivity_w_mk=120, heat_capacity_j_kgk=800, temperature_c=40, reference="Sample"
)
# One light-second at 1 MHz, 100% efficient, no auxiliary power.
scenario = dict(frequency_mhz=1, range_km=299792.458, radial_kms=0,
                phase_index=2, aperture_m=1, bitrate_kbps=8, rolloff=.25,
                noise_k=300, bandwidth_khz=1, tx_w=6, efficiency_pct=100,
                overhead_w=0, duration_min=60, voltage_v=12, load_ohm=25, line_ohm=50)
budget = dict(wavelength_m=299.792458, medium_wavelength_m=149.896229,
              period_s=1e-6, photon_j=6.62607015e-28, delay_ms=1000, doppler_hz=0,
              far_field_m=2/299.792458, occupied_khz=10,
              noise_dbm=10*log10(4.141947e-15), bus_w=6, energy_wh=6,
              tx_heat_w=0, current_a=.5, data_mb=3.6, vswr=2)
revision = dict(revision="a"*64)
link = dict(application="CAD", document="Part A", revision="A", sha256="c"*64)
design["source_link"] = link
design["last_lab_import"] = "Example"
link_peek = dict(kind="polymer", key="PEEK", formula="C19H12O3")
grade = dict(family="PEEK", grade=identity["grade"], basis="measurement",
             reference="Sample", method="DSC", conditions="Dry", lower_c=0, upper_c=160,
             min_rh_pct=10, max_rh_pct=70, tg_c=143, tg_uncertainty_k=3, degradation_c=400)
reading = dict(quantity="density",value=2700,unit="kg/m3",uncertainty=5,source="Mill",
               revision="A",issued="2025-06-01",method="Scale",conditions="20 C",license="Internal")
selection = dict(quantity="density",index=0,rationale="Example",snapshot="d"*64)
plate = dict(glass="N-BK7",thickness_mm=2,tolerance_mm=.02)
setup = dict(f_number=4,tolerance_mm=.01,additional=[plate])
bench = dict(stock="A", target="movement_um", instrument="Gauge", calibration="Test",
             zero_um=1, scale=1, calibration_u_um=.2, readings_um=[2,3], binding="a"*64)
design.update(camera=None,bench=bench)
mission = json.loads((Path(__file__).resolve().parents[2]/"docs/examples/mission.json").read_text())
clock = dict(method="ptp", reference="rig A", event=None, anchor_us=1000, utc_us=2000,
             rate_ppb=-100, residual_ppb=200, uncertainty_us=10, valid_for_us=20000)
observation = dict(t_us=10000, age_ms=5, lower_us=10987, upper_us=11011, sync=clock,
                   offset_us=None, uncertainty_us=None)
timing = dict(channels=[observation, dict(t_us=10500, offset_us=10, uncertainty_us=40,
                                          lower_us=10470, upper_us=10550, age_ms=0)],
              expected_channels=2, tolerance_us=1000, bound_us=541, capture_sha256="b"*64)
samples = {
    ClockBasis: clock,
    ClockObservation: observation,
    TimingReport: timing,
    Confirmation: dict(subject=timing, evidence_id="b"*64, previous=0, decision="approve", reason="Checked"),
    MissionKey: dict(identifier="12345678-1234-1234-1234-123456789abc"),
    Mission: mission,
    Slot: mission["schedule"][0],
    Radio: mission["radio"],
    Exposure: mission["exposure"],
    Lens: mission["lenses"][0],
    Plate: plate,
    Camera: setup,
    Bench: bench,
    Reading: reading,
    Selection: selection,
    MaterialIdentity: link_peek,
    PolymerEvidence: grade,
    Pack: pack,
    SourceLink: link,
    Exchange: dict(base=design, format="project", text="{}"),
    RadioInputs: scenario,
    RadioBudget: budget,
    Revision: revision,
    RadioReport: dict(solver="free-space-3", equation_register=revision, scenario=scenario, budget=budget),
    Band: band,
    Component: dict(name="Al", mass_pct=100, molar_g_mol=26.98),
    Decision: decision,
    Design: design,
    ImportRequest: dict(text="name,density_g_cm3,source\nA,2.7,Sample", existing=["B"]),
    LibraryOrigin: dict(id="b" * 32, version=1),
    Measurement: identity["density"],
    Optics: dict(vendor="Lab", n_f=1.52, n_d=1.51, n_c=1.50),
    ProcessStep: step,
    Certificate: certificate,
    Provenance: identity,
    Review: review,
    Sample: stock["curve"]["points"][0],
    SaveMaterial: dict(stock=stock, expected_version=0),
    Specification: dict(basis="mass", bands=[band], balance="Al"),
    Stock: dict(
        stock, readings=[reading], selections=[selection], pack=pack, identity=link_peek, polymer=grade,
        library_origin=dict(id="b" * 32, version=1),
        review=review,
        specification=dict(basis="mass", bands=[band], balance="Al"),
        composition=[],
        min_c=None,
        max_c=None,
        end_cte=None,
        optics=None,
        thermal=None,
    ),
    Sweep: dict(design=design, parameter="length_mm", low=10, high=20, count=3),
    TemperatureCurve: stock["curve"],
    Thermal: thermal,
    GlassThermal: dict(thermal, glass="N-BK7", basis="example"),
}


def test_contract_inventory():
    schemas = set(app.openapi()["components"]["schemas"])
    # FastAPI combines stock and decision in one wrapper. Each is checked below.
    generated = {
        "Body_record_review_api_catalog_review_post",
        "HTTPValidationError",
        "ValidationError",
    }
    assert schemas - generated == {model.__name__ for model in samples}
    for model, data in samples.items():
        assert set(model.model_fields) == set(data), model.__name__
        value = model.model_validate(data)
        assert model.model_validate_json(value.model_dump_json()) == value


@mark.parametrize(
    "model,field",
    [(model, field) for model, data in samples.items() for field in data],
    ids=[f"{model.__name__}.{key}" for model, data in samples.items() for key in data],
)
def test_request_field(model, field):
    original = samples[model]
    missing = original.copy()
    missing.pop(field)
    if model.model_fields[field].is_required():
        with raises(ValidationError) as error:
            model.model_validate(missing)
        assert any(
            e["loc"] == (field,) and e["type"] == "missing"
            for e in error.value.errors()
        )
    for bad in (False if field != "require_review" else "false", nan, inf, -inf):
        with raises(ValidationError) as error:
            model.model_validate(dict(original, **{field: bad}))
        assert any(e["loc"][0:1] == (field,) for e in error.value.errors())
