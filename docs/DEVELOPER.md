# Developer workspace and feasibility review

This intermediate milestone adds tools for inspecting the current spacer and window models. The planned expansion to advanced materials remains separate. Design studies use FastAPI. [Radio & power](RADIO.md) uses a separate Rust service. No GPU or internet connection is needed after setup except when opening references or refreshing the research survey.

## Reproduce a trade study

1. In Workbench, reset to the example if you have saved your current draft. Select the illustrative aluminum spacer. Choose **Developer → Feasibility**.
2. Check the mass headroom of about 2.26 g, drift headroom of 6.6 µm and cash headroom of $14. The polymer exceeds the movement limit by 31 µm. Steel exceeds the mass limit by about 24.21 g. Download **Report** for the full inputs and results.
3. In **Parameter sweep**, use the default −80 to +80 K with 33 evenly spaced samples. **Run sweep** returns 21 samples inside all limits. The −50 K and +50 K samples pass, while ±55 K do not. The exact drift boundary for these assumptions is 25 / (20 × 23 / 1,000) ≈ 54.35 K in magnitude. The sampled interval alone cannot establish the behavior between samples.
4. Move the sample slider to see signed movement or switch to mass. Apply a sample to the draft or download CSV for external analysis. Save the baseline JSON alongside the CSV to retain assumptions.
5. In **API console**, paste the exported JSON or an individual design. **Validate & run** sends only the inputs through the current solver. Outputs in pasted files are ignored. **Apply to workbench** replaces the draft. Use **Save revision** separately for persistence. The console submits data to a fixed route and never executes user code.
6. Use **Research** to filter the methods below. The theme control in the navigation bar follows system appearance until explicitly toggled. A saved choice persists in browser storage on the same origin.

## Numerical contract

- POST `/api/inspect` accepts a Design. The result augments each comparison row with margins in grams, micrometers and USD in that order. For drift the demand is absolute movement. Missing values remain null. Zero margin meets a limit. Full precision drives decisions.
- The Pareto front contains eligible rows that are undominated on mass, absolute movement and cost. A competing row dominates if it is at least as good on every objective and strictly better on one. Exact ties stay eligible together. The solver returns zero-based competing row indices in `dominated_by`. Candidates with a missing required input or a violated constraint are excluded. The comparison uses at most 30 materials and checks all pairs.
- POST `/api/studies` accepts design, parameter, low, high and count. Choose delta_k, start_c, outer_mm or length_mm. Both endpoints must be valid and increasing. The service evaluates 2–101 points including endpoints. It reports the selected stock at each point and retains evidence gaps, including unavailable drift outside measured ranges. No solver extrapolates across missing CTE intervals.
- GET `/api/schema` returns OpenAPI JSON. GET `/api/health` includes a database check. The Developer connection indicator refreshes every 30 seconds.
- Passing this screen cannot certify a material or establish supply, optical quality, strength or readiness for flight. Study ranges are hypothetical. The default starter values remain illustrative. The API and revision database are for trusted local access.

## Web survey and investment order

The [scraper](../tools/survey.py) reads public project descriptions and current release headings from 15 PyPI HTML pages. Run `python tools/survey.py` to revisit the listings. It does not install packages or execute scraped content. The [reviewed snapshot](../apps/web/app/survey.json) links each release. Recheck version, maintenance, license, wheel availability, usage restrictions and scientific performance before adoption. The integration ideas and estimates are project judgments. The [scientific worker](ENGINE.md) now exercises all 15 packages. The Research tab shows a saved reference run. Run the worker on an export for design-specific checks.

**Short experiments first.** Pint and uncertainties would make the existing workflow safer to extend. Mixed units and measurement error affect every downstream model. Begin with a single geometry importer and an analytical uncertainty example. For sensitivity work, start from the exact one-variable checks above. Add SALib when legitimate distributions and bounds exist. Keep a finite Pareto comparison as a reference for any later optimizer.

**Specialist models after evidence.** RayOptics and POPPY offer two distinct tests of the current camera model. A ray model needs a lens prescription. A diffraction model needs a wavelength, pupil and sampling check. Meshing, structural analysis and visualization form a separate chain. Keep large native dependencies isolated in optional worker images. Postpone coupled optimization until results are independently repeatable.

**High-cost research.** Electrochemical and thermochemical predictions require experimentally supported parameters. Phase equilibria require a thermodynamic database with appropriate rights. Orbital positions need timestamps, accurate frames and separate illumination logic before driving thermal loads. Avoid connecting predictions to other modules until their test cases hold.

Estimates assume one experienced contributor and a working reference problem. Low means 1–3 developer days, medium 1–3 weeks and high at least four weeks. Data acquisition, physical validation and production support are additional.

| Candidate and source | Method and potential application | Effort | Minimum demonstration |
|---|---|---|---|
| [uncertainties 3.2.3](https://pypi.org/project/uncertainties/3.2.3/) | **Uncertainty propagation** · Estimate the uncertainty of mass from independent or correlated dimensional errors. | Low | Check the linear approximation against the exact derivative of annular volume. |
| [Pint 0.26.2](https://pypi.org/project/pint/0.26.2/) | **Dimensional analysis** · Normalize unit-bearing quantities before calculation. Distinguish temperature differences from absolute offsets. | Low | Check millimeters against meters and reject watts entered as energy. |
| [SALib 1.6.0](https://pypi.org/project/salib/1.6.0/) | **Sobol indices** · Separate the share of output variance due to each input from effects involving interactions. | Medium | Define independent input distributions and recover known indices on an additive model. |
| [pymoo 0.6.2](https://pypi.org/project/pymoo/0.6.2/) | **Multi-objective search** · Search many design variables for non-dominated combinations of mass, motion and cost. | Medium | Benchmark against the exact finite frontier in Feasibility and record seed sensitivity. |
| [rayoptics 0.9.12](https://pypi.org/project/rayoptics/0.9.12/) | **Geometric ray tracing** · Trace rays through sequential surfaces to predict focal position away from the paraxial limit. | Medium | Approach the window equation at small angles with a known prescription. |
| [poppy 1.2.1](https://pypi.org/project/poppy/1.2.1/) | **Point spread function** · Propagate a wavefront through a pupil to estimate the diffraction pattern of a point source. | Medium | Recover the Airy first minimum and check stability under finer sampling. |
| [pyvista 0.49.3](https://pypi.org/project/pyvista/0.49.3/) | **Mesh post-processing** · Inspect fields such as displacement on a computational mesh and export reduced results for the browser. | Medium | Verify coordinates and extrema after conversion between mesh and display units. |
| [gmsh 5.0.0](https://pypi.org/project/gmsh/5.0.0/) | **Mesh generation** · Turn parametric solids into tetrahedra for numerical simulation while preserving named boundaries. | Medium | Compare mesh volume with the analytical spacer and check element quality. |
| [sgp4 2.27](https://pypi.org/project/sgp4/2.27/) | **SGP4 propagation** · Estimate orbital position from dated orbital elements for a later eclipse model. | Medium | Check reference epochs and frame conventions before converting coordinates. |
| [astropy 8.0.3](https://pypi.org/project/astropy/8.0.3/) | **Reference frames** · Translate positions between celestial and Earth-fixed frames with explicit observation times. | Medium | Round-trip a known vector and pin the Earth orientation data. |
| [openmdao 3.46.0](https://pypi.org/project/openmdao/3.46.0/) | **Multidisciplinary optimization** · Couple power, heat and optical drift. Subsystems exchange state until residuals converge. | High | Compare a two-node feedback loop to an analytical solution before adding gradients. |
| [scikit-fem 12.0.2](https://pypi.org/project/scikit-fem/12.0.2/) | **Finite element assembly** · Discretize a loaded bracket into small elements and solve for displacement under specified boundary conditions. | High | Recover axial bar extension and show convergence as element size decreases. |
| [pybamm 26.12.1.0](https://pypi.org/project/pybamm/26.12.1.0/) | **Electrochemical cell models** · Resolve battery voltage and temperature under a camera duty cycle using calibrated cell parameters. | High | Match a measured discharge curve before predicting eclipse endurance. |
| [cantera 3.2.0](https://pypi.org/project/cantera/3.2.0/) | **Chemical equilibrium** · Determine the stable species mixture at defined temperature and pressure using a vetted thermodynamic model. | High | Verify elemental balance and a published equilibrium case. |
| [pycalphad 0.12.1](https://pypi.org/project/pycalphad/0.12.1/) | **CALPHAD phase equilibria** · Estimate stable phases of a multicomponent alloy by minimizing Gibbs energy. | High | Obtain a licensed thermodynamic database and reproduce a known binary phase boundary. |
