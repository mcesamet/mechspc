# Camera windows and optical glass

## Run a reference comparison

1. Open **Glass library**, search for N-BK7, check the 2 mm window option and add the grade. Start with a 30 mm outer diameter at 20 °C. Enter a 40 K rise.
2. Inspect **Window optics**. The uncoated plate should shift the d-line focus by about 681.43 µm, with 6.99 µm between F and C. The mechanical thickness change is 0.568 µm. These quantities describe different effects.
3. Add S-BSL 7 without changing geometry. Switch between rows and compare the spectral spread, mass and drift. The materials list also retains the starter examples. Without optical data they cannot complete the window assessment.
4. Set the temperature change to 51 K. The endpoint is 71 °C. Both catalog expansion results should disappear. Return to 40 K and enter your own stock price through **Set price**. A missing quote is unknown. A zero quote indicates free stock.
5. Save the design. A revision captures the grade, input values, spectral indices, source, temperature, quote and solver output. Keep a copy of the exported JSON for review. Earlier spacer revisions default to 20 °C when reopened.

## Supplemental thermal data

The catalog supplies density, expansion and refractive indices. For a separate thermal source, select the glass and open its **Inspect** button in the materials table. Expand **Supplemental thermal data**, check **Add thermal properties**, choose the source type and enter conductivity, specific heat, temperature and a citation. Check that the catalog density is appropriate at that condition before using the resulting diffusivity. Apply the data to this copy of the stock. To remove it, clear the checkbox and apply again.

The supplement refers to the exact grade and carries its own source. A [laboratory import](EXCHANGE.md#laboratory-and-simulation-exchange) can supply the same three quantities together. The API still checks every catalog fact, including the original citation. The supplement travels with saved stock snapshots and [portable projects](PROJECTS.md). Changing its citation, source type or values changes the calculation evidence identifier and can invalidate earlier bench comparisons.

**Worked software check.** Open the [synthetic window](examples/synthetic-window.mechspc) through **Project files**. This example combines the catalog N-BK7 record with fictitious conductivity of 1 W/(m·K) and heat capacity of 800 J/(kg·K) at 20 °C. These two values are for a software test only. Dividing 1 by 2,510 kg/m³ and 800 J/(kg·K) gives 4.98008 × 10⁻⁷ m²/s. Expand **Lean** to see eight comparisons. Removing the supplement leaves seven comparisons and a skipped diffusivity check. A missing quote remains unknown in both cases. Arithmetic agreement cannot establish the validity of a citation or a material property.

## Data provenance

The [reference records](../services/api/glasses.json) contain selected numerical facts from two spreadsheets distributed with [opticalglass 2.0.3](https://pypi.org/project/opticalglass/2.0.3/). These are historical catalog values, with no claim about current availability, allowable tolerances, batch composition or supplier approval. The source field identifies the original row. The [regeneration script](../tools/catalog.py) pins workbook SHA-256 digests and checks grade identity and spectral ordering. Full vendor workbooks are excluded.

| Source | Fields used | Interpretation |
|---|---|---|
| SCHOTT.xls, sheet 1 | Glass, Density, alpha −30/70, nF, nd, nC | Density in g/cm³ and mean linear CTE in µm/(m·K) |
| OHARA.xlsx, sheet 1 | Glass, specific gravity, CTEα −30 to +70, nF, nd, nC | Approximate density using 1 g/cm³ reference water. Divide CTE in 10⁻⁷/K by ten |
| [periodictable 2.1.0](https://pypi.org/project/periodictable/2.1.0/), mass module | Symbols and standard weights for 81 elements through Bi excluding Tc and Pm | Numerical suggestions in g/mol for conventional isotopic composition. Review and override for other samples |

An atomic mass suggestion is unrelated to a grade formulation. The library deliberately leaves elemental composition blank. In **Add material**, enter each symbol with correct capitalization and its mass percentage. Atomic percentages use normalized amounts in moles. Do not assume an unknown balance is zero.

Regenerate locally from the repository root with a separate environment. The spreadsheet reader may warn about unsupported print formatting.

```sh
uv venv --python 3.12 .venv
uv pip install --no-deps opticalglass==2.0.3 periodictable==2.1.0 xlrd==2.0.2 openpyxl==3.1.5 et-xmlfile==2.0.0 numpy==2.5.5 pyparsing==3.3.4
.venv/bin/python tools/catalog.py
```

## Models and limitations

- Spacer volume uses a cylindrical annulus. Window volume uses zero bore. Density is held at its nominal value for mass estimation. The visual tint is schematic.
- A fixed CTE is a mean over the documented interval. For custom linear CTE, supply the lower and upper temperatures and corresponding coefficients. The small-strain model integrates the coefficient by evaluating it at the interval midpoint. Movement in µm equals initial length in mm × mean CTE × signed ΔT / 1,000. Both temperature endpoints must lie inside the material bounds. Unbounded manual inputs remain unverified.
- With a normal plane-parallel window in a converging paraxial beam in air, the focus shift is t(1 − 1/n). Evaluate independently at F (486.1 nm), d (587.6 nm) and C (656.3 nm). F–C spread is the difference between the largest and smallest shifts. Abbe number is (nᵈ − 1)/(nF − nC). The normal-incidence Fresnel power fraction at a single uncoated interface is ((nᵈ − 1)/(nᵈ + 1))².
- Optical values always use nominal thickness and reference indices. The model omits temperature-dependent refractive index, tilt, absorption, coatings, finite aperture, mounting stress and aberrations. The rendered glass does not simulate ray propagation. No optical performance threshold is implied by a mechanical or price limit.
- For physical validation, compare measured grade and thickness to the purchase certificate, measure displacement at controlled temperatures, and run a calibrated focus sweep at the three wavelengths. Record uncertainties and discrepancies before recommending a grade.

## Parallel plate stacks

Import the [synthetic stack](examples/camera-stack.json) through Exchange, or add N-BK7 from Glass library and open **Camera and bench**. Set f/4, primary thickness 2 mm with a 0.01 mm tolerance and a second N-BK7 plate of 2 mm with a 0.02 mm tolerance. Use up to seven additional catalog plates. Each thickness must exceed its tolerance.

For parallel surfaces in air the paraxial shift in µm is the sum of 1000 t (1 − 1/n) over plates with t in mm. For each spectral line the worst-case thickness bound adds the corresponding tolerance contributions. The marginal ray uses Snell's law with tan θ = 1/(2N) for f-number N. The ideal circular aperture Airy diameter is 2.44 λN. That transverse diameter and axial focus shift describe different effects.

Use the optional [ordered surface transfer](OPTICS.md) to check every interface in RayOptics and Optiland.

Expect 1362.87 µm of paraxial d-line shift and 13.98 µm F–C spread. The original window panel, mass, thermal movement and cost describe the primary window only. The stack excludes coatings, tilt, powered surfaces, index uncertainty, temperature dependence of index and lens aberrations. Use an optical design tool for imaging performance. See [bench comparison](CAMERA.md#record-a-trial).
