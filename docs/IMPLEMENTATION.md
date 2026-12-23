# Milestone 01 · Reproducible material comparison

[Roadmap](PROJECT_PLAN.md) · [Sprint backlog](SPRINT_01.md) · [Numerical reference](CAMERA.md)

## Decisions before implementation

Deliver one complete workflow first. A builder can vary the annulus, choose or enter stock, examine cost, mass and signed axial movement, and save a replayable comparison. The design unit is one purchased pack per build plus shared costs. Reject invalid geometry, flag unavailable evidence separately, and evaluate limits on unrounded values. Keep signed displacement and compare its magnitude. Display motion in the results rather than exaggerating it in the drawing.

The simulation owns numerical outputs. The browser owns draft inputs and creates a mesh only from valid dimensions. The API accepts canonical units explicitly encoded in field names. Save a full, immutable JSON revision containing stock, limits, inputs, timestamp, solver version and computed results. When reopening, recompute using the current engine and retain the original snapshot for export. PostgreSQL is the Compose store. SQLite is a single-machine development fallback. This is a trusted local workspace with shared history.

## Validation gates

1. Check the original three examples, contraction, exact limits, missing values, extreme inputs and dimensions independently of the browser. Test a binary composition with known mass and atomic fractions. Do not infer bulk properties from composition.
2. Test edits, comparison selection, creation of local stock, revision recovery, file export, invalid input and graphics fallback. A delayed response may never replace a newer calculation.
3. Exercise a clean Docker build, check service readiness and repeat a saved revision read after restart. Record actual failures separately from planned checks.
4. Before use for purchasing, replace illustrative values with dated supplier evidence, account for cutting, minimum orders and tax, and independently review the worksheet. Before qualification, validate the physical setup and integrated optics.

## Next increments in priority order

| Increment | Evidence required before starting the next |
|---|---|
| Catalog provenance | Two named grades from independent vendor records with rights, ranges and quotes. An expired quote and out-of-range temperature both produce an explicit gap |
| Chemistry and environment | Composition intervals, moisture conditioning and outgassing records checked against reviewed examples. Unknowns propagate across assembly interfaces |
| Physical comparison | Measurements, calibration and repeatability for the selected spacer. Record the residual between prediction and observed drift |
| Coupled simulation | Reproduce a time-dependent temperature and focus trace with a convergence study before connecting power schedules |
| AI extraction | Establish a manual baseline and a held-out test set before renting GPU time. Require confirmation of each property and unit |

Revisit assumptions after each demo. If the test team cannot obtain verified data, improve the catalog before adding further simulators. No tool should issue a flight qualification decision.

## Status after the first build

The Next.js workbench, Three.js annulus, manual stock entry, mass-to-atomic percentage conversion, FastAPI comparison, JSON export and PostgreSQL revisions run together. A local SQLite path supports development. Default assumptions and limits are in the [camera reference](CAMERA.md). The three illustrative entries are bundled into each new design. No production catalog import is implied.

- All 18 Python tests passed, including signed movement, unknown data, invalid geometry and SQLite recovery. The current Starlette test client warns that its httpx integration is deprecated.
- The production Next.js build and strict TypeScript check passed. Chromium exercised edits, stock switching, composition, save and load, export, mobile width and the fallback section drawing with WebGL disabled.
- Compose built with the Linux CA override. All three services became healthy. A saved example returned byte-for-byte identical revision JSON after stopping and starting the entire stack.
- Outstanding sprint work includes alternate input units, composition ranges, supplier and temperature evidence, source review, user interviews, independent numerical review and a physical prototype. Browser tests cover selected interactions. A keyboard accessibility audit, continuous integration and a second-machine installation are pending.

## Milestone 02 · Optical materials

The [camera window guide](GLASS.md) describes the new solid geometry, catalog and model boundaries. A reproducible extraction from two pinned workbooks supplies 12 grade records. The API checks optical records against the bundled reference and permits a user price. The chemistry editor suggests molar masses for 81 elements. Temperature bounds gate the mechanical calculation, and manual data can define a linear CTE.

Thirty-one tests pass, including geometry validation, range endpoints, contraction, spectral results, reference integrity and the original spacer cases. Browser checks passed against the Docker build with Chromium and with WebGL disabled. An isolated regeneration reproduced both data files byte for byte.

**Remaining work** · Collect dated quotes and batch certificates, validate fabrication and optical assumptions, and test measured thermal and optical responses. Track source revisions independently when adding later catalog versions. The glass calculations are first-order estimates. No thermally coupled ray tracer, commercial qualification or learned property model has been validated.

## Intermediate milestone · Developer tools and themes

The [Developer workspace](DEVELOPER.md) introduces constraint margins, Pareto filtering, parameter sweeps, a JSON validation console and a research index. The materials catalog stays unchanged. Controls support dark and light palettes with persistent browser preference. The 15 project pages were read for capability discovery only.

The production build passed with 45 Python tests and two Chromium workflows. Automated axe-core scans of Workbench, Feasibility, Parameter sweep, API console and Research reported no violations in either theme. This is a partial automated assessment. A full assistive technology audit is still pending.

Run `python tests/developer.py` using the same Playwright environment as the workbench smoke test. It checks both theme overrides, feasibility downloads, sweep execution, numerical sample application, JSON validation, report replay, source filtering and a narrow viewport. It does not create revisions.

## Rust calculations and communications

The [Rust core](ENGINE.md) shares material and optical calculations with the design API through PyO3. The Python reference path supports parity testing. The [radio service](RADIO.md) models a one-way link and estimates electrical demand. Radio cases currently persist in browser storage and JSON. The offline worker checks exported results independently.

Next, connect contact energy to the [spacecraft power budget](POWER.md), add shared revision storage for radio cases and validate against measured antenna and amplifier data. Full-wave fields, circuit simulation and electromagnetic compatibility testing remain outside the current analytical model.

## Traceable custom stock

Custom stock accepts an optional provenance object. A recorded grade requires a condition, document reference and source. A lot requires a supplier. A dated quote requires a supplier, a valid ISO calendar date and a price, including an explicit zero for free stock. The source field holds the document title or location and test conditions. Keep confidential supplier information out of shared exports.

The record is stored inside each revision. Existing designs without provenance still work. Builder-entered metadata never changes bulk properties, feasibility or the optical catalog. A new price needs a new revision to preserve the historical decision. Quote expiry and independent approval remain outside this first version.

## Material measurement evidence and uncertainty

The axisymmetric-3 solver accepts separate density and expansion evidence inside a custom stock's provenance. Each entry records a citation, method, conditions, usage terms, optional direction and optional standard uncertainty. The stock supplies the nominal value and unit. Update the evidence when editing the value. The software cannot verify a citation, enforce free-text usage terms or establish that the method was appropriate. Use the numeric CTE temperature interval to constrain operating temperatures.

For fixed dimensions and temperature, the one-standard-deviation contributions are

- Mass in g from density uncertainty in g/cm³ equals volume in mm³ multiplied by density uncertainty and divided by 1,000.
- Drift in µm from constant CTE uncertainty in µm/(m·K) equals length in mm multiplied by the absolute temperature change in K and CTE uncertainty, divided by 1,000.

For a 20 mm spacer over 40 K, a CTE uncertainty of 1.5 µm/(m·K) contributes 1.2 µm. A nominal drift of 18.4 µm with a 19 µm limit therefore lacks margin at one standard deviation. The workbench labels the row incomplete, and Developer excludes it from the feasible Pareto set. An already exceeded nominal limit remains exceeded. Nominal margins and sweep values remain available for diagnosis.

Blank uncertainty stays unknown. Explicit zero is distinct. Legacy designs retain nominal checks. The legacy two-endpoint CTE format needs an endpoint covariance model before uncertainty propagation is supported. Outside the supplied interval both drift and its uncertainty remain unknown. This screen omits geometry, temperature, correlations and model error. It gives no coverage probability or qualification guarantee.

## Temperature tables in axisymmetric-5

The optional stock field `curve` holds a reference, correlation mode and ordered samples. The [Python evaluator](../services/api/temperature.py) computes the interval mean passed to the existing Rust mass and movement kernel. Curve rows use maximum absolute drift for limits. Scalar and legacy two-endpoint rows retain endpoint checks. Omitting an unused curve from review fingerprints preserves existing reviews. See [inputs, example and limits](TEMPERATURE.md).
