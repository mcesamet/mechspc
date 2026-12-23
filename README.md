# mechspc

Open-source space engineering workbench for CubeSat materials, optical design, radio links and power budgets, with Rust calculations and Lean proofs.

Compare a low-cost camera spacer against a thermal tolerance, inspect a glass window at three wavelengths, or estimate the energy needed to transmit a satellite image. Each study exposes its assumptions so another builder can reproduce the calculation.

[Roadmap](docs/ROADMAP.md) · [Physics verification](docs/VERIFICATION.md) · [Engineering guide](docs/ENGINE.md) · [Security policy](SECURITY.md) · [Apache 2.0](LICENSE)

## Run locally

Install Docker with Compose v2 and BuildKit. No GPU, model weights or API keys are required.

```sh
git clone https://github.com/mcesamet/mechspc.git
cd mechspc
docker compose up --build -d --wait
```

Open [localhost:3000](http://localhost:3000). Set `PORT` to change the host port. On Linux behind a trusted TLS proxy, use `docker compose -f compose.yaml -f compose.ca.yaml up --build -d --wait`.

The stack uses loopback and development credentials. Keep it on a trusted machine. Workbench revisions and saved materials share a PostgreSQL volume. Everyone on the installation can see the saved data. Radio drafts stay in browser storage. Export JSON before switching devices. Stop with `docker compose stop` and resume with `docker compose up -d --wait`.

## Try a design decision

1. Open **Workbench** and select the example aluminum spacer. At a 40 K temperature change, the 20 mm spacer moves 18.4 µm and stays within its 25 µm allowance.
2. Increase the change to 60 K. The predicted movement reaches 27.6 µm. Compare alternatives on mass, cost and movement, then inspect the geometry in 3D.
3. Open **Developer** to sweep a parameter, compare margins and export the study. Reopen the saved revision to check the assumptions behind the decision.

To test [supplier quotes](docs/MATERIALS.md#check-a-supplier-quote), import the sample CSV and set **Design limits & costs → Purchase date** to 2025-01-31. The alloy costs $36 including shared costs. Change the date to 2025-02-01 and the quote expires.

Try **Add material → Use temperature curve → Load example curve** to see how [peak drift and thermal properties](docs/TEMPERATURE.md) change across a temperature interval.

Use **Material comparison → Material library → Save to library** to reuse the selected stock in another design. Search by grade, supplier, lot or element, filter by review and price, and choose **Versions** to restore an earlier quote. Each design keeps its own copy. See [library storage and versioning](docs/MATERIALS.md#save-and-reuse-materials).

Try **Import CSV → Load example CSV → Preview rows** to compare two illustrative grades. The [materials guide](docs/MATERIALS.md) explains the accepted columns, live balance calculation and review workflow.

For a supplier-backed comparison, choose **Add material** and enable **Include a traceable stock record**. Enter the commercial grade, treatment, document revision and source. Add a supplier, batch and dated price when available. Inspect the record through **Material evidence** and save a revision before updating a quote. These are builder-supplied records. The app checks completeness and dates without certifying the source.

Expand **Density evidence** or **Expansion evidence** to record the measurement method, conditions, citation and usage terms. Optional standard uncertainties show how much density and constant expansion uncertainty contribute to mass and drift. A nominal result that crosses a limit at one standard deviation is marked incomplete. See [calculation details and limitations](docs/IMPLEMENTATION.md#material-measurement-evidence-and-uncertainty).

| Workspace | What you can investigate |
|---|---|
| [Materials and chemistry](docs/MATERIALS.md) | CSV previews, composition ranges, thermal diffusivity, source reviews and uncertainty |
| [Optical windows](docs/GLASS.md) | Twelve glass grades, chromatic focus shift, reflection and temperature limits |
| [Radio & power](docs/RADIO.md) | Wavelength, link margin, Doppler, antenna mismatch, bandwidth, current and contact energy |
| [Developer](docs/DEVELOPER.md) | Feasibility, parameter sweeps, Pareto comparisons, JSON replay and scientific references |

**Engineering scope.** Example stock and prices are illustrative. The radio model assumes a free-space link. These calculations support early design decisions. Hardware qualification requires measured properties, appropriate models and independent testing.

## How the calculations are checked

Rust supplies the core equations, Axum serves radio studies and PyO3 connects the core to FastAPI. Next.js, TypeScript and Three.js provide the interface. An optional Python worker exercises 15 scientific packages and independently checks radio exports.

Lean proves 22 algebraic identities over rational numbers. Rust tests compare production calculations with 56 exact reference values. These checks cover specific assumptions and cases. See [proof coverage and limitations](docs/VERIFICATION.md).

```sh
# Linux x86-64 with curl, tar, zstd and Docker
tools/install-lean.sh
tools/verify-docker.sh

# Optional scientific reference calculations
docker compose build scientific
docker compose run --rm -T scientific
```

## Develop

Use the [engine setup guide](docs/ENGINE.md) for Rust 1.94, Python 3.12, uv and the optional native extension. Start the three services in separate terminals from the repository root.

```sh
cargo run --locked --release -p mechspc-radio
(cd services/api && uv sync --frozen && uv run --frozen uvicorn main:app --port 9000 --reload)
(cd apps/web && npm ci && npm run dev -- --webpack -p 3001)
```

The standalone API defaults to SQLite. Run `(cd services/api && uv run --frozen coverage run -m pytest -q && uv run --frozen coverage report)` for Python tests. With Python Playwright and Chromium installed, run `python tests/browser.py`, `python tests/developer.py`, `python tests/materials.py`, `python tests/temperature.py`, `python tests/library.py` and `python tests/radio.py` against Compose. Set `WORKBENCH_URL` for another origin. Use a disposable database because browser tests save revisions and illustrative library records.

## Project direction

The [development roadmap](docs/ROADMAP.md) starts with traceable materials and equation verification, then connects bench measurements, optics, communications and energy budgets. The [project plan](docs/PROJECT_PLAN.md) covers resources, review criteria and long-term spacecraft studies.

Created and maintained by [mcesamet](https://github.com/mcesamet).
