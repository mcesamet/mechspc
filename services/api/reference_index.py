"""Read-only lookup, separate from measured stock and saved supplier data."""

import gzip
import json
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=1)
def index():
    with gzip.open(
        Path(__file__).with_name("identities.json.gz"), "rt", encoding="utf-8"
    ) as stream:
        records = json.load(stream)
    groups = {"chemical": [], "polymer": [], "mixture": []}
    for row in records:
        tokens = [row.get(key) for key in ("name", "formula", "code", "cas")]
        for component in row.get("parts", []):
            tokens.extend([component["name"], component["cas"]])
        groups[row["kind"]].append((tuple(t.casefold() for t in tokens if t), row))
    return groups
