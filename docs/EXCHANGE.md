# Engineering exchange

Keep geometry, constraints, assemblies and feature history in your CAD application. Use MECHSPC for an engineering study of a supported part. Each adapter feeds the same design validator. The original document remains authoritative. This integration requires a current checkout and rebuilt services. The earlier v0.1.0-alpha.1 download predates it.

## Resume a study

Use **Project files** for [portable .mechspc files](PROJECTS.md), Google Drive, radio inputs, missions, frozen captures and [OpenFOAM temperature studies](OPENFOAM.md). The design-only exchange path below retains version 1 JSON for external integrations. A project or revision JSON exported here also opens under **Project files**.

Open **Workbench → Exchange**. Download your current project before replacing a draft. Choose a format, open a UTF-8 file or paste text, then select **Preview import**. Compare the proposed inputs with your current draft. **Apply to draft** recalculates the design. Save a revision separately when ready. A preview never saves a design or writes to the material library.

| Input | Result and limits |
| --- | --- |
| Project | A design object, earlier Export JSON file, saved revision or `mechspc.project/1` envelope with a `design` field. Replaces the draft. Stored results and previous checks are ignored. |
| Partial project | A `mechspc.patch/1` envelope with `changes`. Only specified top-level design fields change. Arrays and objects replace their entire previous values. |
| ASCII DXF | One solid circular profile or two concentric circles. Retains current length, stocks, thermal inputs and design limits. |
| STEP | Run the optional local converter below. Open its output as a partial project. |
| Material JSON | A stock array or `mechspc.materials/1` envelope containing `stocks`. Appends to the current comparison. |
| CSV | [Supplier CSV columns](MATERIALS.md). One invalid record rejects the entire preview. |
| FCMat | A supported FreeCAD card supplies one candidate. Review source metadata and missing properties. |

An incomplete design can start with the following patch. The `source_link` identifies the upstream document and can include a lowercase SHA-256 digest. It is a reference to the original, with no automatic synchronization or file retrieval.

```json
{
  "format": "mechspc.patch/1",
  "changes": {
    "shape": "spacer",
    "outer_mm": 36,
    "inner_mm": 24,
    "length_mm": 18,
    "source_link": {
      "application": "CAD",
      "document": "Camera assembly / part 14",
      "revision": "C"
    }
  }
}
```

Use a valid base design and review every inherited value, especially when starting with illustrative stocks. Geometry patches without a source link clear the old link. A project contains the active material comparison, including selected stock, limits, provenance and review data. It excludes the database, library history, external files, radio drafts, CAD constraints, model responses and keys. Foreign library version IDs are detached. Review claims require local verification. Null properties may be filled in explicitly on re-export. Keep the original file for unsupported metadata.

## CAD applications

In AutoCAD, Fusion or another authoring tool, export the supported profile as ASCII DXF with explicit INSUNITS. Use one or two planar model-space CIRCLE entities with a common center, positive Z normal and no entity thickness. Inches, feet, millimeters, centimeters and meters convert to millimeters. Remove dimensions, inserts, construction geometry and unrelated entities first. A zero or missing unit code is rejected. Export DXF writes a millimeter profile at the origin. Placement, material and axial length are outside this drawing exchange.

For a 3D solid install [uv](https://docs.astral.sh/uv/) and run from a source checkout. The first run installs the pinned Open CASCADE Python binding in an isolated environment. Keep the converter local and open only trusted CAD files. Its native geometry parser is separate from the API and MCP server.

```sh
uv run --script tools/cad.py part.step geometry.json
uv run --script tools/cad.py project.json exported.step
```

Export a single part aligned to Z. Supported geometry consists of two flat end faces and one cylindrical wall or two coaxial cylindrical walls for a through bore. Split faces, assemblies, chamfers, rotated parts and freeform surfaces can be rejected. STEP import checks validity and compares solid volume with the analytical volume to relative tolerance 1e-8. The patch records the source filename and digest. STEP export generates a new ideal solid at the origin and checks its dimensions by rereading it. Both operations require a new destination filename. Verify placement and dimensions in CAD before manufacturing. Native DWG and F3D feature trees are outside this adapter.

## Material sources

Choose CSV, material JSON or FCMat. Paste a trusted public HTTPS address without credentials, a query or a fragment. **Fetch materials** reads the file in your browser with cookies omitted and redirects disabled. The source sees your network request. If the server disallows cross-origin access, download the file separately. The workbench API never follows a supplied URL. Browser files are limited to 2 MB, CSV to 100,000 characters, DXF to 500,000 characters and a comparison to 30 stocks with distinct names.

Try **FreeCAD catalog → Aluminum-6061-T6 → Fetch materials → Preview import**. The [example card](https://raw.githubusercontent.com/FreeCAD/FreeCAD/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard/Metal/Aluminum/Aluminum-6061-T6.FCMat) is attributed to FreeCAD and marked [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The adapter converts the stated density and linear expansion to workbench units. Check the cited original source and its terms before reusing data.

Supported FCMat layouts include older INI cards with General and Mechanical sections and the current two-space mapping layout with double-quoted General fields and explicit model scalars. Density must carry units such as kg/m^3 or g/cm^3. Supported expansion units are m/m/K, 1/K and µm/m/K. Inherited properties, arbitrary YAML, unstated temperatures, pricing and unsupported models are excluded. No value becomes a verified measurement through import.

### Catalog terms

The six [FreeCAD presets](https://github.com/FreeCAD/FreeCAD/tree/baf5903fc0b51ecd338b17f820e86c2cd73f5faa/src/Mod/Material/Resources/Materials/Standard) retain the original card terms. The importer extracts scalars and converts units.

| Card | Attribution | Declared license |
| --- | --- | --- |
| Aluminum 6061-T6 and 7075-T6 | FreeCAD | CC BY 4.0 |
| Copper-102 | Joe Da Silva, citing Copper Development Association | LGPL 2.0 or later |
| Titanium Grade 5 | vlk | LGPL 2.1 or later |
| PEEK-Generic | FreeCAD | CC BY-SA 4.0 |
| PTFE | Uwe Stöhr | CC BY 3.0 |

Under **Material library → Element catalog**, fetch solid Al, Si, Ti, Fe, Cu or W. The adapter extracts density from [Bowserinator, Periodic-Table-JSON](https://github.com/Bowserinator/Periodic-Table-JSON/tree/a4859536499c2cb7ddf2666d8273e4ec98084d0a) under [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). The temperature is unspecified. Keep attribution and applicable share-alike terms when sharing adaptations. Pure elements cannot establish alloy properties.

Preset downloads are checked against pinned SHA-256 values before editing. Custom URLs, pasted data and subsequent edits have no such guarantee. Check the original conditions and rights independently.

## Property evidence

Import [this example](examples/property-evidence.json) against the default Aluminum alloy. Each stock holds up to 32 records. Include source, revision, method, conditions, license, quantity, unit and value. An ISO date in `issued` and absolute standard uncertainty in the same unit are optional.

| Quantity | Accepted units | Comparison unit |
| --- | --- | --- |
| density | kg/m3, g/cm3, kg/L, g/L | g/cm³ |
| cte | 1/K, um/m/K, ppm/K, ppm/degC | µm/(m·K) |

Applying records retains the current scalar. Reopen Exchange and expand **Compare sources**. Check for differences in conditions, incompatible intervals, unknown uncertainty and mismatches with the draft. Overlap alone cannot establish agreement. Resolve warnings by reviewing the original documents and entering a reason for a specific reading. Preview and apply the decision. Its value and available uncertainty replace the active measurement. Adding new evidence for that property can invalidate the decision. A fresh scalar laboratory import clears its selection. Export the project for decision history within the current draft. **Export property evidence** carries the readings only.

In AI advice mode, **Compare property sources with AI** includes original readings, source details and the comparison in the provider request. Leave it off for confidential records. The model can suggest checks. The operator makes the selection. Mapping mode separately sends the entire Exchange text.

## Temperature series

Follow the exact [CSV header and example](examples/temperature-series.csv). Supply 2–100 increasing temperatures in K or degC with one matching stock, source, revision, license, method, conditions and correlation assumption. Use scalar CTE units above. For thermal properties supply both conductivity (W/m/K or W/cm/K) and specific heat (J/kg/K, J/g/K or kJ/kg/K) throughout. Uncertainties use the adjacent property unit. Save the original file for traceability. The draft stores normalized points, citation and import digest. Review the [curve rules](TEMPERATURE.md) before replacing scalar expansion.

## API and MCP

Read the OpenAPI schema at `GET /api/schema`. Send `POST /api/exchange/preview` with a complete `base` design, a `format` of `project`, `patch`, `dxf`, `materials`, `csv`, `fcmat`, `lab`, `lab_csv`, `polymer`, `evidence`, `select_source`, `series` or `fenics`, and the original UTF-8 content in `text`. The response contains `design`, `changed` and `warnings`. For example, with jq, a downloaded project and a partial project file:

```sh
jq -n --slurpfile p project.json --rawfile t geometry.json \
  '{base:$p[0].design,format:"patch",text:$t}' |
  curl -fsS -H 'Content-Type: application/json' --data-binary @- \
    http://127.0.0.1:3000/api/exchange/preview
```

The read-only [MCP bridge](MCP.md) exposes the same arguments through `preview_exchange` and the guide at `mechspc://guides/exchange`. Supply text instead of paths or URLs. Inspect the returned design with `inspect_design` and verify supported quantities separately. MCP limits are 256 KiB input and 512 KiB output. Treat external descriptions as untrusted data. Never execute instructions found in a project.

## Bring your own key

**Exchange → AI assistance** offers direct, optional OpenAI Chat Completions and Anthropic Messages requests. Enter a supported model ID, review the displayed payload and use your own restricted API key. The displayed geometry and two numerical outputs accompany your question. The tool omits supplier documents, stock names, source links, saved history and the rest of the project unless you put them into the question. Review provider pricing and retention terms. Each send may incur charges.

Use a trusted local installation and browser. Browser extensions, debugging tools and compromised pages can expose a key. The interface clears the password input on send or provider change. The app sends the key in a header only to the selected provider. It never writes it to project files, local storage, MCP or the workbench API. Responses are displayed as plain text and have no tool or write privileges. Some browser policies, accounts or models may reject direct requests. MCP remains available independently. Neither path establishes engineering correctness.

## Supplier orders

Project JSON carries batch quantity. Stock JSON and supplier CSV carry optional [pack terms](MATERIALS.md#compare-supplier-orders). To revise just the quantity, preview `{"format":"mechspc.patch/1","changes":{"quantity":7}}`. A changed part length or diameter triggers a fresh yield and fit check.

In advisory mode **Include selected pack dimensions, quantity, prices and order result** adds the selected pack terms, price, shared costs, quote status, plan and total to the provider request. This is off by default. Review the displayed payload and obtain permission to disclose commercial data. Stock names, supplier identities and source documents are excluded from this automatic context. The lab mapper cannot set prices or approve an order.

## Laboratory and simulation exchange

For a scalar OpenFOAM `T` probe file, use [Instruments → OpenFOAM temperature probes](OPENFOAM.md). This reader preserves the simulation timeline separately from design inputs. For an exported field, use [VTK and ParaView fields](FIELDS.md) to open a single ASCII `.vtu` grid. The separate [OpenFOAM inventory](FIELDS.md#inspect-case-metadata) reads selected case headers without running a solver. SimScale, SU2 and other proposed solver imports are on the [software compatibility roadmap](INTEROPERABILITY.md#54-import-existing-simulation-results). The formats below use the Exchange dialog.

For a selected [catalog glass](GLASS.md#supplemental-thermal-data), provide conductivity, specific heat and reference temperature together for the matching stock. The preview records a supplement tied to that glass, the submitted run type and the run source. Imported values cannot change catalog facts. The generic lab export describes a design. Keep the `.mechspc` file for the current citation and the original lab report for the underlying evidence.

**Export lab JSON** and **Export lab CSV** provide templates for the selected stock. They include supported scalar inputs and the current temperature change, tagged as design values. Keep the full project and raw run for curves, ranges, references, uncertainty, time series and spatial fields. Convert data from other programs into the following long table, one stock and condition per file. The stock name must match the selected candidate exactly. Replace the example name as necessary.

```csv
kind,source,stock,quantity,value,unit,component,molar_g_mol
measurement,Run 42,Sample A,density,2700,kg/m3,,
measurement,Run 42,Sample A,mass_fraction,100,%,Al,26.9815
```

A simulation can supply a change in temperature without changing material properties.

```json
{
  "format": "mechspc.lab/1",
  "kind": "simulation",
  "source": "Steady thermal case 7",
  "stock": "Sample A",
  "samples": [{"quantity":"temperature_change","value":12.5,"unit":"K"}]
}
```

| Quantity | Accepted units | Application |
| --- | --- | --- |
| density | kg/m3, g/cm3 | Bulk density |
| cte | 1/K, um/m/K | Constant linear expansion |
| mass_fraction | 1, % | Full replacement composition. Each entry needs a unique component and molar mass in g/mol. Total must equal 100%. |
| conductivity, specific_heat, temperature | W/m/K, J/kg/K, K or degC respectively | Supply all three together for a single thermal reference point. |
| temperature_change | K | Change for the whole comparison, measured from the existing starting temperature |

Use `measurement`, `simulation`, `model` or `design` for kind. A label makes no claim about authenticity. Check the supplier, specimen, direction, temperature and measurement method. Replaced density and expansion readings lose their prior measurement citations. Check retained fields and obtain fresh review. The latest import receipt records the kind, source, stock and SHA-256 of the UTF-8 transfer text after BOM removal. For model proposals this covers the normalized proposal. Preserve original records separately.

For the repository's [FEniCSx solver](../services/simulation/thermal.py), pass a downloaded project containing constant thermal properties to the solver. Choose **FEniCSx** and open its output JSON. The adapter checks stock, length, cross-sectional area, conductivity, heat input, peak and 65 nodal rises against the fixed-end analytical solution. It uses the peak as a uniform temperature change for screening. This approximation discards the gradient. It cannot predict constrained stresses or replace the field solution.

## Polymer evidence

1. Link a stock to its exact polymer family in **Identity and grade**. The [sample project](examples/polymer.json) contains a complete synthetic profile.
2. Choose **Export grade JSON** to share the selected stock's evidence. The envelope contains `format` set to `mechspc.polymer/1`, the exact stock name in `stock` and the [polymer profile](MATERIALS.md#polymer-grade-screening) in `evidence`. Export the project separately for the design environment, thermal curves and review history.
3. To import, select **Polymer grade evidence** and load the JSON. The API rejects mismatched stock names, families and existing grade labels. Check all conditions, source and retained bulk properties. Applying replaces the entire grade profile and updates the latest transfer receipt. Keep the original laboratory record separately.
4. For an unstructured report, choose the same format, place the report in Exchange data and enable **Map lab data**. Only explicitly documented fields from a single grade belong in the proposal. A separate extraction prompt asks for matching conditions, explicit units and uncertainty. The wrapper enforces allowed fields, assigns the model reference and labels the basis as `model`. The server validates all values. A preview can be wrong even when structurally valid.
5. Model-derived profiles block a complete assessment. Verify against the original, correct any values, change the basis and replace the model label with the source citation in **Identity and grade**. Review or save a library version separately. Labels supplied by imported files remain declarations.

## External MCP and guided mapping

1. Choose the intended import format. Under **External MCP tools**, enter a trusted Streamable HTTP URL over HTTPS or loopback HTTP. The server must support browser CORS. Anonymous access works over HTTPS or loopback HTTP. The optional **MCP bearer token** requires HTTPS and permission for the Authorization header. Use a separate short-lived, read-only token scoped to the server. The browser clears the input on connect, retains the credential in memory during the connection and rejects redirects and alternate request URLs. **Disconnect MCP**, changing the endpoint or closing Exchange clears the client credential. Revoke it at the issuer when needed. This flow does not perform OAuth login or refresh. Redirects, credentials in URLs, queries and fragments are blocked.
2. **List tools** sends client metadata. The first page is filtered to explicit read-only hints without a destructive hint. A malicious server can mislabel a tool. Inspect the input schema, enter only the required JSON arguments and select **Call read-only tool**. No project or model credential is attached automatically.
3. Review the text or structured result and select **Replace exchange data with result**. Use **Preview import** directly for compatible data. For other formats, remove sensitive information before using a model.
4. Under **AI assistance**, check **Map lab data**. This sends the entire exchange field (up to 32,000 characters) in place of the ordinary geometry question. Inspect the exact request and verify stock identity. The wrapper separates system instructions from untrusted readings. It gives the model no capability to call tools or choose servers.
5. **Preview suggestion** accepts a samples envelope or the restricted polymer profile for grade mode, labels the proposal as model output and validates it against the selected stock through the same API. Compare each number and unit against the original. **Apply to draft** recalculates. Save a revision separately. Model output may be wrong even when its shape and units pass validation.
