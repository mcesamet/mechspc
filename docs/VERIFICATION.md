# Physics verification with Lean

The engineering question is whether changing an equation, constant or unit conversion silently changes a design decision. Three independent checks address different parts of that question.

1. [Physics.lean](../verification/Physics.lean) proves algebraic identities over exact rational numbers. Lake treats warnings as errors and leanchecker replays the compiled proofs.
2. [Vectors.lean](../verification/Vectors.lean) computes fractions directly from those definitions. The check compares its output byte for byte with the [reviewed values](../crates/core/tests/physics.csv).
3. [Rust integration tests](../crates/core/tests/physics.rs) call the production kernels on the same inputs. Each of 16 outputs per row must match within 2 × 10⁻¹³ relative error, with exact zero for a zero reference. This regression threshold allows rounding including a dBm round trip. It is neither a universal error bound nor an instrument accuracy specification.

## Reproduce

Use [Lean 4.37.1](https://github.com/leanprover/lean4/releases/tag/v4.37.1), the stable release selected for this revision. The [toolchain pin](../lean-toolchain) works with elan. The standard library is sufficient. On x86-64 Linux with curl, tar, zstd and Docker, the following downloads and verifies the official archive, then uses the same Rust image as the application. Allow several GB of free space. The Docker helper mounts the distribution and checkout read-only and compiles a temporary copy.

```sh
tools/install-lean.sh
tools/verify-docker.sh
```

For an extracted distribution set LEAN_PREFIX to the directory containing bin/lean. For example, if the archive was extracted under your home directory, use the following commands.

```sh
export LEAN_PREFIX="$HOME"/lean-4.37.1-linux
export PATH="$LEAN_PREFIX/bin:$PATH"
tools/check-physics.sh
tools/verify-docker.sh
```

With Lean and Cargo on PATH, run from the root without Docker.

```sh
tools/check-physics.sh
cargo test --locked --release -p mechspc-core
```

[CI](../.github/workflows/physics.yml) runs both checks on pushes and pull requests. The web server never executes uploaded Lean code. The proof toolchain stays outside the production images.

## Coverage

| Area | Proved identity or invariant | Numerical comparisons |
|---|---|---|
| Waves | Frequency times wavelength recovers c, material wavelength scales by index, photon energy times period recovers h | Vacuum and sample wavelength, period, photon energy |
| Propagation | Delay recovers range, signed first-order Doppler times wavelength recovers negative recession speed, doubling aperture quadruples the boundary, doubling range quarters flux | Delay, Doppler and Fraunhofer distance |
| Receiver | Resistive mismatch has an equivalent product form, zero roll-off gives the raw rate, doubling bandwidth doubles noise, bandwidth cancels in linear Eb/N₀ | Occupied bandwidth and noise converted from dBm |
| DC | Removing auxiliaries and applying efficiency recovers RF output, energy adds across split contacts | Bus demand and energy |
| Materials and optics | Annular area factorization, mass conversion, reversal of constant-CTE movement and the plane plate focus law | Mass, signed displacement and focus shift |

[Materials](MATERIALS.md) adds two rational proofs for interval projection and the thermal diffusivity formula. Separate Python tests cover the implementation, including 64 combinations of bounds compared with enumeration. The original Rust fixture covers the rows above.

The four rows cover a 2.2 GHz example, low and high parameter extremes and fractional inputs. Some combinations intentionally exceed model applicability to exercise arithmetic. In the Rust test the sample index also supplies a synthetic optical index for a separate plate check. Real optical and radio indices require distinct measurements.

Lean verifies consequences of definitions and assumptions. A wrong physical model can satisfy every identity. The current proofs do not establish SI dimensional typing, correctness of floating-point code for arbitrary inputs, accuracy of logarithms or special functions, real material behavior, or flight safety. Independently check [radio assumptions](RADIO.md), [scientific comparisons](ENGINE.md) and [bench evidence](CAMERA.md).

### Units and proof scope

[Unit types](../crates/core/src/units.rs) distinguish absolute temperatures from intervals, power levels from gains and durations from frequencies. They also cover selected mass, expansion, energy, pressure and diffusivity calculations. Compile-fail examples exercise invalid combinations. Raw scalar interfaces still require validation. Pressure conversion alone does not establish structural safety.

The 34 rational proofs include four [calibration identities](CALIBRATION.md#calculation-and-evidence), current times voltage, payload conversion to bits and payload addition across split contacts. Five earlier proofs cover contact energy balance, passive transfer bounds for positive resistances, drift monotonicity for nonnegative temperature change and expansion coefficient, minute conversion and the difference between two plate shifts. The final two physics fixture columns check transmitter heat and focus spread with synthetic indices offset by ±1/64 from the sample index.

Lean’s standard library covers the rational statements. Revisit Mathlib when a proof requires real logarithms, special functions or integration. Measure toolchain compatibility and build time before adoption. No Mathlib benchmark has been run.

### Numerical conditioning

In a clean Python 3.12 environment run these commands from the repository root.

```sh
python -m pip install --require-hashes --only-binary=:all: -r tools/precision-requirements.txt
python tools/precision.py
cargo test --locked --release -p mechspc-core high_precision_reference
```

The [generator](../tools/precision.py) checks ten cases at 100 decimal digits. Use `--write` only when reviewing a fixture change. Rust compares free-space loss and received level within 2 × 10⁻¹² dB absolute, mismatch and capacity within 2 × 10⁻¹³ relative and BPSK error probability within 10⁻¹⁰ relative. Zero requires equality. The tail cases include subnormal results and underflow to binary64 zero. A rounded zero does not imply a physically impossible event. Near-equal indices use a single difference before scaling to avoid cancellation between shifts.

## Replay a revision

Download a saved design revision as JSON. Build the audit executable and install the API environment described in the [README](../README.md). Run from the repository root.

```sh
services/api/.venv/bin/python tools/replay.py /path/to/original.json
```

Replay validates the design, recalculates it and runs the local checker without executing stored arguments or changing the library. It reports the register revision, changed results, checker digest comparison and evidence. Exit 0 means unchanged results and evidence with agreement or partial coverage. Inspect skipped fields even on success. Exit 1 calls for review, including older records without evidence, changed binaries, mismatches and outages. Exit 2 indicates invalid input. Binary hashes can differ across builds or platforms. A digest identifies the executable and does not authenticate the file.

## Changing an equation

1. Record units, admissible domain, assumptions, source and solver version. Add an invalid case and an independent numerical example before editing the implementation.
2. State an invariant, including the nonzero conditions needed for division. Lean defines division by zero, so test rejection at the Rust/API boundary separately. Include fractional values and both sides of decision thresholds.
3. Rebuild with lake build. To deliberately revise the fixture, run `lake env lean --run verification/Vectors.lean > /tmp/new-physics.csv`. Inspect the diff and independently check changed values before copying the reviewed file. Keep the Rust column order synchronized.
4. Run both checks and browser tests. Never increase tolerances solely to silence disagreement. Trace differences to a unit, domain, implementation or reference change. Review whether saved results need a warning.
5. When upgrading Lean, check the official stable release digest, update the installer and toolchain together, rerun proof replay and compare the fixture before adopting the release.

## Temperature curves

Three rational identities support the [curve model](TEMPERATURE.md). `splitLinearInterval` preserves the trapezoid integral when a linear segment is subdivided. `reverseInterval` changes its sign on reversal. `sharedKnotWeight` combines the two weights of an interior sample. The [API tests](../services/api/test_temperature.py) separately exercise floating-point interpolation, peak detection, uncertainty and invalid inputs. The proofs cover algebra only. They give no guarantee about measured data, the implementation or the suitability of a linear fit.

## Regression checks

Run these commands from the repository root with Python 3.12, uv, Rust and the native module built as in [CI](../.github/workflows/materials.yml).

```sh
(cd services/api && uv run --frozen coverage run -m pytest -q && uv run --frozen coverage report)
cargo test --locked --release --workspace
tools/test-physics-mutations.sh
```

- [Request samples](../services/api/test_contracts.py) enumerate all application request models in the design API. New schemas and fields require a sample. Tests round-trip valid JSON, remove required fields and exercise invalid types and nonfinite inputs. Library search query parameters have separate tests.
- Coverage must reach 100% of measured statements and branches in production Python modules under `services/api`. Tests, the benchmark and the virtual environment are excluded. The [failure scenarios](../services/api/test_reliability.py) exercise fallback imports, concurrent saves, CSV limits, extreme geometry and cumulative drift. Coverage measures execution. It cannot establish the accuracy of every combination, UI path or hardware model.
- The [quote cases](../services/api/test_quotes.py) exercise inclusive dates, missing evidence, historical decisions and a $0.10 + $0.20 budget boundary. The [mobile workflow](../tests/materials.py) tests an expired quote and a review invalidated by an expiry edit. The browser CI job runs every script in `tests/` against a fresh Compose stack.
- Rust checks each radio parameter at its endpoints, adjacent out-of-range floats, infinities and NaN. A weak-signal case checks capacity against the low-SNR limit. [Mutation tests](../tools/test-physics-mutations.sh) first require a passing baseline. Three isolated changes must then trigger Rust versus Lean mismatches in wavelength, Doppler and energy respectively. A compilation failure cannot satisfy this check.

## Live Lean calculation checks

Open the [synthetic window](examples/synthetic-window.mechspc) for all eight design checks. Its [separately cited thermal inputs](GLASS.md#supplemental-thermal-data) are synthetic. Removing them demonstrates a partial result and blocks arithmetic approval. The selected source type, grade, reference temperature and citation are part of the evidence even when two calculations have identical numerical output.

Workbench calls `POST /api/verify` on the current valid design after edits. Expand **Lean** in Analysis to inspect the selected stock. The API recalculates the design and passes eight rational values, plus three indices when optical data are available, to a fixed [compiled program](../verification/Audit.lean). The program uses [Physics.lean](../verification/Physics.lean) for mass, signed expansion and diffusivity. It uses a difference of squares for volume and a rational approximation of π to 20 decimal places. Outer and inner diameters and optical indices use exact fractions of the solver’s binary values to preserve small differences between adjacent inputs. Other arguments use decimal fractions. No user code is evaluated.

Each available quantity is compared with a relative tolerance of 2 × 10⁻¹² and zero absolute tolerance. Unknowns are explicitly skipped. Partial agreement, mismatch and an unavailable checker are distinct. This check is advisory and independent of the feasibility status. It covers the endpoint movement given the solver's mean expansion coefficient and diffusivity given its selected thermal properties. For ordered F, d and C indices it also checks each focus shift and the F–C spread. Interpolation, property provenance, uncertainty, peak tracking, reflection, Abbe number and RF outputs are outside this live check.

Docker builds the checker with pinned Lean on Linux x86-64. The API image receives the executable alone. For native development, install the pinned toolchain and run `lake build audit` at the repository root. Rebuild after changing Lean sources. The API uses `mechspc-audit` on PATH or the local Lake build. A missing or failed executable returns HTTP 503. The request timeout for the binary is three seconds.

## Radio and power dashboard

Open **Radio & power → Lean**. After each successful Rust calculation, the browser posts the report to `POST /api/verify-radio`. The endpoint compares submitted values with an independent rational evaluation of the submitted scenario. It cannot attest who generated a report. A different register revision returns HTTP 409, invalid checked fields return 422 and checker failures return 503. Editing clears old results. The link budget remains usable during a checker outage.

| Group | Quantities compared |
|---|---|
| Waves | Vacuum and sample wavelength, period, photon energy |
| Propagation | Delay in milliseconds, signed Doppler shift, Fraunhofer distance |
| Receiver | Occupied bandwidth, noise in watts converted from dBm, resistive VSWR |
| Electrical and data | Bus power, contact energy, transmitter heat, current, decimal megabytes |

The checker consumes exact binary64 fractions in the order defined by `RadioInputs`. It converts MHz, km, km/s, kHz, minutes and percent inside Lean. The relative tolerance is 2 × 10⁻¹² with exact zero required. The dashboard shows absolute error and relative error against the reference. Relative error is undefined for a zero reference and exported as null. Unlisted fields, including capacity, margin, BER and the range sweep, are outside the live check. Even complete agreement leaves assumptions and experimental validation open.

Both dashboards offer **Download verification**. The JSON contains the input, check time, actual and reference values, rational results, discrepancies, checker digest and register revision. Run the [replay command](#replay-a-revision) on the download. It recomputes selected design checks or checks the submitted radio values again. It does not rerun the radio solver or authenticate an archive. **Save radio check** stores up to 20 snapshots per browser origin. Download them before clearing site data. Design revisions retain their separate server history.

## Timing and arithmetic review

[Timing.lean](../verification/Timing.lean) adds seven integer theorems. They cover the zero-correction case, nonnegative error radii, outward rounding of signed drift, interval merging, width monotonicity, containment over all channels and the separation bound implied by a passing tolerance. The hypotheses require the supplied error limits to be valid. Only independent measurements can establish those limits.

Choose **Instruments → Check timing with Lean** on a stopped capture with at least two comparable channels. The browser computes intervals with arbitrary-precision integer products. `POST /api/verify-timing` submits a digest and timing metadata for 2–64 channels. It requires the declared number of channels, valid clock evidence, a common event for hardware triggers and receipt ages of at most two seconds at the frozen instant. Older or serial recordings with no declared count use observed channels only. The server checks domains, then asks Lean to recompute both endpoints per channel, the worst-case span and the tolerance decision. Every integer must match exactly.

A six-check agreement on the two-channel fixture can accompany an **outside tolerance** result. Agreement means the arithmetic reproduces the decision. It cannot establish that the physical samples were simultaneous. [Check the capture against the report](PROJECTS.md#offline-evidence-check) before relying on the stated source, then [replay the calculation](#replay-a-revision) with the matching build.

### Decision process

1. Select a valid design, a calculated link or a frozen timing snapshot. Expand **Lean**. Inspect the checker version, numerical residuals, skipped terms, scope and assumptions. Download the report to preserve the input and exact reference values.
2. The API computes an evidence ID over the normalized check inputs, solver, outputs, tolerances, register revision, compiler version and checker executable digest. Radio scenario and budget values outside the 15 checked fields participate in the evidence context. The plotted sweep is outside this scope. A new ID starts with no applicable decisions.
3. An assigned reviewer uses the [reviewer credentials](MATERIALS.md#reviewer-authentication) configured by the operator. Without configured reviewers, calculation approval is disabled. Enter a reason and credential and choose **Approve checked arithmetic**. The server repeats the calculation. Skipped quantities, discrepancies, an unavailable or wrong-version executable, a stale ID or a timing failure prevent approval.
4. **Refresh review** reads the latest recorded state. **View reviewer notes** authenticates before returning identities and reasons. **Withdraw approval** appends a new event for the same evidence. A withdrawal preserves the earlier decision. A changed or unavailable checker cannot confirm new decisions on the old evidence. Retain the original record for traceability.

The API keeps an append-only application history in SQLite or PostgreSQL. `GET /api/calculation-reviews/{evidence_id}` returns up to 50 events newest first, with public version, time and decision. Reviewer credentials unlock names and notes. `POST /api/calculation-reviews` accepts the same subject as the original verification request, `evidence_id`, `previous` (latest event version or zero), `decision` (`approve` or `withdraw`) and `reason`. Use an Authorization bearer token. A unique evidence/version pair rejects racing writes. Reviewer tokens are cleared on submission and excluded from the downloaded report and project.

These controls do not establish independent reviewer identity beyond the configured bearer credential. They cannot prevent a database administrator from changing records. Approval does not override a failed feasibility requirement, authenticate the capture, validate an instrument, sign off a model or certify a release. Keep the installation on a trusted boundary.

### Version and precision controls

The compiled checker prints its Lean version in report mode. The API expects the version recorded in [the register](../services/api/equations.json). CI compares the pinned release and Linux archive digest with the latest stable upstream record. Run the same check with GitHub CLI.

```sh
gh api repos/leanprover/lean4/releases/latest | python3 tools/equations.py --check-release
python3 tools/precision_report.py
```

The second command exercises the running workbench. See [measured numerical differences](READINESS.md#reproduce-an-end-to-end-comparison). The proof and comparison code runs offline once built. A newer compiler requires a reviewed pin change, refreshed evidence, proof replay and regression checks. Runtime verification never downloads or installs an upgrade.

## Equation review procedure

Each entry has an owner role. An actual maintainer must accept responsibility before sign-off. The maintainer documents units, source edition, domain, numerical limits and a reproducible independent case. A different engineer checks the source, derives a reference, exercises a boundary and a negative control, and records findings against the equation ID, version and source commit. Use a [separate signed review packet](ENGINEERING_REVIEW.md) for decisions on an exact candidate. Resolve discrepancies and preserve original findings. Avoid changing the register after signing because that invalidates the packet. Embedded reviewer fields describe historical metadata only. Physical validation requires separate calibration records, measurements and uncertainty analysis.

## Equation register

Open Developer → Equations, request `GET /api/equations`, or read [equations.json](../services/api/equations.json). The register covers 16 Rust outputs in the physics fixture, three Python outputs in the thermal fixture and four TypeScript outputs across [additive](CALIBRATION.md#calculation-and-evidence) and [piecewise linear](CALIBRATION.md#piecewise-linear-calibration) calibration fixtures. They cover a subset of the workbench. Each entry links a result field to a versioned equation, a solver, its implementation, an engineering guide and a Lean identity. The shared evidence block describes the regression procedure. A proof about one identity does not establish physical applicability. Review and experimental validation remain separate.

[ThermalVectors.lean](../verification/ThermalVectors.lean) generates [five synthetic cases](../verification/thermal.csv) on one linear interval from 20 to 60 °C. Columns 1–6 give pairs of expansion coefficients, conductivities and specific heats. Columns 7–9 give density in g/cm³ and the start and end fractions along the interval. Columns 10–13 give interpolated start and end specific heat, final conductivity and signed temperature change. Columns 14–16 give final expansion coefficient, diffusivity and signed specific sensible heat change. The [Python test](../services/api/test_temperature.py) runs the production comparison from the measurements, including a reversed path, a fractional interval, a zero crossing and a stationary case. The solver accumulates knot weights independently of the Lean trapezoid calculation. For example, heating from 20 to 60 °C with specific heat rising from 750 to 850 J/(kg K) gives 800 × 40 = 32,000 J/kg. Cooling gives −32,000 J/kg.

The SI expression uses the variable dictionary and SI constants. Multiply a value in the listed engineering unit by its exact decimal `to_si` factor before evaluation. Fixture columns are one-based. The noise fixture compares watts after converting the budget from dBm. The optical check uses only the middle index. The constant expansion case exercises the movement kernel independently of curve integration.

Comparison, study and radio results carry `equation_register.revision` and field mappings, including in saved comparisons and JSON reports. A mapping describes a solver field even when that field is unavailable for a particular design. Check the actual value and engine. The default fixture tests Rust. Thermal and calibration entries override the default fixture and test path. History flags stale revisions on digest mismatch and labels older snapshots without metadata as unknown. Loading recalculates the design while the original download remains unchanged. To reproduce a report, match its revision to a register from the same checkout. The revision is a content digest, independent of Git commit IDs.

Run these checks from the repository root with Python 3.11 or later.

```sh
python3 tools/equations.py
python3 tools/test_equations.py
```

The checker evaluates a restricted arithmetic grammar using exact fractions, checks SI exponents, verifies referenced symbols and detects stale evidence. Its digest covers register data, the implementation files listed in the checker, proof sources, toolchain pin and regression files. Whole-file changes can invalidate the revision even if behavior is unchanged. CI performs this check. Running services use the register packaged with their build.

Keep IDs stable. Increment the equation version when meaning, units or applicability change. Review the solver version, conversions, reference and theorem alongside the numerical example. After reviewing changes and replaying the proofs and Rust vectors, use `python3 tools/equations.py --refresh` to update the digest. Rerun the checks and rebuild both services. Refreshing the digest alone supplies no evidence of correctness.
