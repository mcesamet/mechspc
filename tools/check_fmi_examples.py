"""Optional second-reader check on eight exact, separately supplied reference archives."""
import argparse
from importlib.metadata import version
import json
from pathlib import Path

from fmi_inventory import inspect


def compare(folder):
    from fmpy import read_model_description

    expected = json.loads((Path(__file__).parents[1] / "verification/fmi.json").read_bytes())
    for row in expected:
        path = folder / row["file"]
        report = inspect(path)
        if report["archive_sha256"] != row["sha256"]:
            raise ValueError("Unexpected archive for " + path.name)
        other = read_model_description(str(path), validate=True)
        assert report["modelIdentifier"] == other.coSimulation.modelIdentifier
        assert report["modelName"] == other.modelName and report["guid"] == other.guid
        assert report["generationTool"] == other.generationTool
        assert report["defaultExperiment"] == {
            k: float(getattr(other.defaultExperiment, k))
            for k in ("startTime", "stopTime", "stepSize", "tolerance")
            if getattr(other.defaultExperiment, k) is not None
        }
        assert len(report["variables"]) == row["variables"]
        for variable, ref in zip(report["variables"], other.modelVariables, strict=True):
            for key in ("name", "valueReference", "type", "causality", "variability"):
                assert variable[key] == getattr(ref, key), (path.name, variable["name"], key)
            assert variable["unit"] == (ref.unit or getattr(ref.declaredType, "unit", None))
        assert [report["variables"][i-1]["name"] for i in report["outputs"]] == [
            o.variable.name for o in other.outputs]
        print(path.name, report["modelIdentifier"], len(report["variables"]), "variables matched")
    print("Matched", len(expected), "descriptions with FMPy", version("fmpy"))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    compare(parser.parse_args().folder)
