"""Integration exercise on three separately acquired, byte-pinned FMI models."""
import argparse
from pathlib import Path

from run_fmu import execute, require


def verify(folder):
    gain = execute(folder / "Gain.fmu")
    require(gain["observed"] == [0.0] * 11 + [2.5] * 20 + [-1.25] * 20, "Signed step mismatch")
    require(gain["missing_port_units"] == ["u", "y"], "Unexpected unit mapping")
    stair = execute(folder / "Stair.fmu")
    y = stair["observed"]
    events = [t for i, t in enumerate(stair["times_us"]) if i and y[i] != y[i-1]]
    require(events == [1000000, 2000000, 3000000], "Stair event mismatch")
    decay = execute(folder / "Dahlquist.fmu")
    require(0.019 < decay["continuous"]["max_abs_error"] < 0.020, "Unexpected solver accuracy")
    for report in gain, stair, decay:
        require(report["reset_equal"], "Reset failed")
        print(report["profile"], len(report["observed"]), "samples, max scheme error", report["max_abs_error"])
    print("Dahlquist max continuous error", decay["continuous"]["max_abs_error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    verify(parser.parse_args().folder)
