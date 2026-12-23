"""Build a deterministic identity snapshot with chemicals==1.5.2."""

from importlib.metadata import distribution
from pathlib import Path
import gzip, json

root = Path(__file__).resolve().parents[1]
dist = distribution("chemicals")
if dist.version != "1.5.2":
    raise ValueError("Use chemicals==1.5.2")
base = dist.locate_file("chemicals/Identifiers")
records = []
for line in (root / "tools/polymers.tsv").read_text().splitlines():
    code, name, *unit = line.split("\t")
    records.append(
        dict(
            kind="polymer",
            code=code,
            name=name,
            formula=unit[0] if unit else None,
            source="mechspc family index",
        )
    )
for line in (base / "Mixtures Compositions.tsv").read_text().splitlines()[1:]:
    name, source, count, *fields = line.split("\t")
    n = int(count)
    parts = [
        dict(
            cas=fields[i],
            name=fields[n + i],
            mass=float(fields[2 * n + i]),
            mole=float(fields[3 * n + i]),
        )
        for i in range(n)
    ]
    records.append(
        dict(kind="mixture", name=name.strip(), source=source.strip(), parts=parts)
    )
seen = set()
for file in (
    "chemical identifiers pubchem small",
    "Inorganic db",
    "chemical identifiers pubchem large",
    "Anion db",
    "Cation db",
):
    for line in (base / (file + ".tsv")).read_text().splitlines():
        cid, cas, formula, mass, *_ = row = line.split("\t")
        name = row[8] or row[7]
        if not name or cas in seen:
            continue
        seen.add(cas)
        records.append(
            dict(
                kind="chemical",
                name=name,
                cas=cas,
                formula=formula,
                molar_g_mol=float(mass),
                cid=int(cid) if int(cid) > 0 else None,
                source=file,
            )
        )
for kind in ["polymer", "mixture", "chemical"]:
    print(kind, sum(r["kind"] == kind for r in records))
data = json.dumps(
    records, ensure_ascii=False, separators=(",", ":"), allow_nan=False
).encode()
(root / "services/api/identities.json.gz").write_bytes(gzip.compress(data, mtime=0))
