# Advanced materials library

[Workbench](../README.md) · [Measurement uncertainty](IMPLEMENTATION.md#material-measurement-evidence-and-uncertainty)

## What a comparison can establish

| Strength | Remaining limitation | Practical response |
|---|---|---|
| Saved revisions preserve stock, lot, source and measurement context | A citation alone cannot demonstrate quality or independence | Compare the record with a certificate and save the review decision |
| Unknown price and uncertainty remain distinct from zero | An unpriced grade cannot support a procurement decision | Check the pack size, taxes, waste and quote date separately |
| Material uncertainty can disqualify a nominal pass | Geometry, temperature and cross-property correlations remain outside the one-standard-deviation calculation | Keep additional margins and verify with a bench measurement |
| Composition limits account for the 100% constraint | A feasible interval does not identify the actual composition of a lot | Obtain a measured assay before making a lot-specific claim |
| Thermal properties can be compared at a reference temperature | A single value gives no evidence for interpolation, phase changes or orbital temperatures | Compare matching conditions and source additional measurements |

## Save and reuse materials

1. In **Workbench**, select a row in **Material comparison**. Open **Material library** and check the selected name. **Save to library** stores one stock including its source, measurements, quote, composition and review. A design revision is a separate action.
2. In another design, open **Material library** and search by material name, grade, condition, supplier, lot, source, reference, glass vendor or component. Search matches all words as case-insensitive substrings. Select a review state, set a maximum stock price in USD or choose **Only priced materials**. A zero price is included. Missing prices never satisfy a price filter. Shared build costs are separate.
3. Choose **Add to design**. If the comparison already includes the same name, use **Replace in draft** and confirm. Replacement discards unsaved edits to that row only. The comparison accepts up to 30 stocks. The library can contain more and shows eight matches per page.
4. To revise a record, edit the draft and save to the library again. A changed record with the same case-insensitive name prompts you to confirm the next version. Use a distinct name to keep two suppliers or lots side by side. Repeating an unchanged save returns the current version.
5. Search lists only the latest version of each name. **Versions** lists previous snapshots even if a newer quote no longer matches a filter. Check the date, price and review before reusing an older version. Restoring a version into a draft leaves the library and saved designs unchanged.

**Storage and access.** The library is shared across the installation, with PostgreSQL in Compose and SQLite by default for the standalone API. Back up the database before upgrades. Startup creates the material table alongside existing design revisions. Existing designs enter the library only when their stock is explicitly saved. All local users have access to stored versions. Changes append versions and no deletion interface is provided. Avoid entering confidential records on a shared installation.

A design stores the stock values plus the originating library ID and version. This identifies the starting point even after draft edits. Replaying a design never fetches newer material values. A library reference alone does not invalidate a review. Edits to the reviewed data still do. Earlier reviews remain historical declarations, including when a later version is disputed.

### Library API

| Request | Behavior |
|---|---|
| `POST /api/materials` | Send `stock` and `expected_version` (default 0). A new version returns 201. Identical current data returns 200. Conflicts return 409 with `detail.latest`. Inspect that snapshot before resubmitting with its version |
| `GET /api/materials` | Returns `items` and `more`. Optional parameters include `q`, `status`, `priced`, `max_price`, `limit` (1–50) and `offset` |
| `GET /api/materials?history=<id>` | Supply the ID of any version to retrieve that name’s history, newest first. For the full history omit all filters and page until `more` is false |

[Database tests](../services/api/test_library.py) cover restarts, legacy revisions, review integrity, filtering and simultaneous updates. The [browser test](../tests/library.py) writes two illustrative stock versions. Use a disposable installation.

## 1. Import a supplier comparison

Open **Workbench → Material comparison → Import CSV**. Choose **Load example CSV**, paste rows or select a UTF-8 file up to 100,000 bytes. The preview sends the data to the configured design API. Use a trusted installation. Click **Preview rows** and check the names, suppliers, prices and units. Correct every error before importing. Import appends to the draft. Save a revision to persist it.

```csv
name,density_g_cm3,cte_um_mk,price_usd,source,grade,condition,reference,supplier,lot,quote_date,quote_valid_until
Demo alloy,2.70,23,12,"Example table, row 1",Demo A,Annealed,Example p. 1,Sample mill,A1,2025-01-01,2025-01-31
Demo polymer,1.18,70,,Example table,Demo B,As received,Example p. 2,,,,
```

These rows are illustrative. The format is comma-delimited, with a decimal point and double quotes around fields containing commas. The limit is 30 materials including the existing comparison. Duplicate names ignore case. The preview never updates an existing grade or writes a revision.

| Columns | Rules |
|---|---|
| name, density_g_cm3, source | Required. Density is positive in g/cm³ |
| cte_um_mk, price_usd | Optional expansion in µm/(m·K) and one-pack cost in USD. A blank stays unknown |
| min_c, max_c, end_cte | Supply both endpoints in °C. A linear curve requires both coefficients |
| grade, condition, reference | Supply all three for a traceable record |
| supplier, lot, quote_date | Part of the traceable record. A lot requires a supplier. A quote requires a supplier, price and ISO date |
| quote_valid_until | Optional inclusive expiry date in YYYY-MM-DD format. Requires a quote date on or before expiry |

Use **Edit material** to add property evidence, composition and thermal measurements. JSON preserves the full design. CSV covers the fields in the table only.

### Check a supplier quote

In **Design limits & costs**, enter a **Purchase date**. Each priced item needs a supplier, a quote date and a **Valid through** date covering that day. Both boundaries count. For the sample alloy, January 1–31, 2025 gives $12 for one pack plus $24 shared costs. December 31 is too early and February 1 is too late. The unpriced polymer remains incomplete on every date.

Leave the purchase date empty for exploratory estimates. A quote with an explicit expiry always needs a purchase date. The solver uses the saved date, never the server clock. Older stock with no expiry can still be estimated. The library price filter searches recorded pack prices independently of the design date.

Unsupported costs have no numerical margin and cannot dominate another candidate in Developer. The original price remains visible in the evidence. Editing expiry invalidates a prior review. Saved revisions preserve the dates, price and computed decision. Use the batch model below to compare the cost of supplying the same quantity.

### Compare supplier orders

Open the [seven-spacer project](examples/procurement.json) through **Exchange → Project or saved revision → Preview import → Apply to draft**. Open **Procurement** and select **Preview order**. Both offers are illustrative estimates for seven identical 20 mm spacers. They share an $85 order budget and a $24 shared charge. The mass and movement limits apply per part.

| Order measure | Mill A | Mill B |
| --- | ---: | ---: |
| Bar length / usable length | 100 / 96 mm | 160 / 156 mm |
| Parts per bar | 4 | 7 |
| Purchased / opened | 3 / 2 | 1 / 1 |
| Trim plus kerf | 15 mm | 11 mm |
| Remnants in opened bars | 45 mm | 9 mm |
| Purchased volume in finished parts | 14.77% | 27.69% |
| Material | $36 | $15 |
| Shipping + setup | $11 | $18 |
| Machining | $14 | $21 |
| Total including shared charge | **$85** | **$78** |
| Cost per part, rounded | $12.14 | $11.14 |

Mill B costs more per bar but fills the order with one bar. Mill A's minimum purchase leaves one whole bar unopened. Try changing the part length to 22 mm. Mill B now yields six parts per bar and needs a second bar. The cost ranking reverses. Developer sweeps recompute the cut plan at every point.

**Enter offers.** Use one uniquely named stock per offer. In **Import CSV**, try **Load supplier example**. In **Procurement**, enter batch quantity, select an offer and enable **Use pack terms**. Preview before applying each edit. Applying selects the offer and sets quantity for the entire comparison. Saving a revision and updating a library version are separate actions. Changing a price or pack term makes a previous stock review stale. Verify supplier availability, charges and manufacturing feasibility independently.

**Input contract.** A design's `quantity` defaults to 1. It and `minimum_packs` are integers from 1 to 1,000,000. The stock's `price_usd` is per pack. One pack is a uniform round bar or tube. Use all nine fields in a nested `pack` object in JSON or as flat supplier CSV columns. Explicitly enter zero for waived charges. An absent pack preserves the historic one-pack estimate for a single part. Multiple parts require terms for each candidate to have a known cost.

| Fields | Meaning |
| --- | --- |
| `bar_length_mm`, `bar_outer_mm`, `bar_inner_mm` | Length, outside diameter and bore. Use zero bore for a solid. Stock must contain the final section. |
| `trim_mm`, `kerf_mm` | Combined end trim per opened bar and allowance per finished part, including its final cut. |
| `minimum_packs` | Minimum purchase, including unopened stock. |
| `shipping_usd`, `setup_usd`, `machining_usd` | Shipping and setup once per order, machining once per part. |

**Calculation.** Yield is the whole number of part lengths plus cut allowances that fit after trim. Round quantity divided by yield up to obtain the number of bars opened. Purchase the larger of that number and the supplier minimum. Total USD equals purchased packs × pack price + quantity × machining + shipping + setup + shared costs. The budget check uses the total before presentation rounding. A bad fit, zero yield, missing terms or an unusable price prevents a numerical cost margin. Physical yield can still be available when a price is missing.

Cut loss counts axial trim and kerf only. Total remnant length sums potentially separate offcuts. Volume utilization divides finished volume by all purchased stock volume, including unopened packs. Unused volume can include reusable stock and machined material. The model assumes concentric cuts and identical parts. It omits mixed nesting, inventory credits, taxes, customs, exchange rates, tool life, processing failures and delivery schedules. The Lean physics checks do not certify prices or supplier data.

## 2. Compare composition limits

Choose **Add material → Use composition ranges**. Select mass or atomic percentages for the entire specification. Enter Mg from 0.8 to 1.2%, Si from 0.4 to 0.8% and Al as balance. The feasible Al interval is 98.0 to 98.8%. An exact assay and a range specification are mutually exclusive. Component names are labels. The program cannot infer that two synonyms refer to the same element.

For a component with declared limits [a, b], sum the minima and maxima of the other components to obtain L and H. Conservation gives the interval [max(a, 100 − H), min(b, 100 − L)]. An optional balance starts with [0, 100]. The sum of minima must be no more than 100 and the sum of maxima at least 100. Individual upper limits may be mutually incompatible. The display shows the feasible interval for each component separately.

The server rejects reversed bounds, duplicate names and impossible totals. No midpoint is assumed, and no atom fractions or bulk properties are inferred from such a specification. Use the exact mass percentage editor for conversion to atomic percentages.

## 3. Calculate thermal diffusivity

For multiple temperatures, follow the [curve workflow](TEMPERATURE.md) to integrate expansion and specific heat and check peak drift. For one reference point, use the following procedure.

Select **Add thermal properties**. Enter conductivity k in W/(m·K), specific heat cₚ in J/(kg·K), a reference temperature and a source. Use density ρ in g/cm³ measured under compatible conditions. Thermal diffusivity is k/(1000 ρ cₚ) in m²/s. For 135 W/(m·K), 2.70 g/cm³ and 1,000 J/(kg·K), the result is 0.00005 m²/s.

This is a scalar point estimate. Match direction for anisotropic material and verify all input conditions. Changing the design temperature leaves the reference measurement unchanged. Heat transfer, contact resistance, boundary conditions and field evolution require separate models.

## 4. Record an independent review

1. Inspect a custom stock with provenance. Compare the source revision, grade, treatment, units, operating interval and supplier evidence with the original documents. Save the current revision.
2. Open **Material evidence → Source review**. Enter the data author, a different reviewer, the decision and the reason. Save a new revision after recording.
3. Enable **Design limits & costs → Require accepted source review**. Unreviewed stock, including built-in examples and catalog glass, becomes incomplete. The reviewer workflow currently covers traceable custom stock. The setting applies to comparisons, Developer studies and Pareto eligibility.
4. Change a reviewed input. The decision becomes stale. Stale and disputed records stay ineligible even with the setting off. Inspect the revised source, record a new decision and save again. An already exceeded limit remains a failure.

### Manufacturing history and certificates

Under **Add material** or **Edit material**, enable **Include a traceable stock record** and enter the supplier and exact batch or lot. A grade describes a specification. The lot identifies the stock for which the documents apply.

1. Use **Add process step** to enter the date, operation, facility and record locator. List up to 32 steps in chronological order. For a heat treatment, enter temperature in °C and duration in minutes together. Give separate holds separate rows. Cite the original furnace record for ramps or cooling conditions.
2. Use **Add certificate** to record the issuer, document number, issue date, matching lot, property and a page or document reference. For a certificate covering several properties, add one row per property. Up to 32 entries are supported. A SHA-256 digest is optional. Store the document in your own controlled archive. The app neither retrieves the document nor verifies its issuer or digest.
3. Inspect **Property evidence**. The assessment lists missing values, values alone, property references, measurement records and reported uncertainty. A certificate can be listed even when the numerical value is missing. These labels describe the evidence available for review. They imply no accuracy rating. Check the applicable conditions, direction, test method and uncertainty against the intended use.
4. Save a library version before and after a change. Search for the facility, process record, issuer or certificate number. **Versions** preserves the earlier stock. CSV remains a flat import format. Use the editor or JSON for nested history.

For example, an aging record may specify 160 °C for 120 minutes. If the supplier corrects the duration to 150 minutes, save the correction as a new version. Check whether the material properties still apply. The earlier decision becomes stale on the edited stock.

### Reviewer authentication

Use the [access policy](ACCESS.md) for expiring grants and separate material, calculation and archive permissions. The following static configuration remains available for trusted installations.

By default a trusted local installation records self-reported decisions. A matching fingerprint alone provides no proof of identity. Set the API environment variable `MECHSPC_REVIEWERS` to a JSON object mapping independent reviewer IDs to SHA-256 digests of random bearer tokens. Compose passes it through to the API. IDs are case-sensitive and use up to 80 ASCII letters, digits, underscores, dots or hyphens. Use unique IDs and a different random token per reviewer.

An administrator can generate a credential locally in a private terminal with Python 3. Keep the first line in a password manager and give it only to the assigned reviewer through a secure channel. The second line is the configuration entry. Replace the example ID and combine entries into a single JSON object for multiple reviewers.

```sh
python3 - <<'PY'
import hashlib, json, secrets
token = secrets.token_urlsafe(32)
print(token)
print(json.dumps({"reviewer-01": hashlib.sha256(token.encode()).hexdigest()}))
PY
```

Supply the JSON through the deployment environment or a protected, ignored local .env file. For Compose, recreate the API with `docker compose up -d --force-recreate api`. Keep the service on loopback or use a protected HTTPS deployment. Never commit a token or include it in notes, JSON reports or tickets. To revoke a credential remove or replace its digest and recreate the API. Removing the entire setting restores self-reporting. An empty JSON object rejects review submissions.

In **Source review** enter the reviewer ID, a different data author, decision, notes and token. The browser sends the token only in the Authorization header and clears the token field. Enter it again for **Load authenticated history**. The log returns the most recent 50 decisions for the identical stock, newest first. **Require accepted source review** enforces acceptance in the design. Configured installations treat earlier self-reports as stale. Saved library badges describe the decision at save time. Recalculate to check current standing.

The server checks the credential owner and appends an event to the local database. Only the latest matching event applies. An earlier acceptance cannot override a later dispute. The server checks the event ID and fingerprint against that database when evaluating reviewed stock. Restore the review database with design backups. A copied report alone cannot establish authenticated status elsewhere.

This feature authenticates possession of the reviewer credential. The data author remains self-declared. There is no general account system, independent accreditation check, electronic signature or protection against database administrators changing the log. Restrict access to the workbench, database and backups. Acceptance alone does not establish flight readiness.

## Reproduction

The [API tests](../services/api/test_materials.py) compare bounds with enumeration and test unit conversion, malformed inputs, old revisions and review invalidation. Run `python tests/materials.py` against Compose with Chromium and Python Playwright installed to exercise the mobile workflow. The [proofs](../verification/Physics.lean) cover the projection identity under conservation and the diffusivity product identity for positive density and heat capacity. They do not establish the correctness of the CSV parser, floating-point rounding or a specific measurement.

## Chemical references

Select **Material library → Browse chemical references**. Search by name, formula, CAS number or abbreviation. Exact matches appear first. **Use identity** creates a draft after you provide density and a measurement source. Use a grade-specific name. Edit the stock to add CTE, thermal measurements, purchase evidence and review. Save the version explicitly to share it. Stock with missing expansion or price stays incomplete.

| Collection | Scope |
|---|---|
| Chemicals | 74,174 distinct source identifiers across five input tables, including ions and elements. Formula, reported molar mass and PubChem CID when available. |
| Mixtures | All 90 rows of the bundled source mixture table. Component CAS numbers and separate mass and mole fractions. These are reference compositions, primarily refrigerants and gases. |
| Polymers | 107 family and variant records in the [family index](../tools/polymers.tsv). Some share a repeat unit. Copolymer ratios, fillers, crosslinking, additives and molecular weight distributions are grade-specific. |

These are identity references. The catalog does not cover every polymer, compound or proprietary mixture. A repeat unit is distinct from an entire chain. Only select **Use ideal** for a simple formula whose elemental composition is appropriate for the actual sample. The editor uses the bundled elemental masses. Complex formula notation, unavailable elements and mixtures cannot automatically populate an assay. A supplier's certificate and measured conditions take precedence.

The [builder](../tools/identities.py) reads [chemicals 1.5.2](https://pypi.org/project/chemicals/1.5.2/) under its [MIT license](CHEMICALS-LICENSE.txt). It retains the first named record per CAS from the small PubChem, inorganic, large PubChem, anion and cation tables, in that order. Data is stored in a compressed offline snapshot. The mixture records preserve the source table's references and rounding. Regenerate with `uv run --no-project --python 3.12 --with chemicals==1.5.2 python tools/identities.py` from the repository root. Review changes before distributing a new snapshot.

Use `GET /api/identities?kind=polymer&q=PEEK` for paged lookup. Other kinds are `chemical` and `mixture`. The limit ranges from 1 to 25. The response includes per-kind counts and a filtered total.

## Polymer grade screening

Use the [synthetic PEEK project](examples/polymer.json) with **Exchange → Project or saved revision**. Preview and apply it. Open **Identity and grade** under Analysis. The example uses invented values for software testing. Obtain grade-specific data before evaluating a part.

### Link the correct record

A stock can carry `identity` with `kind` (`polymer` or `chemical`), `key` and an optional `formula`. The same fields in supplier CSV are `identity_kind`, `identity_key` and `identity_formula`. Reference lookup supplies the family code or CAS number. A linked stock remains searchable in the local material library by identifier, supplied formula, grade, conditions and reference.

* Polymer codes are exact and case-sensitive. PE, HDPE, LDPE and UHMWPE all share C2H4. An elemental formula cannot resolve the grade or the polymer structure.
* Chemical links check the CAS format, check digit and presence in the bundled data. Eight long database identifiers remain searchable but cannot serve as standard CAS links. A catalog match alone cannot authenticate a specimen.
* A supplied formula must match the catalog string exactly. Alternative spellings, rearranged formulas and missing family formulas require manual review. Omit the formula when no entry is provided. Mixtures keep their component records.
* An unlinked legacy material retains its original behavior. No grade or thermal limit is inferred from a name. Linking a polymer makes the grade profile necessary for a complete comparison.

### Evaluate the operating path

The optional stock field `polymer` records one grade, its family code, basis, reference, method, test conditions, supported temperature interval and relative humidity interval. Enter a measured glass transition temperature (Tg) and its reported uncertainty in kelvin. Leave evidence unattached when bounds or uncertainty are unknown. A reported degradation onset is optional. A grade must agree with any grade in supplier provenance. A change to the evidence invalidates an earlier stock review.

The operating relative humidity (`humidity_pct`) applies to the entire design. Use a separate study for each environment. Both ends of the temperature path and both humidity boundaries count. The screening margin in kelvin equals **Tg − stated uncertainty − hottest path temperature** using temperatures in °C. The hottest temperature can be the starting temperature during cooling.

| Condition | Decision |
| --- | --- |
| Operating temperature or humidity outside the reported interval | Incomplete. Obtain applicable measurements. |
| Missing humidity, missing grade or model-only evidence | Incomplete. Supply the missing inputs or verify against the original source. |
| Zero or negative Tg margin | Incomplete. Review the material response around or above the transition. |
| Reaching or exceeding reported degradation onset | Exceeded. Check the test method, atmosphere and exposure history. |

For the example, Tg is 143 °C and the stated uncertainty is 3 K. At 45% RH, heating from 20 °C to 120 °C leaves a 20 K margin. Heating to 140 °C triggers review. At 61% RH even the original path is outside the supplied humidity interval. Change the temperature in either direction and inspect **Developer → Parameter sweep**. The CSV export includes humidity and Tg margin. Incomplete or exceeded candidates cannot dominate feasible alternatives.

This screening rule leaves physical calculations visible for diagnosis. It does not model moisture uptake, creep, aging, crystallinity, reinforcement, reaction kinetics, decomposition products or useful life. Tg depends on the method and conditioning. Some polymers are used above Tg. A positive margin alone cannot establish service suitability. The Lean checks cover selected physical quantities separately.

## Compare independent values

Use [property evidence](EXCHANGE.md#property-evidence) to keep competing density and expansion records on one stock. Review units, grade, conditions and uncertainty before selecting a value. Revisit the decision after another import. Use a separate stock for [temperature series](EXCHANGE.md#temperature-series) if the original already has a thermal profile or scalar expansion readings. Check [catalog attribution](EXCHANGE.md#catalog-terms) before distributing imported records.
