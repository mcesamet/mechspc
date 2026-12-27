# Rust engine and scientific workers

The default Compose stack includes the Next.js interface, Rust radio service, Python design API and PostgreSQL. The optional scientific image is a separate batch environment of roughly 3 GB. It can be built once and run without a network. The main web application has no dependency on scientific GUI libraries or GPU availability.

| Component | Responsibility |
|---|---|
| [Instrument acquisition](INSTRUMENTS.md) | Read-only adapters → timestamped packets → bounded channel histories → display and local replay. Device timing is independent of solver requests and display refresh |
| [mechspc-core](../crates/core/src/lib.rs) | Shared Rust math for volume, mass, axial movement, plate optics, radio and power |
| [mechspc-native](../crates/native/src/lib.rs) | PyO3 extension for CPython 3.12+ using the stable ABI |
| [mechspc-radio](../crates/radio/src/main.rs) | Axum/Tokio service for independent [telemetry studies](RADIO.md) |
| [FastAPI](../services/api/main.py) | Design validation, property selection, comparisons, studies and PostgreSQL revisions |
| [Worker](../services/scientific/worker.py) | Offline design checks and standalone scientific benchmarks |
| [RF checks](../services/scientific/rf_check.py) | Independent checks on a radio export and a seeded matched-filter experiment |

See [Lean verification](VERIFICATION.md) for the equation checks, test coverage and limitations.

## Development

The main [README](../README.md) describes Docker startup. The build uses Rust 1.94 on Debian and includes the compiled extension in the Python image. Check GET /api/health for the active material engine. In a native Linux checkout with Rust 1.94 and Python 3.12, run from the repository root

```sh
cargo test --workspace --locked --release
cargo build --workspace --locked --release
cp target/release/libmechspc_native.so services/api/mechspc_native.so
cd services/api
uv sync --frozen
uv run --frozen python -m pytest -q
uv run --frozen python benchmark.py
```

Launch the native radio service from the root with `cargo run --locked --release -p mechspc-radio`. It listens on loopback port 9010. Use the README's Python and Next.js commands in separate terminals. Without an installed extension the standalone material service selects the Python reference implementation and skips the native parity test. A broken native binary raises an import error. Rebuild and recopy after changing Rust.

The benchmark measures 12 glass rows in one process after validation, excluding UI, HTTP and storage. Measure several runs on target hardware before making performance claims. A small kernel can take less time than crossing a language boundary. Profile a representative workload before adding parallel schedulers, GPU kernels or WebAssembly. Existing scientific packages provide native numerical routines where applicable.

## Offline scientific checks

Build the opt-in worker and run its reference case. Use the [CA override](../compose.ca.yaml) with Compose on hosts that require a trusted proxy certificate.

```sh
docker compose build scientific
docker compose run --rm -T scientific
```

To save a report without a writable host mount, copy the JSON out of a named, stopped container. Choose an unused name. The input mount must be readable by the unprivileged container account. Input can be a Workbench JSON export, a feasibility report or a Radio & power export.

```sh
docker compose run --name mechspc-check -T -v "$PWD/design.json:/tmp/design.json:ro" scientific /tmp/design.json --out /tmp/report.json
docker cp mechspc-check:/tmp/report.json ./report.json
docker rm mechspc-check
```

For a local environment use CPython 3.12, uv and a Linux machine with OpenGL, GLU and X11 runtime libraries. The Dockerfile provides the tested system package list. The second hashed lock adds scikit-rf against the scientific dependency set.

```sh
cd services/scientific
uv venv --python 3.12
uv pip install --require-hashes -r requirements.txt
uv pip install --require-hashes --no-deps -r rf.txt
uv pip check
.venv/bin/python worker.py --out reference.json
.venv/bin/python worker.py /path/to/export.json --out result.json
```

A failed numerical comparison stops the worker with an error. Treat a report as current only after successful exit. Developer → Research displays the saved reference run in [referenceChecks.json](../apps/web/app/referenceChecks.json), separate from the active browser draft.

## Integration depth

| Packages | Exercised behavior |
|---|---|
| Pint, OpenMDAO, uncertainties | Unit-based and component-based part mass, plus linear propagation of an illustrative 0.01 mm axial standard uncertainty |
| Gmsh, PyVista | Exact solid volume and a faceted volume approximation. Very thin walls can require finer meshes |
| RayOptics, POPPY | Snell refraction using the selected glass index or a fallback example of 1.5, and a circular aperture diffraction minimum |
| SALib, pymoo | Reference Sobol sensitivity and a known non-dominated set |
| scikit-fem | Axial displacement of a unit bar |
| SGP4, Astropy | Historical orbital reference position and a fixed 1,000 km light-time check |
| PyBaMM | A charge-balance differential equation for an ideal 2 Ah cell, with no calibrated degradation or voltage model |
| Cantera, PyCalphad | Standard-air density and a synthetic ideal mixing energy benchmark |
| scikit-rf, SciPy, Astropy | Recompute a radio export in linear units. Check reflection, VSWR, wavelength, received power, Eb/N₀, BPSK error probability, DC current and energy. Compare 100,000 seeded BPSK bits at 0 dB with theory |

Only the first three rows depend on the input part. The last row runs separately when the input contains a radio scenario. The standalone checks exercise real package APIs and reference equations. Coupled mission simulation, full instrument models and qualified materials require additional data and validation.
