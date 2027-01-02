# mechspc

Open-source space engineering workbench for CubeSat materials, optical design, radio links and power budgets, with Rust calculations and Lean proofs.

Compare a low-cost camera spacer against a thermal tolerance, inspect a glass window at three wavelengths, or estimate the energy needed to transmit a satellite image. Each study exposes its assumptions so another builder can reproduce the calculation.

**[MECHSPC engineering encyclopedia](https://github.com/mcesamet/mechspc/wiki/Home)** · [Worked comparison](https://github.com/mcesamet/mechspc/wiki/Home#worked-comparison) · [Equation register](https://github.com/mcesamet/mechspc/wiki/Home#equation-register) · [API reference](https://github.com/mcesamet/mechspc/wiki/Home#interface-reference)

[Thermal simulation](docs/SIMULATION.md) · [MCP bridge](docs/MCP.md) · [Physics verification](docs/VERIFICATION.md) · [Engineering guide](docs/ENGINE.md) · [Compatibility measurements](docs/COMPATIBILITY.md) · [Security policy](SECURITY.md) · [Apache 2.0](LICENSE)

Open **Developer → Equations** to search the [equation register](services/api/equations.json). The 23 registered outputs link SI expressions to Rust, Python and TypeScript calculations, Lean identities and exact regression cases. Search for thermal diffusivity, endpoint expansion or sensible heat to inspect the temperature model. [Verification instructions](docs/VERIFICATION.md#equation-register) explain how to reproduce the checks. Generate [independent review packets](docs/ENGINEERING_REVIEW.md) against a clean checkout and keep private evidence outside the repository.

## System architecture

**Alpha development build.** [Release readiness](docs/READINESS.md) lists the remaining instrumentation stages, engineering reviews and operating requirements for a stable version. The [verification report](docs/READINESS.md#reproduce-an-end-to-end-comparison) separates numerical differences from hardware accuracy.

[![MECHSPC components and data flow](docs/architecture.svg)](docs/ARCHITECTURE.md)

Open **Developer → Architecture** to choose a component and trace incoming and outgoing connections. See the [runtime diagram and storage boundaries](docs/ARCHITECTURE.md).

## Save and reopen a project

Choose **Project files** to download a `.mechspc` file, save to a synced folder or create a verified copy in Google Drive. A portable project holds design and material inputs, optional radio and mission settings and any [frozen capture](docs/INSTRUMENTS.md) or [OpenFOAM temperature file](docs/OPENFOAM.md) you explicitly attach. A [VTK link](docs/FIELDS.md#keep-a-link-in-a-project) records a checksum and field details. Keep the original grid separately. You can reopen earlier design and mission JSON files, review their inputs and save a new copy. Direct Drive access requires a Google OAuth web client and account consent.

[Try a portable project](docs/examples/camera-and-timing.mechspc) · [File format and recovery](docs/PROJECTS.md) · [Connect Google Drive](docs/PROJECTS.md#connect-google-drive)

<details>
<summary>View the project dialog and interactive component map</summary>

![Project file options and optional Google Drive connection](docs/screenshots/project-files.png)

![Developer view showing connections to the verification API](docs/screenshots/workbench-architecture.png)

</details>

## Connect CAD, materials and AI tools

Keep the original design in your CAD application. In **Workbench → Exchange**, preview an existing study, merge partial inputs, import a DXF profile or fetch a supplier file. The optional STEP converter handles a single supported spacer or window. A [compatibility guide](docs/EXCHANGE.md) covers geometry limits, FreeCAD materials, JSON, CSV and the REST API.

Exchange laboratory and simulation values through JSON or CSV. Transfer mass fractions, density, thermal properties and temperature changes, or check a FEniCSx axial result. Connect a trusted read-only MCP tool and optionally use BYOK to map its output into a validated proposal. Review before applying to the draft.

Use the [read-only MCP bridge](docs/MCP.md) with an external assistant, or review and send a limited set of inputs to OpenAI or Anthropic with your own key. For a frozen capture, [share one channel’s quality counts](docs/INSTRUMENT_ANALYSIS.md) through a short-lived local grant or a single reviewed provider request. The two paths are independent. These features require a current source build. The earlier alpha packages predate Exchange.

The [software compatibility roadmap](docs/INTEROPERABILITY.md) covers OpenFOAM probes, VTK and ParaView field exchange, [tested optical transfers to RayOptics and Optiland](docs/OPTICS.md), [local TDMS waveform inspection](docs/TDMS.md) and planned calibrated comparisons. Other candidate exchanges include SimScale, CalculiX and Orekit.

## Inspect an OpenFOAM temperature history

Open [the probe and timing project](docs/examples/probe-and-timing.mechspc) in **Project files** and choose **Apply to workspace**. In **Instruments**, select **Maximum** on probe 0. The synthetic case peaks at **304.35 K at 0.75 s**. The two-channel recording below it is a separate clock example. Simulation time never changes the measurement timing verdict.

To open an existing case export, choose **Instruments → OpenFOAM temperature probes** and select a scalar `T` file. [Check the units and source](docs/OPENFOAM.md) before attaching a study. This works without a solver installation.

<details>
<summary>View the OpenFOAM temperature plot</summary>

![Two-location temperature export with probe zero selected at its peak](docs/screenshots/openfoam.png)

</details>

## Explore a VTK grid and open it in ParaView

In **Instruments → VTK and ParaView fields**, open [the synthetic motor sleeve](docs/examples/sleeve.vtu). Select **Field maximum** to find the hottest cell. Switch to a signed vector component or inspect individual points. **Export for ParaView** writes a new ASCII `.vtu` grid.

To compare the [OpenFOAM grid](docs/examples/openfoam/housing.vtu) with the two probe histories at 0.75 s, open [the linked project](docs/examples/linked-fields.mechspc) and select that grid. [Follow the comparison](docs/FIELDS.md) to check coordinates, cell connections, field associations and vector directions.

<details>
<summary>View the synthetic 456-cell sleeve</summary>

![Stationary finned sleeve in the field inspector with the hottest cell outlined](docs/screenshots/fields.png)

</details>

## Reproduce a material or camera comparison

- Start with the default spacer. Import [two synthetic density records](docs/examples/property-evidence.json) as **Property evidence**. Apply, reopen Exchange and choose **Compare sources**. Record 2 changes the mass from 13.74 to 14.25 g after you give a reason and apply it. A [mixed-unit temperature series](docs/examples/temperature-series.csv) gives 8 µm of movement. See [source review](docs/EXCHANGE.md#property-evidence).
- Import the [two-plate project](docs/examples/camera-stack.json) or [spacer trial](docs/examples/spacer-bench.json) as a project. Open **Camera and bench** to compare predictions against repeated readings. Both runs use simulated data. Read the [optical assumptions](docs/GLASS.md#parallel-plate-stacks) and [measurement procedure](docs/CAMERA.md#record-a-trial).
- Open the [synthetic window](docs/examples/synthetic-window.mechspc) in **Project files** to inspect eight Lean comparisons. [Supplemental thermal inputs](docs/GLASS.md#supplemental-thermal-data) stay separate from protected glass catalog values. Removing the synthetic data demonstrates a partial check.

## Connect instruments and replay measurements

Open **Instruments → Simulate motor** for a five-channel example. Try [the timing capture](docs/examples/instruments.json) under **Replay capture** to see two channels with identical receipt times but different measurement times. A compatible Web Serial source or local gateway can provide readings in the [instrument format](docs/INSTRUMENTS.md). Review the device manual before opening a port. Some controllers reset on connection.

Choose **Plot window** to follow the last 1, 5 or 30 seconds or view the entire run. After stopping, use [**Inspect samples**](docs/INSTRUMENTS.md#inspect-a-trace) to find a peak and step through its neighboring readings. The export keeps the raw input, including late and invalid lines.

Try the [six-channel industrial capture](docs/examples/industrial-capture.json) in **Instruments → Replay capture**. The optional [Python gateway](docs/INDUSTRIAL.md) combines Modbus TCP, MQTT, OPC UA and classic SocketCAN measurements. [Connection profiles](docs/INDUSTRIAL.md#protected-connections) support MQTT with client certificates and OPC UA with signing and encryption. The example uses synthetic data and needs no hardware or network access.

For longer recordings, use [**Long recordings and recovery**](docs/RECORDINGS.md). Keep the full run locally, check all blocks or a selected interval, then attach just the readings you need to a project. Try the four-source example without hardware using Python 3.12.

```sh
mkdir -p instrument-runs
python -m tools.industrial docs/examples/industrial.json --events docs/examples/industrial.ndjson --archive instrument-runs/example.mechspc-run
python -m tools.industrial docs/examples/industrial.json --verify-archive instrument-runs/example.mechspc-run
```

<details>
<summary>View a verified window from the recording</summary>

![Four frames and six packets selected in a local recording](docs/screenshots/recordings.png)

</details>

For a local live run, choose **Follow gateway** and select the recorder’s `.ndjson` stream in a supported browser. The alignment indicator waits for all configured channels.

Inspect [FMI 2.0 Co-Simulation metadata](docs/FMI.md) offline before mapping signals. The reader reports missing port units and never runs the model. A separate [isolated runner](docs/FMI.md#isolated-execution) exercises three pinned examples on Linux. [Replay a frozen signal](docs/TWIN_REPLAY.md) and check the result independently. Track the [twelve release milestones](docs/MILESTONES.md).

[Review additive or segmented temperature corrections](docs/CALIBRATION.md) against frozen observations and independently checked reference bytes.

[Review a hardware-in-the-loop timing trace](docs/OBSERVER.md) with the standalone Rust observer or measure a two-thread shadow run. No device commands are issued.

[Recover a verified recording prefix](docs/RECORDINGS.md#recover-an-interrupted-prefix-to-a-new-file) to a separate file or reproduce the million-packet offline benchmark.

[Inspect solver history CSV](docs/SOLVER_HISTORY.md), compare 153 SU2 conduction nodes with an exact solution or check a temperature probe table with missing samples.

[Inspect a local simulation folder](docs/RESULT_FOLDERS.md) with a single-region uniform field example or a named VTK multiblock assembly. Reproduce [pipe-flow and conduction checks](docs/TRANSPORT.md) or a [synthetic same-event temperature comparison](docs/EVENT_COMPARISON.md) offline. [Compare a bench run](docs/BENCH.md) with predeclared bias and peak limits. SimScale export qualification and physical model validation remain open.

[Review a temperature calibration](docs/CALIBRATION.md) on a frozen capture. Check the document locally, inspect the validity interval and covariance for each accepted reading, then save a version 5 project with a reference. The original observations stay intact. The example uses synthetic data and does not establish traceability.

Replay [the two-rate clock example](docs/examples/clock-study.json) to see PTP and NTP clock evidence, frequency correction, jitter and uncertainty. The latest samples have a **381 µs** worst-case separation under the stated bounds. Choose **Check timing with Lean** to verify interval arithmetic. Replacing the recording or changing the tolerance clears the displayed check. [Authenticated review](docs/VERIFICATION.md#timing-and-arithmetic-review) is separate from physical calibration.

[Phase 8 delivery plan](docs/INSTRUMENTS.md#phase-8-delivery-plan) · [Display delay test](docs/INSTRUMENTS.md#measure-display-delay) · [Clock alignment](docs/INSTRUMENTS.md#what-the-timing-indicator-means) · [Adapter interface](docs/INSTRUMENTS.md#add-an-adapter)

<details>
<summary>View the simulated motor dashboard and clock evidence</summary>

![Read-only motor example with five plotted channels and a timing bound](docs/screenshots/instruments.png)

![Synthetic interval plot and per-channel clock evidence](docs/screenshots/clock-evidence.png)

</details>

## Run a mission study

In **Radio & power → Mission study**, open the [synthetic camera pass](docs/examples/mission.json). Its 8-minute transmission has 5.33 dB adjusted margin but exceeds the 7.94-minute overhead window. Review the [assumptions](docs/RADIO.md#mission-study) before replacing the current workbench and link. Preview again to cross-check radio calculations, then export or save a shared revision.

## Check polymer grade evidence

Open the [synthetic polymer study](docs/examples/polymer.json) in **Exchange**. Use **Identity and grade** to inspect the family, test method and supported conditions. Increase the temperature change from 100 K to 120 K to see the uncertainty-adjusted glass transition margin reach zero. [Screening assumptions](docs/MATERIALS.md#polymer-grade-screening) · [Lab transfer and BYOK](docs/EXCHANGE.md#polymer-evidence)

## Compare supplier orders

Open the [seven-spacer project](docs/examples/procurement.json) in **Exchange**, apply the preview, then choose **Procurement → Preview order**. A $15 bar supplies the order for **$78**. The $12 alternative costs **$85** because it requires a three-bar minimum. The [calculation guide](docs/MATERIALS.md#compare-supplier-orders) explains the shared charges, machining, cut loss, remaining stock and quote checks. These are illustrative estimates. No order is placed.

## Inside the workbench

![Camera spacer with a 3D annulus, dimensions, thermal drift and material comparison](docs/screenshots/workbench.png)

The example aluminum spacer drifts **18.4 µm** over a 40 K change. The polymer exceeds the drift limit and the steel exceeds the mass limit.

<details>
<summary>Optics · Compare focus at three wavelengths</summary>

![N-BK7 window with three wavelength traces, focus spread and reflection estimates](docs/screenshots/optics.png)

The 2 mm N-BK7 window has a predicted F–C focus spread of 6.99 µm. The price is illustrative.

</details>

<details>
<summary>Radio and power · Inspect link margin and bus demand</summary>

![Telemetry link with margin versus distance, a 6 W bus demand and 15 agreeing Lean checks](docs/screenshots/radio.png)

The example link has 7.13 dB of margin at 1,200 km. The chart shows how that margin changes with distance.

</details>

<details>
<summary>Developer · Sweep temperature against a drift limit</summary>

![Engineering console plotting signed axial drift against temperature with two tolerance boundaries](docs/screenshots/sweep.png)

Of the 33 sampled temperature changes, 21 keep the spacer inside the specified limits.

</details>

Review the [twelve milestones](docs/MILESTONES.md) and [release evidence](docs/RELEASE_REVIEW.md) before considering deployment. The current source remains in alpha. CI rehearses the blocked state using synthetic inputs.

## Development downloads

Recent successful [development launcher workflows](https://github.com/mcesamet/mechspc/actions/workflows/launchers.yml) on main provide unsigned evaluation artifacts for 14 days. Sign in to GitHub and choose the target platform. Extract the artifact, verify the inner ZIP against SHA256SUMS.txt and extract that ZIP. Builds marked `dev-<commit>` include the mission tools, bridge and optional simulation worker source. They use the separate `mechspc-development` Compose project on port 3810. Stop older builds using that port first. Follow the [installation, backup and rollback guide](docs/DISTRIBUTION.md) for the manifest check and isolated PostgreSQL recovery. Archive members follow case-sensitive POSIX path order on all build hosts so equivalent sources have the same ordering.

[Download the v0.1.0-alpha.1 launchers](https://github.com/mcesamet/mechspc/releases/tag/v0.1.0-alpha.1) for Windows x64, Linux x64, Intel macOS or Apple silicon. **Docker with Compose v2 is required.** These unsigned evaluation packages include the executable and the core workbench source. The first launch builds Linux x86-64 containers. Apple silicon requires emulation.

Extract the entire ZIP and follow the bundled START-HERE.md for your build. The launcher uses [port 3810](http://127.0.0.1:3810) and saves data separately from the default source setup below. Use example data while the software is in alpha.

## Run locally with Docker

### 1. Check the prerequisites

Install [Git](https://git-scm.com/downloads) and [Docker with Compose v2](https://docs.docker.com/compose/install/). Use Linux x86-64 containers with BuildKit enabled. The API build downloads the pinned Lean distribution to compile the live checker. On Windows, start Docker Desktop with the WSL 2 backend and run the shell examples in WSL. On macOS, start Docker Desktop before opening a terminal. On Linux, verify your account can reach the Docker daemon.

```sh
git --version
docker version
docker compose version
docker buildx version
docker system df
```

The first build downloads base images, compiles Rust and installs Python and JavaScript packages. Allow several GB of free disk space for images and temporary build layers. Space varies by Docker storage driver. The optional scientific worker needs additional space. The default stack runs on a CPU without API keys, model weights or a local installation of Node, Rust, Python or Lean.

### 2. Clone and start

```sh
git clone https://github.com/mcesamet/mechspc.git
cd mechspc
docker compose config --services
docker compose up --build -d --wait
docker compose ps
```

Open [localhost:3000](http://localhost:3000). Keep this installation on a trusted machine. Compose publishes only the web port on loopback. The local services share development credentials. The optional [access policy](docs/ACCESS.md) scopes reviews and mission archives with expiring, revocable grants. Ordinary design and stock data remain shared.

| Service | Purpose | Where to reach it |
|---|---|---|
| `web` | Next.js, TypeScript and Three.js | Browser on port 3000 |
| `api` | FastAPI, validation and native Rust calculations | Through the web service at `/api/` |
| `radio` | Rust and Axum link calculations | Through the web service at `/api/radio/` |
| `db` | PostgreSQL 17 for revisions and library versions | Internal Compose network |

### 3. Verify the installation

Run these checks from a second terminal. The first response should contain `"ready":true` and `"engine":"rust"`. The radio service should return `ready`.

```sh
curl -fsS http://127.0.0.1:3000/api/health
curl -fsS http://127.0.0.1:3000/api/radio/health
```

For a numerical check, send this example to the comparison endpoint. It computes a result without saving a revision.

```sh
curl -fsS http://127.0.0.1:3000/api/compare \
  -H 'Content-Type: application/json' --data-binary @- <<'JSON'
{
  "name": "Spacer check",
  "outer_mm": 30, "inner_mm": 24, "length_mm": 20,
  "start_c": 20, "delta_k": 40,
  "mass_limit_g": 16, "movement_limit_um": 25,
  "budget_usd": 50, "shared_usd": 24, "selected": 0,
  "stocks": [{
    "name": "Example alloy", "density_g_cm3": 2.7,
    "cte_um_mk": 23, "price_usd": 12, "source": "Illustrative data"
  }]
}
JSON
```

Look in `rows[0]` for approximately 13.74 g, 18.4 µm of axial movement and a $36 estimated build cost. Both `missing` and `exceeded` should be empty. The [design API schema](http://localhost:3000/api/schema) lists the accepted fields and units. The [glass catalog](http://localhost:3000/api/catalog) returns all twelve reference records.

### 4. Configure and maintain the workspace

- **Port conflict.** Put `PORT=3001` in a local `.env` beside `compose.yaml`, then run `docker compose up -d --wait`. Use the new port for the browser, curl and browser tests.
- **Database password.** Before the first launch, you can set `DB_PASSWORD` in the same ignored file. Use a long URL-safe value because the API embeds it in a connection URL. Changing the file alone does not rotate credentials in an existing PostgreSQL volume.
- **Trusted Linux proxy.** If the build needs an organizational CA already installed in the host trust store, run `docker compose -f compose.yaml -f compose.ca.yaml up --build -d --wait`. The override passes the Linux CA bundle to the build.
- **Startup failure.** Run `docker compose ps -a` and `docker compose logs --tail=100 web api radio db`. If builds run out of disk space, check `docker system df` and build services individually. Keep database volumes intact.
- **Graphics.** If WebGL is unavailable, the workbench offers a section drawing. Check browser hardware acceleration for interactive 3D.

### 5. Save, stop and resume

Use **Save revision** for a design and **Save to library** for reusable stock. Both live in the PostgreSQL volume called `designs` within the Compose project. Ordinary design and stock data are shared across the installation. Mission snapshots can require reviewer credentials. Radio drafts live in the browser. Save a [portable project](docs/PROJECTS.md) before switching devices or clearing browser storage.

```sh
docker compose stop
docker compose up -d --wait
```

For a database backup on a trusted host, run the following from the repository root. Use a fresh destination and protect the file because it can contain supplier details.

```sh
docker compose exec -T db pg_dump -U mechspc -d mechspc -Fc > "../mechspc-$(date +%Y%m%d-%H%M%S).dump"
```

The browser CI job rehearses restoration of its synthetic database into a separate PostgreSQL database and compares the saved records. A production backup still needs its own recovery test. Restore trusted dumps only, in an isolated environment, before directing traffic to the restored service.

Before updating, export important studies and back up the database. With a clean checkout, use `git pull --ff-only` followed by `docker compose up --build -d --wait`. Removing volumes with `down -v` deletes saved database records.

## Connect a local AI assistant

The optional [Model Context Protocol bridge](docs/MCP.md) lets a compatible assistant run engineering calculations using the same services as the workbench. It uses local standard input and output. It has no write tools. Library search and [single-revision mission summaries](docs/MCP.md#read-one-archived-summary) are off by default.

With the Compose stack running, install [uv](https://docs.astral.sh/uv/) and run this check from the repository root.

```sh
cd services/bridge
uv sync --frozen --python 3.12
uv run --frozen python smoke.py
cd ../..
```

Follow the [client setup](docs/MCP.md#connect-your-client) to register the server. Try asking for the spacer example at 40 K and 60 K, including all missing evidence and failed limits. Review your client's data policies before sharing designs.

## Try a design decision

1. Open **Workbench** and select the example aluminum spacer. At a 40 K temperature change, the 20 mm spacer moves 18.4 µm and stays within its 25 µm allowance.
2. Increase the change to 60 K. The predicted movement reaches 27.6 µm. Compare alternatives on mass, cost and movement, then inspect the geometry in 3D.
3. Open **Developer** to sweep a parameter, compare margins and export the study. Reopen the saved revision to check the assumptions behind the decision.

To test [supplier quotes](docs/MATERIALS.md#check-a-supplier-quote), import the sample CSV and set **Design limits & costs → Purchase date** to 2025-01-31. The alloy costs $36 including shared costs. Change the date to 2025-02-01 and the quote expires.

Try **Add material → Use temperature curve → Load example curve** to see how [peak drift and thermal properties](docs/TEMPERATURE.md) change across a temperature interval.

Use **Material comparison → Material library → Save to library** to reuse the selected stock in another design. Search by grade, supplier, lot or element, filter by review and price, and choose **Versions** to restore an earlier quote. Each design keeps its own copy. See [library storage and versioning](docs/MATERIALS.md#save-and-reuse-materials).

For a traceable lot, [record manufacturing steps and certificates](docs/MATERIALS.md#manufacturing-history-and-certificates) in the material editor. Inspect property evidence and save versions before changing a batch record. [Reviewer authentication](docs/MATERIALS.md#reviewer-authentication) is opt-in. Without configured credentials, reviews are self-reported.

Try **Import CSV → Load example CSV → Preview rows** to compare two illustrative grades. The [materials guide](docs/MATERIALS.md) explains the accepted columns, live balance calculation and review workflow.

For a supplier-backed comparison, choose **Add material** and enable **Include a traceable stock record**. Enter the commercial grade, treatment, document revision and source. Add a supplier, batch and dated price when available. Inspect the record through **Material evidence** and save a revision before updating a quote. These are builder-supplied records. The app checks completeness and dates without certifying the source.

Expand **Density evidence** or **Expansion evidence** to record the measurement method, conditions, citation and usage terms. Optional standard uncertainties show how much density and constant expansion uncertainty contribute to mass and drift. A nominal result that crosses a limit at one standard deviation is marked incomplete. See [calculation details and limitations](docs/IMPLEMENTATION.md#material-measurement-evidence-and-uncertainty).

## Live checks and offline simulation

- In **Radio & power**, expand **Lean** to compare 15 submitted quantities, including current, heat, contact energy and data volume. Save up to 20 checks in the browser or download a JSON report. See [radio verification and limitations](docs/VERIFICATION.md#radio-and-power-dashboard).
- Expand **Lean** under Analysis. The [compiled checker](docs/VERIFICATION.md#live-lean-calculation-checks) recomputes volume, mass, signed displacement and available thermal diffusivity, optical shifts and focus spread on edits. New design revisions record the check for [offline replay](docs/VERIFICATION.md#replay-a-revision). Missing quantities stay visible.
- Open **Material library → Browse chemical references** to search 74,174 chemical identities, 107 polymer entries and 90 mixtures. [Source notes](docs/MATERIALS.md#chemical-references) explain the coverage and how to supply measured properties.
- Run the optional [FEniCSx and PhysicsNeMo example](docs/SIMULATION.md) on an exported design. It checks a steady conduction problem against an analytical solution and evaluates a neural interpolator on withheld mesh points.

## Materials and engineering examples

The [camera spacer reference](docs/CAMERA.md) holds geometry and temperature constant so you can isolate the effect of material choice. These are synthetic inputs for a 30 mm outer diameter, 24 mm bore and 20 mm length under a 40 K rise.

| Starter material | Density (g/cm³) | Expansion (µm/m·K) | Mass (g) | Drift (µm) | Estimated total | Decision |
|---|---:|---:|---:|---:|---:|---|
| Aluminum alloy | 2.70 | 23 | 13.74 | 18.4 | $36 | Within limits |
| Polymer | 1.18 | 70 | 6.01 | 56.0 | $29 | Exceeds drift limit |
| Steel | 7.90 | 17 | 40.21 | 13.6 | $33 | Exceeds mass limit |

The cheapest option moves more than twice the allowed 25 µm. Steel moves the least but exceeds the 16 g mass limit. The alloy leaves 6.6 µm of drift margin. Change one input at a time to see which constraint becomes decisive.

### Build a material record

- **Chemistry.** Enter exact mass percentages and molar masses to calculate atomic percentages. The editor suggests molar masses for 81 elements. For a specification such as 1–2% Mg by mass with Al as the balance, use composition ranges. The feasible Al range is 98–99%. Enter measured bulk properties separately.
- **Temperature.** Use instantaneous expansion coefficients across a supported interval. With the synthetic curve, a 20 mm part heated from 20 to 60 °C grows 12 µm and absorbs 32,000 J/kg of sensible heat. Inspect peak movement as well as the final displacement. The solver declines to extrapolate beyond the table.
- **Optical glass.** The catalog includes N-BK7, N-SF11, N-FK51A, N-F2, N-LAK22, N-BAK4, S-FPL51, S-FPL53, S-BSL 7, S-BSM10, S-TIM 2 and S-BAL12. Try a 2 mm N-BK7 window. The predicted d-line focus shift is about 681.43 µm and the F–C spread is 6.99 µm. See [catalog provenance](docs/GLASS.md#data-provenance) before using these historical values.
- **Radio and power.** In **Radio & power**, the example 2 W transmitter at 40% efficiency with a 1 W auxiliary load draws 6 W. Eight minutes uses 0.8 Wh. The [power worksheet](docs/POWER.md) illustrates how to account for additional loads over an orbit.

| Workspace | What you can investigate |
|---|---|
| [Materials and chemistry](docs/MATERIALS.md) | CSV previews, composition ranges, thermal diffusivity, source reviews and uncertainty |
| [Optical windows](docs/GLASS.md) | Twelve glass grades, chromatic focus shift, reflection and temperature limits |
| [Radio & power](docs/RADIO.md) | Wavelength, link margin, Doppler, antenna mismatch, bandwidth, current and contact energy |
| [Developer](docs/DEVELOPER.md) | Feasibility, parameter sweeps, Pareto comparisons, JSON replay and scientific references |

**Engineering scope.** Example stock and prices are illustrative. The radio model assumes a free-space link. These calculations support early design decisions. Hardware qualification requires measured properties, appropriate models and independent testing.

## How the calculations are checked

Rust supplies the core equations, Axum serves radio studies and PyO3 connects the core to FastAPI. Next.js, TypeScript and Three.js provide the interface. An optional Python worker exercises 15 scientific packages and independently checks radio exports.

Lean proves 30 identities and bounds over rational numbers. Rust tests compare production calculations with 64 exact reference values and 50 high-precision radio references. Python checks 15 thermal results. These checks cover specific assumptions and cases. See [proof coverage and limitations](docs/VERIFICATION.md).

```sh
# Linux x86-64 with curl, tar, zstd and Docker
tools/install-lean.sh
tools/verify-docker.sh

# Optional scientific reference calculations
docker compose build scientific
docker compose run --rm -T scientific
```

## Develop without Docker

Use Node.js 24 with npm, Python 3.12 with [uv](https://docs.astral.sh/uv/), and Rust 1.94 with Cargo. On Linux, install a C compiler and Python development headers for native builds. The following commands use a POSIX shell.

For live checks and the API tests, install the pinned Lean toolchain and run `lake build audit` at the repository root. To use the native material engine on Linux, build and copy the extension before starting the API. Repeat after changing the Rust core. Without the extension, the standalone API uses the Python reference implementation.

```sh
cargo build --locked --release -p mechspc-native
cp target/release/libmechspc_native.so services/api/mechspc_native.so
```

See the [engine guide](docs/ENGINE.md) for details. Start the three services in separate terminals from the repository root.

```sh
cargo run --locked --release -p mechspc-radio
(cd services/api && uv sync --frozen && uv run --frozen uvicorn main:app --port 9000 --reload)
(cd apps/web && npm ci && npm run dev -- --webpack -p 3001)
```

Open [localhost:3001](http://localhost:3001). Next.js forwards requests to the API on 9000 and radio on 9010. Set `API_ORIGIN` or `RADIO_ORIGIN` before starting Next.js if you change these addresses. The standalone API defaults to SQLite and keeps a separate history from Compose.

### Run regression tests

Run `cargo test --locked --release --workspace` for Rust and `tools/test-physics-mutations.sh` to check detection of deliberate unit and sign errors in disposable copies. Run `(cd services/api && uv run --frozen coverage run -m pytest -q && uv run --frozen coverage report)` for Python tests. With Python Playwright and Chromium installed, run `python tests/browser.py`, `python tests/developer.py`, `python tests/materials.py`, `python tests/temperature.py`, `python tests/library.py` and `python tests/radio.py` against Compose. Set `WORKBENCH_URL` for another origin. Use a disposable database because browser tests save revisions and illustrative library records.

Created and maintained by [mcesamet](https://github.com/mcesamet).

The [worker dependency restrictions](docs/SIMULATION.md#worker-dependency-restrictions) describe the CPU solver pins and the temporary Pillow ImageMath exclusion in the offline images.

The optional [two-dimensional conduction benchmark](docs/SIMULATION.md#axisymmetric-benchmark) checks radial and axial temperatures against a known solution and exports the peak for Exchange. The separate PhysicsNeMo worker reports training and validation time.

Use [offline mission tools](docs/RADIO.md#offline-mission-search) for parallel design comparisons, revision replay, an ngspice DC check and historical SGP4 station windows. The [provider checks](docs/AI_EVALUATION.md#provider-contract-checks) use synthetic data and default to offline mode.
