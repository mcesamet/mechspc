"""Read-only lookup, separate from measured stock and saved supplier data."""

from typing import Literal
from fastapi import Query
from reference_index import index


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
