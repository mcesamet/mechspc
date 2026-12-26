"""Regenerate independent reference values with mpmath 1.3.0 at 100 digits."""
from pathlib import Path
import sys
import mpmath as mp

mp.mp.dps = 100
M = mp.mpf
root = Path(__file__).resolve().parents[1]
# Inputs are rounded once to the same binary64 values accepted by Scenario.
def reference(frequency, distance, load, power, losses, temperature, bandwidth, rate):
    f = frequency * 10**6
    r = distance * 1000
    transfer = 4 * load * 50 / (load + 50)**2
    path = (4 * mp.pi * r * f / 299792458)**2
    received = power * transfer / (path * mp.power(10, losses / 10))
    spectral = M("1.380649e-23") * temperature
    snr = received / (spectral * bandwidth * 1000)
    eb = received / (spectral * rate * 1000)
    return (
        -10 * mp.log10(transfer),
        10 * mp.log10(path),
        10 * mp.log10(received * 1000),
        bandwidth * mp.log1p(snr) / mp.log(2),
        mp.erfc(mp.sqrt(eb)) / 2,
    )


def generate():
    rows = []
    for inputs in [
        (1, .001, 50, 1e5, 0, .1, .001, .001),
        (100000, 1e9, 1e6, 1e-6, 300, 1e6, 1e7, 1e7),
        (2200, 1200, 50.0000001, 2, 0, 290, 500, 250),
        (1000, 1, .01, 1, 0, 290, 1000, 100),
        (1000, 1, 150, 1, 30, 290, 1000, 100),
        (1000, 1, 149.999999, 1, 40, 290, 1000, 100),
        (1000, 1, 50, 1, 33, 290, 1000, 100),
        (1000, 1, 50, 1, 36, 290, 1000, 100),
        (1000, 1, 50, 1, 60, 290, 1000, 100),
        (1000, 1, 50, 1, 120, 290, 1000, 100),
    ]:
        outputs = reference(*map(M, inputs))
        rows.append(",".join([*map(str, inputs), *(mp.nstr(v, 35) for v in outputs)]))
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    fixture = root / "crates/core/tests/precision.csv"
    data = generate()
    if sys.argv[1:] == ["--write"]:
        fixture.write_text(data)
    if fixture.read_text() != data:
        sys.exit("Precision reference has changed")
    print("Matched 50 high-precision reference values")
