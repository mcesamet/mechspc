"""Read-only lookup, separate from measured stock and saved supplier data."""

import gzip
import json
from functools import lru_cache
from pathlib import Path
from typing import Literal
from fastapi import Query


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


def identities(
    kind: Literal["chemical", "polymer", "mixture"],
    q: str = Query("", max_length=100),
    offset: int = Query(0, ge=0, le=100000),
    limit: int = Query(8, ge=1, le=25),
):
    query = q.strip().casefold()
    entries = index()[kind]
    if query:
        exact, partial = [], []
        for tokens, row in entries:
            if query in tokens:
                exact.append((tokens, row))
            elif any(query in token for token in tokens):
                partial.append((tokens, row))
        entries = exact + partial
    return dict(
        total=len(entries),
        counts={key: len(value) for key, value in index().items()},
        items=[r for _, r in entries[offset : offset + limit]],
    )
