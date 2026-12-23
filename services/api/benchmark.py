"""Compare warmed per-call latency. Run next to the built extension module."""

from timeit import repeat

import science
from science import Design, compare, CATALOG


def main():
    if science.native is None:
        raise RuntimeError("Build mechspc_native before benchmarking")
    design = Design(
        name="Optical comparison",
        shape="window",
        outer_mm=30,
        inner_mm=0,
        length_mm=2,
        delta_k=40,
        mass_limit_g=16,
        movement_limit_um=25,
        budget_usd=50,
        shared_usd=24,
        selected=0,
        stocks=[dict(**record, price_usd=None) for record in CATALOG.values()],
    )
    engine = science.native
    try:
        for backend in (None, engine):
            science.native = backend
            name = compare(design)["engine"]
            runs = repeat(lambda: compare(design), number=2000, repeat=5)
            print(
                f"{name}: median {sorted(runs)[2] * 1e6 / 2000:.2f} µs per 12-window comparison over 5 × 2000 calls"
            )
    finally:
        science.native = engine


if __name__ == "__main__":
    main()
