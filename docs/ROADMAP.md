# Engineering roadmap 0.6

[Project goals, budget and governance](PROJECT_PLAN.md) · [Verification](VERIFICATION.md) · [Prototype](CAMERA.md) · [Scientific packages](ENGINE.md)

## 0. Delivery sequence

The first release answers one practical question. Can a team with a limited budget select a traceable camera spacer, predict its movement, build it, and show whether a proposed observation and transmission fit a small satellite's energy budget?

**Current baseline.** Workbench compares ideal spacers and windows. Developer supports feasibility, sweeps and exports. Radio & power evaluates one ideal contact. Rust supplies shared calculations. The offline worker exercises 15 research packages and a separate radio check. Lean covers selected algebraic identities. Shared mission history, calibrated materials and coupled orbit, thermal and radio simulation remain open.

**Planning assumption.** Four part-time contributors at 15 hours per week give 120 hours per fortnight. Reserve 24 for review and surprises. The following six sprints replace the initial schedule for the next 12 weeks. Hours are estimates, measured from the next sprint. No hardware purchase or GPU rental is assumed. Each row totals 96 hours.

| Sprint | Work allocation in hours | Owner and review artifact |
|---|---|---|
| 1 | Verification 24, material schema 36, source review 24, invalid inputs 12 | Simulation and materials leads sign off one versioned material with evidence |
| 2 | Import 24, sourcing 24, revisions 32, accessibility 16 | Platform and web leads demonstrate a round trip and an unavailable supplier |
| 3 | Optical tolerances 32, geometry 20, uncertainty 24, purchasing list 20 | Simulation lead reproduces a camera trade with a second reviewer |
| 4 | Bench build 32, measurements 24, discrepancy review 16, archive 24 | Materials lead hands off a measured sample and a portable record |
| 5 | Contact schedule 20, power 32, coupled study 24, telescope reuse 20 | Simulation lead provides a time trace and a reproducible failing case |
| 6 | Pilot 24, recovery 20, clean install 20, fixes and report 32 | Platform lead coordinates independent installation and acceptance |

If capacity falls, defer telescope reuse and hosted experiments. Preserve scientific review. If measurement access fails, release a simulation preview with the bench question open. Beyond sprint 6 the sequence is dependency-driven. Re-estimate after every two sprints.

## 1. Verification and equation governance

### 1.1 Baseline and release checks

1. **Implemented** — pin Lean, check release digest, replay proofs, generate exact rational fixtures and compare Rust outputs. Run the [verification procedure](VERIFICATION.md) on equation changes.
2. **Next** — create a machine-readable equation register.
   1. Give each equation an identifier, solver revision, responsible engineer, physical reference, SI quantities and allowed conditions.
   2. Link each identity to a Lean theorem when applicable, a production function, fixture and independent comparison. Keep model evidence separate from proof status.
   3. Show reviewed coverage in Developer. Identify the exact version checked and mark older results stale after a formula change.
3. **Implemented** — [test the checks](VERIFICATION.md#regression-checks) by removing MHz conversion, reversing Doppler sign and omitting the minutes-to-hours factor in isolated test copies. Each must fail at its intended reference output.

### 1.2 Numerical reliability

1. Introduce typed dimensions for length, time, temperature, frequency, power and energy. Distinguish absolute temperature from a temperature interval, and dB ratios from dBm levels.
2. **In progress.** CI checks request fields, API statements and branches, all 21 radio parameter boundaries and the Compose browser suites. Test zero, negative, missing, nonfinite and boundary inputs at UI, API and kernel layers. Include extremely thin walls, nearly equal refractive indices, very weak signals and simultaneous limit violations.
3. Compare special functions and logarithms with high-precision references across their supported range. Set absolute tolerances near zero and relative tolerances elsewhere. Record conditioning and underflow behavior.
4. Add Lean proofs for energy accounting with losses, bounds on passive networks and monotonicity of simplified constraints. Evaluate Mathlib for real analysis and integration. Budget its build and review costs before adoption.

**Exit.** A reviewer can reproduce a result from a saved revision, name its assumptions, and detect a deliberately invalid unit or stale solver. A proof of an identity never authorizes a hardware pass.

## 2. Advanced material library and procurement

### 2.1 Chemistry and provenance · sprints 1–2

**Implemented so far.** Custom stock can carry a grade, treatment, reference, supplier, lot and quote date. API validation, revision storage, editing and JSON export preserve the record. Density and expansion have separate measurement records and [material uncertainty checks](IMPLEMENTATION.md#material-measurement-evidence-and-uncertainty). The [advanced materials workflow](MATERIALS.md) adds CSV preview, constrained composition intervals, point thermal diffusivity and stock-specific review decisions. Reviewers are self-reported. The [shared material library](MATERIALS.md#save-and-reuse-materials) now stores immutable versions independently of designs, supports search and review and price filters, and handles conflicting saves. [Temperature tables](TEMPERATURE.md) now support interpolation, peak drift checks, specific heat integration and two uncertainty models. [Supplier quote checks](MATERIALS.md#check-a-supplier-quote) cover issue date and inclusive expiry. Authenticated roles remain open.

1. Separate substance, formulation, commercial grade, processing route, lot and individual coupon.
   1. Record mass or atomic basis, ranges, balance element, impurities and detection limits. Reject impossible ranges. Keep unknown fractions visible.
   2. Track temper, cure, grain direction, surface finish, coating stack, moisture history and manufacturing tolerances.
2. Store density, expansion, conductivity, heat capacity, strength and optical constants with units, temperature, direction, frequency or wavelength, uncertainty and test method.
   1. Preserve the original measurement and normalized value. Require a source revision, page or table, license and reviewer.
   2. Interpolate only across supported intervals. Flag a phase change, incompatible treatment or out-of-range request. Never infer qualified properties from composition alone.
3. Start with two accessible grades and one optical window. Import CSV into a preview with per-row diagnostics. Test duplicates, decimal formatting, incompatible units, and a withdrawn record.

### 2.2 Affordability and evidence · sprints 2–4

1. Model pack size, minimum order, usable stock, kerf, waste, shipping, machining and reuse. Separate cash due today from per-part cost.
2. **In progress.** Quote dates, expiry and frozen purchase dates are implemented for single-pack USD estimates. Add currency conversion, region, availability and alternate suppliers. Test a design requiring one additional pack.
3. Freeze evidence with the design. Export a bill of materials and mark unpriced choices incomplete. Verify a later catalog edit leaves the historical decision unchanged.

**Exit.** A second builder replaces example prices with two local quotes and reconstructs the ranking. Unsupported data cannot win by silently becoming zero.

## 3. Camera, optics and physical evidence

### 3.1 Optical stack · sprint 3

1. Reproduce the [reference camera](CAMERA.md). Map lens, spacer, window and sensor to an assembly datum. Check decenter, tilt, axial clearance and differential expansion.
2. Source wavelength-dependent index and transmission. Separate phase and group index. Add dispersion and temperature coefficients only over measured intervals.
3. Compare paraxial focus with RayOptics and circular-aperture diffraction with POPPY. Record aperture, wavelength, pixel pitch, sampling, field angle and grid convergence.
4. Propagate correlated tolerances through mass, alignment and cost. Compare a linear estimate with seeded sampling. Report distributions and missing correlations.

### 3.2 Bench protocol · sprint 4

1. Select a safe ground demonstration and set a spend ceiling before ordering. Record as-built dimensions, mass, fixtures, instrument calibration and resolution.
2. Predeclare expected drift, test temperatures, dwell conditions and residual tolerance. Repeat measurements through heating and cooling. Record humidity and repeatability.
3. If resolution exceeds expected movement, report inconclusive evidence. Inspect fixture expansion, gradients and material identity before refitting. Preserve the initial prediction.

**Exit.** Export raw readings, analysis, revisions and an uncertainty statement. Restore on another machine and reproduce both the original prediction and discrepancy.

## 4. Electrical, electronics and communications engineering

### 4.1 Radio and shared revisions · sprints 2 and 5

1. Persist the [radio scenario](RADIO.md) alongside the mechanical revision. Preserve schema version, input units, antenna separation screen, warnings and full solver response. Replay older exports with documented defaults.
2. Replace aggregate losses incrementally with transmit feed, receive feed, polarization, pointing, atmospheric and implementation losses. Prevent double counting. Compare each added loss against the expected dB change.
3. Add cascaded receiver noise figure, antenna temperature, gain compression and oscillator tolerance. Distinguish noise-equivalent bandwidth, allocated width and spectral mask.
4. Save a baseline that succeeds, one that misses margin, and one outside the propagation model. A warning must survive export, reopening and plotting.

### 4.2 Energy and electronics · sprint 5, then months 4–6

1. Start with the [power reference](POWER.md). Define modes for sleep, acquisition, imaging, downlink and eclipse. Integrate piecewise loads and split at every transition.
   1. Reproduce 6 W for eight minutes as 0.8 Wh. Change bus voltage and check current while preserving ideal energy.
   2. Add illumination angle, panel temperature, degradation, converter efficiency, battery capacity and reserve. Separate peak current, depth of discharge and minimum bus voltage.
   3. Reject infeasible simultaneous modes and energy creation. Test zero generation, a missed contact, depleted storage and an undersized converter.
2. Compare an ideal battery with a calibrated PyBaMM model. Record chemistry, state of charge, discharge rate and thermal boundary conditions. Include data validity and aging limits.
3. Add PCB and circuit studies through a sandboxed SPICE adapter. Begin with an RC step and resistive divider, then regulator transient, copper loss and component derating. Limit execution time and memory. Compare a measured voltage trace with the predicted envelope.

**Exit.** Integrate a full orbit without violating charge or energy balance beyond a documented tolerance. Show both peak and cumulative violations, their timestamps and responsible loads.

### 4.3 Antennas and wave simulation · months 4–9

1. Import measured Touchstone data with frequency units, complex reference impedance and calibration plane. Test open, short, matched and lossy reference networks with scikit-rf. Flag extrapolation and passivity violations.
2. Add directional gain, polarization, orientation and array geometry. Normalize integrated radiated power. Compare a single radiator, a two-element array and a measured pattern before accepting phased-array sweeps.
3. Evaluate a full-wave Maxwell solver separately.
   1. Specify geometry, dispersive permittivity, permeability, conductivity, excitation, boundary conditions, mesh and time step.
   2. Start with plane-wave reflection at an interface and an empty cavity resonance. Compare analytical predictions, refine the mesh twice and quantify boundary reflections and energy residuals.
   3. Record compute and memory cost. Publish where the reduced link model disagrees. Require independent review before using a field result in feasibility decisions.
4. Add electromagnetic compatibility studies for coupling, return paths, conducted noise and shielding. Track measurement bandwidth, probes and uncertainty. Keep laboratory compliance evidence separate.

### 4.4 Signals, ground stations and scheduling · months 4–9

1. Extend the seeded BPSK reference to sampled pulse shaping, matched filters, timing and carrier offsets. Compare theoretical and measured error rates with confidence intervals. Report sample size for zero observed errors.
2. Add QPSK, coding rate, interleaving, packet overhead, acquisition and retransmissions. Compare useful payload bytes with raw throughput and buffer occupancy.
3. Propagate a published orbit with SGP4 and Astropy. Record element epoch, time scale, coordinate frame, Earth orientation data and station elevation mask. Verify rise, peak, set and signed Doppler against an independent ephemeris.
4. Integrate margin, visibility, antenna pointing, battery and storage over a pass. Test overlapping station windows and missed acquisition. Require explicit spectrum and operational review outside the simulator.

**Exit.** A schedule can explain why a contact with positive instantaneous margin still misses its data or power objective.

## 5. Space environment, chemistry and structures · months 4–9

### 5.1 Materials in service

1. Attach vacuum outgassing records with conditioning, total mass loss and collected volatile condensable material. Track witness plates and optical contamination separately from bulk mass loss.
2. Add atomic oxygen exposure, UV dose, thermal cycling, corrosion and coating adhesion. Record coupon geometry, fluence, spectrum, duration and uncertainty. Block comparisons across incompatible exposure conditions.
3. For electronics, separate accumulated ionizing dose, displacement damage and single-event observations. Store device lot, bias, temperature, shielding geometry and source. Missing test coverage remains unknown.
4. Evaluate Cantera and PyCalphad against a reviewed equilibrium dataset. Freeze composition basis, phase set, database rights and validity interval. Compare with measured phase or property data before recommending processing conditions.

### 5.2 Thermal and mechanical simulation

1. Start with a lumped thermal balance. Include solar absorption, planetary infrared, albedo, internal heat, conduction, radiation and eclipse transitions. Check a closed insulated case and radiative equilibrium.
2. Couple electronics waste heat to spacer temperature, optical drift and detector noise. Integrate temperature-dependent expansion over the supported interval. Compare with a constant-property limit and a measured trace.
3. Use Gmsh and PyVista to check units, element quality, normals and volume. Add scikit-fem displacement and eigenfrequency examples. Verify reactions, independent beam solutions and convergence with mesh refinement.
4. Add tolerance stack, fastener preload and vibration cases only after reviewing loads and boundary conditions. Require a documented residual and sensitivity to uncertain supports.

**Exit.** One measured coupon, a thermal trace and one structural benchmark are reproducible. Preserve failed convergence as an explicit result.

## 6. System integration and optimization · months 7–12

### 6.1 Shared mission model

1. Define assembly IDs, coordinate transforms, time bases and interfaces for mass, energy, heat, pointing and data. Detect cycles. Give coupled iterations a convergence norm, tolerance and iteration cap.
2. Compose observation, storage, downlink and recharge. Reconcile start and end energy, generated and lost data, peak currents and time spent outside temperature limits.
3. Use OpenMDAO to exchange subsystem quantities. Use Pint at boundaries. Compare two payloads on the same bus and document any changed assumptions.
4. Preserve engineering dimensions when exporting CAD. Round-trip axis orientation, length units, mass and assembly placement. Keep rendering meshes separate from analysis meshes.

### 6.2 Optimization and uncertainty

1. Use SALib on bounded independent factors. Record when correlations invalidate that assumption. Compare first-order rankings against controlled perturbations.
2. Use pymoo for cost, mass, drift and usable data trade-offs. Reject candidates with missing mandatory evidence. Validate against exhaustive enumeration of a small discrete catalog.
3. Replay selected designs outside the optimizer. Distinguish nominal feasibility from uncertainty intervals that cross a limit. Record seeds and evaluation counts.

**Exit.** A second team can reproduce two payload studies and identify which material, contact or electrical constraint changed the ranking.

## 7. Developer workspace, operations and release

### 7.1 Reproducibility · sprints 1–6

1. Extend Developer with a parameter dictionary, equation references, residuals, revision differences and links to archived test artifacts. Include keyboard navigation, dark and light themes and small-screen tests.
2. Define a worker contract with input schema, version, CPU and memory limits, progress, cancellation, checkpoint and artifact checksums. Keep standalone package examples visibly distinct from design results.
3. Test interrupted runs, retry idempotence and database restoration. Inspect imported archives for paths, schema versions and size limits. Record named-volume backup and rollback procedures.
4. Pilot with three independent builders. Require at least two to finish without help and zero erroneous final classifications. Record time, cost, confusion and failed test cases. Repeat affected tasks after fixes.

### 7.2 Continuous workloads and rented compute · after the pilot

1. Profile representative CPU runs before buying GPU time. Compare hardware using wall time, result agreement, memory, total job cost and restart behavior. Consider WebAssembly only for measured browser bottlenecks.
2. Run a 24-hour queue test including cancellation and worker loss. Alert on stale jobs, storage pressure and cost ceilings. Estimate peak Docker build space before parallel builds. Shut down idle rented workers.
3. Evaluate source-grounded extraction using the [AI protocol](AI_EVALUATION.md). Require traceable citations and human review for imported properties. Defer fine-tuning until repeat failures justify its cost.
4. Before multi-user hosting, verify project isolation, authorization, audit history, retention and restore procedures. Keep private designs off external runners unless specifically authorized.

### 7.3 Release decision

| Failure | Owner | Required action |
|---|---|---|
| Proof, unit or reference mismatch | Simulation | Stop release, preserve failing input, bisect change and review affected revisions |
| Missing evidence, stale price or conflicting measurements | Materials | Withdraw affected classification, retain provenance and request independent review |
| Divergence or unresolved uncertainty | Simulation | Return an inconclusive result with residuals and next measurement |
| Corrupt export, inaccessible warning or lost revision | Web and platform | Block release and reproduce on a clean installation |
| Budget or compute overrun | Platform | Stop optional jobs, checkpoint recoverable work and re-estimate scope |

**Beyond year one.** Extend telescope assemblies and spacecraft subsystems individually after assigning a reviewer, reference problem, validation budget and clear operating envelope. Treat flight qualification, regulatory approval and launch readiness as separate processes.
