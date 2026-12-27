"""Sample an offline SGP4 station track beginning at the supplied TLE epoch."""

import argparse
from datetime import timedelta
import json
from math import isfinite, asin, cos, degrees, hypot, log10, radians, sin, sqrt
from pathlib import Path
from pydantic import Field, model_validator
from sgp4.api import Satrec
from sgp4.conveniences import sat_epoch_datetime, check_satrec
from sgp4.io import verify_checksum

from mission_study import load
from materials import Record, Label

STEP_S = 10


class Station(Record):
    station: Label
    latitude_deg: float = Field(ge=-90, le=90)
    longitude_deg: float = Field(ge=-180, le=180)
    height_km: float = Field(ge=-0.5, le=10)
    line1: str = Field(pattern=r"^1 [ -~]{66}[0-9]$")
    line2: str = Field(pattern=r"^2 [ -~]{66}[0-9]$")
    hours: int = Field(ge=1, le=48)

    @model_validator(mode="after")
    def lines(self):
        verify_checksum(self.line1, self.line2)
        if self.line1[2:7] != self.line2[2:7]:
            raise ValueError("Mismatched TLE identifiers")
        return self


def observe(station, jd, position, velocity):
    # Approximate TEME rotation using GMST, with UT1 set equal to UTC.
    days = jd - 2451545.0
    t = days / 36525
    theta = radians(
        (
            280.46061837
            + 360.98564736629 * days
            + 0.000387933 * t * t
            - t**3 / 38710000
            + station.longitude_deg
        )
        % 360
    )
    lat = radians(station.latitude_deg)
    e2 = 0.00669437999014
    radius = 6378.137 / sqrt(1 - e2 * sin(lat) ** 2)
    horizontal = (radius + station.height_km) * cos(lat)
    x, y = horizontal * cos(theta), horizontal * sin(theta)
    z = (radius * (1 - e2) + station.height_km) * sin(lat)
    dx, dy, dz = position[0] - x, position[1] - y, position[2] - z
    distance = hypot(dx, dy, dz)
    up = ((dx * cos(theta) + dy * sin(theta)) * cos(lat) + dz * sin(lat)) / distance
    speed = 7.292115e-5
    radial = (
        (velocity[0] + speed * y) * dx
        + (velocity[1] - speed * x) * dy
        + velocity[2] * dz
    ) / distance
    return degrees(asin(max(-1, min(up, 1)))), distance, radial


def contacts(station, mission, result):
    if station.station != mission.station:
        raise ValueError("Select the matching station")
    satellite = Satrec.twoline2rv(station.line1, station.line2)
    check_satrec(satellite)
    epoch = sat_epoch_datetime(satellite)
    windows = []
    usable = None
    start = None
    for sec in range(0, station.hours * 3600 + STEP_S, STEP_S):
        day = satellite.jdsatepoch
        fraction = satellite.jdsatepochF + sec / 86400
        err, pos, vel = satellite.sgp4(day, fraction)
        if err:
            raise ValueError(f"SGP4 error {err} at {sec} seconds")
        elevation, distance, rate = observe(station, day + fraction, pos, vel)
        if not all(map(isfinite, (*pos, *vel, elevation, distance, rate))):
            raise ValueError("Invalid orbit state")
        if elevation < mission.elevation_deg:
            start = None
            usable = None
            continue
        margin = result["contact"]["adjusted_margin_db"] + 20 * log10(
            mission.radio.range_km / distance
        )
        shift = -rate * mission.radio.frequency_mhz * 1e6 / 299792.458
        now = (epoch + timedelta(seconds=sec)).isoformat()
        if start is None:
            start = sec
            window = dict(
                positive_margin_intervals=[],
                first_utc=now,
                peak_deg=elevation,
                min_margin_db=margin,
                max_abs_doppler_hz=abs(shift),
            )
            windows.append(window)
        if margin < 0:
            usable = None
        else:
            if usable is None:
                usable = sec
                window["positive_margin_intervals"].append(dict(first_utc=now))
            window["positive_margin_intervals"][-1].update(
                last_utc=now,
                span_s=sec - usable,
                fits_span=sec - usable >= result["contact"]["span_min"] * 60,
            )
        window.update(
            last_utc=now,
            span_s=sec - start,
            peak_deg=max(window["peak_deg"], elevation),
            min_margin_db=min(window["min_margin_db"], margin),
            max_abs_doppler_hz=max(window["max_abs_doppler_hz"], abs(shift)),
            fits_span=sec - start >= result["contact"]["span_min"] * 60,
        )
    return dict(
        station=station.model_dump(),
        epoch=epoch.isoformat(),
        step_s=STEP_S,
        input_digest=result["input_digest"],
        windows=windows,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mission", type=Path)
    p.add_argument("station", type=Path)
    args = p.parse_args()
    station = Station.model_validate_json(args.station.read_bytes())
    print(json.dumps(contacts(station, *load(args.mission)), indent=2, allow_nan=False))
