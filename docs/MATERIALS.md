# Advanced materials library

[Workbench](../README.md) · [Measurement uncertainty](IMPLEMENTATION.md#material-measurement-evidence-and-uncertainty) · [Roadmap](ROADMAP.md)

## What a comparison can establish

| Strength | Remaining limitation | Practical response |
|---|---|---|
| Saved revisions preserve stock, lot, source and measurement context | A citation alone cannot demonstrate quality or independence | Compare the record with a certificate and save the review decision |
| Unknown price and uncertainty remain distinct from zero | An unpriced grade cannot support a procurement decision | Check the pack size, taxes, waste and quote date separately |
| Material uncertainty can disqualify a nominal pass | Geometry, temperature and correlations remain outside the one-standard-deviation calculation | Keep additional margins and verify with a bench measurement |
| Composition limits account for the 100% constraint | A feasible interval does not identify the actual composition of a lot | Obtain a measured assay before making a lot-specific claim |
| Thermal properties can be compared at a reference temperature | A single value gives no evidence for interpolation, phase changes or orbital temperatures | Compare matching conditions and source additional measurements |

## 1. Import a supplier comparison

Open **Workbench → Material comparison → Import CSV**. Choose **Load example CSV**, paste rows or select a UTF-8 file up to 100,000 bytes. The preview sends the data to the configured design API. Use a trusted installation. Click **Preview rows** and check the names, suppliers, prices and units. Correct every error before importing. Import appends to the draft. Save a revision to persist it.

```csv
name,density_g_cm3,cte_um_mk,price_usd,source,grade,condition,reference,supplier,lot,quote_date
Demo alloy,2.70,23,12,"Example table, row 1",Demo A,Annealed,Example p. 1,Sample mill,A1,2025-01-01
Demo polymer,1.18,70,,Example table,Demo B,As received,Example p. 2,,,
```

These rows are illustrative. The format is comma-delimited, with a decimal point and double quotes around fields containing commas. The limit is 30 materials including the existing comparison. Duplicate names ignore case. The preview never updates an existing grade or writes a revision.

| Columns | Rules |
|---|---|
| name, density_g_cm3, source | Required. Density is positive in g/cm³ |
| cte_um_mk, price_usd | Optional expansion in µm/(m·K) and one-pack cost in USD. A blank stays unknown |
| min_c, max_c, end_cte | Supply both endpoints in °C. A linear curve requires both coefficients |
| grade, condition, reference | Supply all three for a traceable record |
| supplier, lot, quote_date | Part of the traceable record. A lot requires a supplier. A quote requires a supplier, price and ISO date |

Use **Edit material** to add property evidence, composition and thermal measurements. JSON preserves the full design. CSV covers the fields in the table only.

## 2. Compare composition limits

Choose **Add material → Use composition ranges**. Select mass or atomic percentages for the entire specification. Enter Mg from 0.8 to 1.2%, Si from 0.4 to 0.8% and Al as balance. The feasible Al interval is 98.0 to 98.8%. An exact assay and a range specification are mutually exclusive. Component names are labels. The program cannot infer that two synonyms refer to the same element.

For a component with declared limits [a, b], sum the minima and maxima of the other components to obtain L and H. Conservation gives the interval [max(a, 100 − H), min(b, 100 − L)]. An optional balance starts with [0, 100]. The sum of minima must be no more than 100 and the sum of maxima at least 100. Individual upper limits may be mutually incompatible. The display shows the feasible interval for each component separately.

The server rejects reversed bounds, duplicate names and impossible totals. No midpoint is assumed, and no atom fractions or bulk properties are inferred from such a specification. Use the exact mass percentage editor for conversion to atomic percentages.

## 3. Calculate thermal diffusivity

Select **Add thermal properties**. Enter conductivity k in W/(m·K), specific heat cₚ in J/(kg·K), a reference temperature and a source. Use density ρ in g/cm³ measured under compatible conditions. Thermal diffusivity is k/(1000 ρ cₚ) in m²/s. For 135 W/(m·K), 2.70 g/cm³ and 1,000 J/(kg·K), the result is 0.00005 m²/s.

This is a scalar point estimate. Match direction for anisotropic material and verify all input conditions. Changing the design temperature leaves the reference measurement unchanged. Heat transfer, contact resistance, boundary conditions and field evolution require separate models.

## 4. Record an independent review

1. Inspect a custom stock with provenance. Compare the source revision, grade, treatment, units, operating interval and supplier evidence with the original documents. Save the current revision.
2. Open **Material evidence → Source review**. Enter the data author, a different reviewer, the decision and the reason. Save a new revision after recording.
3. Enable **Design limits & costs → Require accepted source review**. Unreviewed stock, including built-in examples and catalog glass, becomes incomplete. The reviewer workflow currently covers traceable custom stock. The setting applies to comparisons, Developer studies and Pareto eligibility.
4. Change a reviewed input. The decision becomes stale. Stale and disputed records stay ineligible even with the setting off. Inspect the revised source, record a new decision and save again. An already exceeded limit remains a failure.

This trusted local workflow records a declaration. Names are self-reported. The fingerprint detects changes in ordinary editing and replay, and provides no authentication, signature or protection against deliberate forgery. Separate users, enforced permissions and external evidence verification remain future work. Acceptance alone does not establish flight readiness.

## Reproduction

The [API tests](../services/api/test_materials.py) compare bounds with enumeration and test unit conversion, malformed inputs, old revisions and review invalidation. Run `python tests/materials.py` against Compose with Chromium and Python Playwright installed to exercise the mobile workflow. The [proofs](../verification/Physics.lean) cover the projection identity under conservation and the diffusivity product identity for positive density and heat capacity. They do not establish the correctness of the CSV parser, floating-point rounding or a specific measurement.
