# mechspc | Open materials and spacecraft design framework

**Planning draft 0.6** · [Detailed roadmap](ROADMAP.md) · [Lean verification](VERIFICATION.md) · [Radio and electronics](RADIO.md) · [Rust and scientific libraries](ENGINE.md) · [Developer workspace](DEVELOPER.md) · [Implementation status](IMPLEMENTATION.md) · [First prototype](CAMERA.md) · [Original sprint 1](SPRINT_01.md) · [Power calculations](POWER.md) · [Model evaluation](AI_EVALUATION.md)

## What a builder should be able to do

Start with a blank project, a budget and a scientific goal. Find materials available locally, examine their chemistry and evidence, assemble a design in 3D, compare simulation results, then export a bill of materials and a test plan. Record what happened on the bench and share a reproducible design that another team can adapt.

The first users are university spacecraft teams, independent builders and materials researchers. A researcher should be able to contribute a measured material without building a spacecraft. A builder should be able to compare parts without training a model. Spacecraft, satellites, telescopes and cameras should ultimately reuse the same material records, equations and assembly tools.

**First demonstration** · Design an interchangeable spacer for a CubeSat camera bench model. Compare two grades of stock, inspect thermal drift against an optical tolerance, estimate cash needed to build one, and check the prediction with a physical sample. Reuse the same spacer model in a telescope mock-up. This tests whether the framework generalizes beyond the first camera.

**Success measure** · Can a second team reproduce the decision with its own stock dimensions and prices, identify missing evidence and explain where the cheaper design stops meeting the requirements?

## Product boundaries and progression

| Stage | User capability | Evidence to advance |
|---|---|---|
| Material | Register a formulation, grade, treatment, surface and samples. Compare actual suppliers | Every result links to conditions, evidence and a specific revision |
| Part | Define geometry and loads, substitute materials, inspect mass, cost and movement | Independent arithmetic and dimension checks |
| Instrument | Combine lens, housing, spacer and sensor. Compare optical alignment and temperature effects | Bench measurements with uncertainty, clearly identified model limitations |
| Satellite | Connect instruments to structure, battery, generation, communications and payload schedule | Interface checks, time-dependent budgets and validated subsystem examples |
| Spacecraft | Compose assemblies into a mission concept, compare alternatives and export analysis inputs | Independently reviewed models and documented external verification requirements |

A digital design can be useful long before it is flight qualified. Keep ground prototype, simulation, material coupon test, integrated hardware test and mission-specific qualification distinct. Launch access, regulatory approvals, environmental testing and flight operations require separate professional work.

## Materials chemistry comes first

A material is a family of formulations, processing histories and samples. Two pieces sold under the same polymer name can have different fillers, moisture histories, optical absorption and outgassing. Use a stable family ID with immutable revisions for grade, processing and measurements.

| Record | Minimum information | Failure to guard against |
|---|---|---|
| Identity | Chemical system, supplier designation, grade, temper or cure, batch when known, specification revision | Substituting a family average for a particular grade |
| Composition | Elements or constituents, mass or mole fraction, ranges, balance constituent, additives, unknowns | Treating unspecified composition as zero |
| Process | Fabrication route, heat treatment, orientation, porosity, surface finish, coating, conditioning and storage | Applying bulk isotropic data to a printed or layered part |
| Observation | Property, value or curve, units, test method, environment, temperature range, direction, wavelength when applicable, uncertainty and source | Extrapolating a room-temperature value into vacuum or cryogenic operation |
| Evidence | Source, revision, page or table, date, rights, reviewer and status such as illustrative, predicted, supplier-reported or measured | Presenting an AI prediction as an observation |
| Availability | Country or region, form, stock dimensions, price date, currency, minimum order, freight, tooling, lead time and substitute | Ranking by price per kilogram when only full sheets are sold |

**First chemistry calculation.** Normalize explicitly declared mass fractions, check bounds and flag unassigned balance. For complete elemental fractions wᵢ and molar masses Mᵢ, atomic fraction xᵢ = (wᵢ/Mᵢ) / Σ(wⱼ/Mⱼ). Retain the original basis. For ranges, first check whether the sum of minima ≤ 1 ≤ sum of maxima. Preserve constraints and avoid combining incompatible extremes. Do not derive expansion, strength or optical response from composition alone.

**Initial collection.** Target 12 identifiable records spanning aluminum alloys, stainless steels, copper, titanium, borosilicate glass, fused silica, optical glass, PMMA, polycarbonate, PEEK, a fiber laminate and an adhesive. Start with two locally obtainable stock types. Only enable a calculation where the required evidence exists. Allow local CSV imports and stockroom offcuts. Provide downloadable templates and a path to contribute corrected data.

**Source review queue.** Check supplier datasheets and material certificates for exact grades, [NIST Chemistry WebBook](https://webbook.nist.gov/chemistry/) for species data, [NASA Outgassing](https://outgassing.nasa.gov/) for specific tested specimens and [ESA materials resources](https://esmat.esa.int/) for space environment context. Review coverage and reuse terms before ingestion. Track permission to store, redistribute and train separately. The repository’s [Apache 2.0 license](../LICENSE) applies to project code. Use citations and local imports where redistribution is unavailable.

**Materials research path.** Add a candidate formulation editor, compatibility matrix and coupon experiment log. Capture a hypothesis, control sample, independent variables, measurement protocol, repeat count, uncertainty and discrepancies. Compare total mass loss and collected volatile condensable material only for documented test conditions. Later add moisture uptake, galvanic compatibility, radiation darkening, atomic oxygen erosion and coating adhesion. Require domain review before promoting a candidate into the shared catalog. A new formulation begins as an unverified hypothesis.

## Engineering and simulation

| Module | First model | Next validation |
|---|---|---|
| Mathematics | Dimensional analysis, parameter ranges, analytical sensitivity and interval bounds | Compare numerical derivatives to closed forms. Use sampled uncertainty only with justified distributions and correlations |
| Mechanical | Parametric volume, mass, center of mass, free expansion and mounting offsets | Coupon measurements, then stiffness, constrained stress and vibration against reference problems |
| Thermal | Prescribed uniform temperature change | Lumped transient energy balance with heat capacity, conduction and radiation. Check energy conservation, timestep convergence and measured temperature traces |
| Optics | Axial displacement allowance, field of view, diffraction scale and sampling | Wavelength-dependent index, lens prescriptions, ray tracing, alignment and focus sweeps against a calibrated optical bench |
| Electrical | [Net orbit energy](POWER.md) and payload scheduling | Time histories of charge, eclipse, conversion losses and peak loads compared with independent simulations |
| Space environment | User-supplied scenarios with explicit exposure assumptions | Validated orbit and eclipse inputs, environmental datasets and published comparison cases |
| Trade studies | Reject known constraint violations and flag missing evidence. Show alternatives that improve cost, mass or drift without worsening another | Confirm on an enumerated small example before introducing optimizers |

Use one shared time axis and explicit interface quantities. For example, a camera schedule changes electrical demand. Dissipated heat changes component temperatures, which change spacer length and estimated focus. Log each intermediate quantity, boundary condition and solver revision. Never substitute ambient temperature for component temperature without naming that assumption. Separate simulated motion from illustrative animation.

## Reusable software architecture

```text
Next.js and TypeScript
  project editor · materials library · comparison table · Three.js viewport
            │ HTTP / OpenAPI
            ▼
Rust radio service and Python design API ── project revisions and evidence ── PostgreSQL
            │
            ├── typed scientific modules ── immediate results
            ├── persistent job queue ── isolated CPU workers ── artifact store
            └── optional AI adapter ── rented GPU worker
```

- **Docker Compose** provides a reproducible local stack. Start with web, API and database services, health checks, migrations, idempotent example imports and named volumes. Add separate worker and inference profiles when needed. Pin base images and lock dependencies. Run as unprivileged users. Keep secrets outside images and never expose the Docker socket to jobs.
- **Next.js** provides project creation, version comparison, material search, unit-aware forms, charts and downloadable reports. Offer a keyboard-accessible table with every quantity shown in 3D. Preserve edits when validation fails.
- **Three.js** renders parameterized solids and assembly transforms using stable part IDs. Offer exploded views, section inspection, annotations and a clearly labeled displacement magnifier. Compute properties from engineering dimensions. Rendering tessellation must never change calculated mass. Export glTF for viewing and add CAD exchange later.
- **Rust** supplies the shared material, optics and communications kernels, with PyO3 for the design service and Axum for telemetry. [Lean](VERIFICATION.md) checks exact identities and supplies rational regression cases. A verification failure blocks release review.
- **Python** with FastAPI, Pydantic, Pint, NumPy and SciPy handles dimensional validation, numerical methods and versioned calculations. Generate TypeScript API types from OpenAPI. Add specialized packages such as ASE for atomistic structures, CadQuery for CAD or a finite element solver only with a reference case, license check and named maintainer.
- **Storage and sharing** use immutable project snapshots plus content-addressed artifacts. Export a portable archive with the manifest, geometry, inputs, results, references, checksums and an environment description. Validate archive paths, sizes and schemas before import. A restricted source needs a reference and a warning when absent.
- **Continuous operation** requires persisted job IDs, progress checkpoints, idempotent retries, cancellation, resource limits, monitoring and restore drills. Begin with a local installation. Before hosting, add tenant isolation, authentication, access logs, encrypted backups, retention settings and an incident owner. Test an interrupted run and a 24-hour soak before offering continuous jobs. Do not promise round-the-clock human support without a staffing plan.

### Extension contract

Each module declares an ID, version, typed inputs and outputs, units, valid ranges, equations, assumptions, references, computational limits, failure behavior and reference tests. Store every run against exact material, geometry, solver and environment revisions. Detect cycles in module dependencies. Require an explicit coupled solver and convergence test for feedback loops.

Proposed repository layout includes `apps/web`, `services/api`, `packages/science`, `packages/contracts`, `catalog`, `examples`, `evals`, `infra` and `docs`. The first API operations create a project revision, list material revisions, compare candidates and retrieve a run. Long simulations later return job IDs. Accept data-only community contributions by default. Review code extensions before running them in isolated workers.

### AI and rented GPUs

Start with supervised extraction of grade, composition basis, units, dimensions and missing inputs from natural language. Require evidence for property values and explicit confirmation before changing the design. Next add retrieval over permitted sources, then optional LoRA or QLoRA experiments. Keep final numbers tied to deterministic outputs. See the [benchmark and promotion criteria](AI_EVALUATION.md).

Run a CPU baseline and a small rented GPU profiling job before larger experiments. Record exact accelerator, memory, model revision, license, runtime, tokens, energy when measurable and cost per accepted example. Shut down idle workers, checkpoint to durable storage and prevent budget overruns with quotas. Keep confidential project inputs off external runners unless authorized.

## Delivery roadmap

Planning assumption for a small team of four part-time contributors with 15 hours each per week. Across 12 weeks this gives 720 person-hours. Reserve 20% for review, integration and delays, leaving 576 scheduled hours. Share roles if needed and extend the calendar if availability is lower.

The [detailed engineering roadmap](ROADMAP.md) is the active schedule. It replaces the original six sprint estimates. The [first prototype backlog](SPRINT_01.md) remains a historical reference.

| Window | Main deliverable | Review decision |
|---|---|---|
| Weeks 1–4 | Equation governance, advanced materials, supplier evidence, shared revisions | Can a second builder replay a traceable decision? |
| Weeks 5–8 | Optical tolerance, procurement and bench evidence | Can the measurement resolve the predicted change? |
| Weeks 9–12 | Coupled contact energy, reuse and pilot | Can an independent user identify and explain a failing design? |
| Months 4–6 | Space exposure, thermal and battery validation, receiver and circuit studies | Do simplified cases agree with measured or independent references? |
| Months 7–9 | Antennas, wave simulation, ground passes, structures and optical coupling | Are numerical convergence and operating limits documented? |
| Months 10–12 | Two payloads on a shared bus, optimization and deployment exercises | Can another team reproduce the trade and recover an interrupted run? |

### Cost model

All figures are planning examples in USD. Replace assumptions with local quotes before spending. No rentals or purchases are committed.

| First 12 weeks | Assumption | Estimate |
|---|---|---:|
| GPU profiling, evaluation and optional training | 8 + 12 + 20 hours at an illustrative $2/hour | $80 |
| Storage and transfers | $10 per month for three months | $30 |
| Local Docker development | Existing computers | $0 incremental hosting |
| Bench prototype | Borrow camera, metrology and tools, purchase stock and supplies | Up to $50 |
| Contingency | 20% of $160 | $32 |
| Total example cash envelope | Excludes labor, equipment purchases, paid testing and hosted production | **$192** |

Track engineering hours separately. If metrology cannot be borrowed, obtain a quote or label the prototype unvalidated. A continuously rented GPU at the same rate would cost $1,440 per 30 days. Keep the queue available and rent compute per job. Record stock waste, reused components, compute hours and energy alongside cash cost.

### Release and governance

The materials lead owns chemistry, evidence and procurement. The simulation engineer owns equations, interfaces and independent reference comparisons. The web engineer owns editing, visualization and accessibility. The platform and ML engineer owns Docker, persistence, automation, GPU spend and evaluation. Assign a different reviewer for each scientific change and obtain outside review for unfamiliar disciplines.

- Run unit, dimensional, property-based, API contract, browser, migration and clean Compose tests on pull requests. Compare numerical outputs independently of rendering. Include a CPU-only path and pinned fixtures.
- Block release on incorrect units, unsupported pass labels, untraceable inputs, missing required warnings or irreproducible runs. Quarantine disputed records and identify affected designs by revision. Issue corrections and regression tests.
- Before an alpha, publish installation instructions, a sample project, contributor templates, rights notices, limitations, test evidence, version history and a vulnerability reporting route. Keep raw restricted data out of Git.
- Review progress every two weeks with a working demonstration, expenses, scientific discrepancies and a list of postponed features. If delayed, defer AI training and hosted operation first. Preserve the material comparison, numerical checks and reproducible export.
