# Workbench implementation and assumptions

[Numerical reference](CAMERA.md) · [Verification](VERIFICATION.md)

## Design model

A builder can vary the annulus, choose or enter stock, examine cost, mass and signed axial movement, and save a replayable comparison. The axisymmetric-8 solver uses [whole-pack purchasing](MATERIALS.md#compare-supplier-orders) and shared costs per order. The single-part default without pack terms retains the original one-pack estimate. Reject invalid geometry, flag unavailable evidence separately, and evaluate limits on unrounded values. Keep signed displacement and compare its magnitude. Display motion in the results rather than exaggerating it in the drawing.

The simulation owns numerical outputs. The browser owns draft inputs and creates a mesh only from valid dimensions. The API accepts canonical units explicitly encoded in field names. Save a full, immutable JSON revision containing stock, limits, inputs, timestamp, solver version and computed results. When reopening, recompute using the current engine and retain the original snapshot for export. PostgreSQL is the Compose store. SQLite is a single-machine development fallback. This is a trusted local workspace with shared history.

## Validation gates

1. Check the original three examples, contraction, exact limits, missing values, extreme inputs and dimensions independently of the browser. Test a binary composition with known mass and atomic fractions. Do not infer bulk properties from composition.
2. Test edits, comparison selection, creation of local stock, revision recovery, file export, invalid input and graphics fallback. A delayed response may never replace a newer calculation.
3. Exercise a clean Docker build, check service readiness and repeat a saved revision read after restart. Record actual failures separately from planned checks.
4. Before use for purchasing, replace illustrative values with dated supplier evidence, account for cutting, minimum orders and tax, and independently review the worksheet. Before qualification, validate the physical setup and integrated optics.

## Optical materials

The [camera window guide](GLASS.md) describes the new solid geometry, catalog and model boundaries. A reproducible extraction from two pinned workbooks supplies 12 grade records. The API checks optical records against the bundled reference and permits a user price. The chemistry editor suggests molar masses for 81 elements. Temperature bounds gate the mechanical calculation, and manual data can define a linear CTE.

The glass calculations are first-order estimates. They exclude thermal coupling and full ray tracing.

## Developer tools and themes

The [Developer workspace](DEVELOPER.md) introduces constraint margins, Pareto filtering, parameter sweeps, a JSON validation console and a research index. The materials catalog stays unchanged. Controls support dark and light palettes with persistent browser preference. The 15 project pages were read for capability discovery only.

Run `python tests/developer.py` using the same Playwright environment as the workbench smoke test. It checks both theme overrides, feasibility downloads, sweep execution, numerical sample application, JSON validation, report replay, source filtering and a narrow viewport. It does not create revisions.

## Rust calculations and communications

The [Rust core](ENGINE.md) shares material and optical calculations with the design API through PyO3. The Python reference path supports parity testing. The [radio service](RADIO.md) models a one-way link and estimates electrical demand. Radio cases currently persist in browser storage and JSON. The offline worker checks exported results independently.

See the [spacecraft power budget](POWER.md) for a separate worked example. Full-wave fields, circuit simulation and electromagnetic compatibility testing remain outside the current analytical model.

## Traceable custom stock

Custom stock accepts an optional provenance object. A recorded grade requires a condition, document reference and source. A lot requires a supplier. A dated quote requires a supplier, a valid ISO calendar date and a price, including an explicit zero for free stock. The source field holds the document title or location and test conditions. Keep confidential supplier information out of shared exports.

The record is stored inside each revision. Existing designs without provenance still work. The [purchase date and supplier quote](MATERIALS.md#check-a-supplier-quote) determine whether a price is usable. Source reviews are self-reported. A new price needs a new revision to preserve the historical decision.

## Material measurement evidence and uncertainty

The axisymmetric-3 solver accepts separate density and expansion evidence inside a custom stock's provenance. Each entry records a citation, method, conditions, usage terms, optional direction and optional standard uncertainty. The stock supplies the nominal value and unit. Update the evidence when editing the value. The software cannot verify a citation, enforce free-text usage terms or establish that the method was appropriate. Use the numeric CTE temperature interval to constrain operating temperatures.

For fixed dimensions and temperature, the one-standard-deviation contributions are

- Mass in g from density uncertainty in g/cm³ equals volume in mm³ multiplied by density uncertainty and divided by 1,000.
- Drift in µm from constant CTE uncertainty in µm/(m·K) equals length in mm multiplied by the absolute temperature change in K and CTE uncertainty, divided by 1,000.

For a 20 mm spacer over 40 K, a CTE uncertainty of 1.5 µm/(m·K) contributes 1.2 µm. A nominal drift of 18.4 µm with a 19 µm limit therefore lacks margin at one standard deviation. The workbench labels the row incomplete, and Developer excludes it from the feasible Pareto set. An already exceeded nominal limit remains exceeded. Nominal margins and sweep values remain available for diagnosis.

Blank uncertainty stays unknown. Explicit zero is distinct. Legacy designs retain nominal checks. The legacy two-endpoint CTE format needs an endpoint covariance model before uncertainty propagation is supported. Outside the supplied interval both drift and its uncertainty remain unknown. This screen omits geometry, temperature, correlations and model error. It gives no coverage probability or qualification guarantee.

## Temperature tables in axisymmetric-5

The optional stock field `curve` holds a reference, correlation mode and ordered samples. The [Python evaluator](../services/api/temperature.py) computes the interval mean passed to the existing Rust mass and movement kernel. Curve rows use maximum absolute drift for limits. Scalar and legacy two-endpoint rows retain endpoint checks. Omitting an unused curve from review fingerprints preserves existing reviews. See [inputs, example and limits](TEMPERATURE.md).
