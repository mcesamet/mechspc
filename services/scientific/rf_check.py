"""Independent checks for Radio & power JSON, plus a repeatable matched-filter experiment."""

from importlib.metadata import version
import math
import numpy as np
from scipy import signal, special
from skrf import tlineFunctions as lines
from astropy.constants import c, k_B


def radio_checks(payload):
    s, b = payload["scenario"], payload["budget"]
    records = {}

    def compare(key, expected):
        actual = b[key]
        if not math.isclose(actual, expected, rel_tol=1e-8, abs_tol=1e-12):
            raise ValueError(f"{key} disagrees with independent model")
        records[key] = float(expected)

    gamma = lines.zl_2_Gamma0(s["line_ohm"], s["load_ohm"])
    compare("vswr", lines.Gamma0_2_swr(gamma).item())
    delivered = 1 - abs(gamma.item()) ** 2
    compare("mismatch_db", -10 * math.log10(delivered))
    wavelength = c.value / (1e6 * s["frequency_mhz"])
    compare("wavelength_m", wavelength)
    gains = 10 ** ((s["tx_dbi"] + s["rx_dbi"] - s["losses_db"]) / 10)
    power = (
        s["tx_w"]
        * delivered
        * gains
        * (wavelength / (4 * math.pi * s["range_km"] * 1000)) ** 2
    )
    compare("received_dbm", 10 * math.log10(power * 1000))
    eb = power / (s["bitrate_kbps"] * 1e3 * k_B.value * s["noise_k"])
    compare("eb_n0_db", 10 * math.log10(eb))
    compare("bpsk_ber", special.ndtr(-math.sqrt(2 * eb)))
    bus = s["tx_w"] / (s["efficiency_pct"] / 100) + s["overhead_w"]
    compare("current_a", bus / s["voltage_v"])
    compare("energy_wh", bus * s["duration_min"] / 60)
    # Fixed reference at 0 dB for enough errors to test the receiver chain.
    rng = np.random.default_rng(42)
    symbols = rng.choice([-1.0, 1.0], size=100000)
    pulse = np.ones(4) / 2
    samples = signal.upfirdn(pulse, symbols, up=4)
    noisy = samples + rng.normal(scale=math.sqrt(0.5), size=len(samples))
    recovered = signal.lfilter(pulse[::-1], [1.0], noisy)[3::4]
    measured = float(np.mean(np.sign(recovered) != symbols))
    ideal = float(special.ndtr(-math.sqrt(2)))
    if abs(measured - ideal) > 5 * math.sqrt(ideal * (1 - ideal) / len(symbols)):
        raise ArithmeticError("Matched-filter BER outside five standard deviations")
    records["matched_filter_at_0_db"] = dict(
        measured_ber=measured, expected_ber=ideal, bits=len(symbols), seed=42
    )
    return {
        "checks": records,
        "versions": {n: version(n) for n in ["scikit-rf", "scipy", "astropy"]},
    }
