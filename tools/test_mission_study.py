import json
from pathlib import Path
import shutil

import pytest

from mission_study import load, search, check_spice, circuit, same

sample = Path(__file__).resolve().parents[1] / "docs/examples/mission.json"


def test_archive(tmp_path):
    m, result = load(sample)
    path = tmp_path / "snapshot.json"
    record = dict(mission=m.model_dump(), result=result)
    path.write_text(json.dumps(record))
    assert load(path) == (m, result)
    for bad in [
        dict(record, result=None),
        dict(record, result=dict(result, link={})),
        dict(record, mission=dict(record["mission"], panel_w=1)),
    ]:
        path.write_text(json.dumps(bad))
        with pytest.raises(ValueError):
            load(path)
    assert same([3.0], [3]) and not same([False], [0])


def test_search():
    m, _ = load(sample)
    report = search(m, 1, 1, 10)
    assert report == search(m, 2, 1, 10)
    assert len(report["candidates"]) == 36
    assert report["feasible"] == 27
    best = report["best"]
    assert best["requested_mb"] == 14.0625 and best["radio_wh"] == 0.4375
    assert best["tx_w"] == 1
    assert search(m, 1, 100, 10)["best"] is None
    with pytest.raises(ValueError):
        search(m, 1, 1, 101)


def test_dc():
    m, result = load(sample)
    netlist, reference = circuit(m, result["link"], 0.1)
    assert m.name not in netlist and reference == 7.9
    for r in [-1, 1000, float("nan")]:
        with pytest.raises(ValueError):
            circuit(m, result["link"], r)
    if shutil.which("ngspice"):
        assert check_spice(m, result["link"], 0.1)["simulated_v"] == pytest.approx(
            reference
        )


def test_station_track():
    from mission_contacts import Station, contacts, observe
    from sgp4.api import Satrec
    from math import radians, sin, cos

    station = Station.model_validate_json(sample.with_name("station.json").read_bytes())
    satellite = Satrec.twoline2rv(station.line1, station.line2)
    err, r, _ = satellite.sgp4(satellite.jdsatepoch, satellite.jdsatepochF)
    assert not err and r[0] == pytest.approx(7022.465293, abs=1e-6)
    # A target directly over the equator at J2000.
    theta = radians(280.46061837)
    equator = station.model_copy(
        update=dict(latitude_deg=0, longitude_deg=0, height_km=0)
    )
    elev, dist, rate = observe(
        equator, 2451545, (7000 * cos(theta), 7000 * sin(theta), 0), (0, 0, 0)
    )
    assert (
        elev == pytest.approx(90)
        and dist == pytest.approx(621.863)
        and rate == pytest.approx(0)
    )
    m, result = load(sample)
    track = contacts(station, m, result)
    assert len(track["windows"]) == 6
    assert track["windows"][0]["span_s"] == 2350
    assert any(w["positive_margin_intervals"] for w in track["windows"])
    with pytest.raises(ValueError):
        Station(**dict(station.model_dump(), line1=station.line1[:-1] + "9"))
    with pytest.raises(ValueError):
        contacts(station.model_copy(update=dict(station="another site")), m, result)
