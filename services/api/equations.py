"""Read-only provenance for the equations covered by the rational fixture."""

import json
from pathlib import Path

REGISTER = json.loads(Path(__file__).with_suffix(".json").read_text(encoding="utf-8"))


def trace(solver):
    return {
        "revision": REGISTER["revision"],
        "fields": {
            item["output"]["field"]: {"id": item["id"], "version": item["version"]}
            for item in REGISTER["equations"]
            if item["solver"] == solver
        },
    }
