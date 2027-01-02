# Software compatibility roadmap

**Available in the current source build.** Open an [OpenFOAM scalar temperature history](OPENFOAM.md), a [VTK grid](FIELDS.md) and a measurement capture in the same project. Export the grid for ParaView. Phase 8.3 provides [windowed plots and sample inspection](INSTRUMENTS.md#inspect-a-trace) for recordings. Phase 8.4 adds [local archives](RECORDINGS.md), source translation checks and recovery of complete blocks. Phase 8.5 adds [calibration review](CALIBRATION.md). The [synthetic event comparison](EVENT_COMPARISON.md) requires an explicit binding. Physical alignment remains unqualified. For current capabilities, see the [exchange guide](EXCHANGE.md), [scientific workers](ENGINE.md#integration-depth) and [simulation guide](SIMULATION.md).

A useful first test is a motor on a bench. An engineer should be able to open an existing cooling study, select the simulated temperature at a probe and compare it with the sensor at the same position on the housing. A colleague should be able to reopen the project and reproduce the comparison without rebuilding the CAD model.

## 5.4 Import existing simulation results

The first two readers work with local exports without the originating solver installed. The [folder inspector](RESULT_FOLDERS.md) exercises a narrow generic profile for the third transfer. [Solver history](SOLVER_HISTORY.md) supports the fourth transfer for a tested SU2 case and a synthetic temperature table. Broader vendor qualification remains open.

| Order | Transfer | First acceptance test |
| --- | --- | --- |
| 1. [OpenFOAM probes](OPENFOAM.md) | Available for scalar `T` histories. Preserve locations, user-confirmed region and units, simulation time, restart segments and exact source bytes. | [Reproduce the export](OPENFOAM.md#reproduce-the-writer-check) with Foundation 13 and OpenCFD v2312. Both produced the same 12 prescribed values. OpenCFD also exercised two missing-probe layouts. Repeated times are tested separately. |
| 2. [OpenFOAM fields, VTK and ParaView](FIELDS.md) | Available for a single stationary [VTK XML](https://docs.vtk.org/en/latest/vtk_file_formats/vtkxml_file_format.html) grid with inline ASCII arrays. Inspect OpenFOAM case headers with the optional local tool. | VTK 9.3.1 and [ParaView](https://docs.paraview.org/en/latest/UsersGuide/dataIngestion.html) 5.13.2 reproduced the two-cell case and a 456-cell sleeve. Check coordinates, cell order, time, region, typed arrays and signed vector components. Known motion markers fail. Broader formats and independent mesh qualification remain open. |
| 3. SimScale downloads | Check the [synthetic folder examples](RESULT_FOLDERS.md), then qualify a user-downloaded [SimScale result](https://www.simscale.com/docs/post-processing/#local-post-processing). Test a fluid case with its `.foam` folder, then a structural case with a multiblock VTK (`.vtm`) dataset. | Match a probe history or selected displacement against the same run in SimScale. Check block names and referenced files. Flag incomplete folders. No account access or upload is needed for local import. |
| 4. Other flow and heat solvers | Inspect [SU2 8.6.0 history and a square conduction case](SOLVER_HISTORY.md). Map [SU2 history output](https://su2code.github.io/docs_v7/Custom-Output/) and selected Ansys Fluent or COMSOL Multiphysics probe exports through documented CSV columns. | Reproduce a named quantity on the original time or iteration axis. Keep iteration count separate from physical time. Report unsupported columns and missing unit information. |

**Pressure needs special care.** OpenFOAM can store pressure in pascals or kinematic pressure in m²/s². Inspect [field dimensions](https://doc.cfd.direct/openfoam/user-guide-v13/basic-file-format) and the [solver’s pressure convention](https://doc.openfoam.com/2312/tools/post-processing/function-objects/field/pressure/). Require an applicable density and pressure reference before converting. Keep absolute, gauge and hydrostatic-adjusted pressure distinct. A column named `p` alone is insufficient.

**Later export.** Write a separate OpenFOAM case for one supported solver version. Preview geometry scale, named boundaries, material properties and initial conditions. Reopen the copy and compare these values with the approved inputs. Leave the original case untouched.

Today, a user can manually transfer a supported scalar through [laboratory JSON or CSV](EXCHANGE.md#laboratory-and-simulation-exchange). A single temperature change for the whole design cannot preserve spatial hot spots or a transient history. Keep the original results.

## 5.5 Check the model and compare it with measurements

The [transport checks](TRANSPORT.md) compare finite-volume solutions to analytical references on six meshes and separate spatial and temporal errors. The [bench review](BENCH.md) checks predeclared limits and blocks off-design runs. The [same-event exercise](EVENT_COMPARISON.md) uses a prescribed temperature history. Neither test validates an upstream motor model.

1. **Verify the calculation.** Compare the pressure drop in fully developed laminar pipe flow against the analytical solution and solid conduction against the [existing thermal reference](SIMULATION.md#physical-reference) under matched assumptions. Record the mesh, boundary conditions, material inputs, solver settings, residuals and mass or energy balance. Check mesh refinement and, for transient cases, time-step sensitivity.
2. **Validate the bench comparison.** Match the physical sensor location, operating point, ambient conditions and time origin. Use a measured start event for transient alignment. Report gaps, calibration uncertainty, temperature bias and peak error. Set acceptance tolerances before running the test. If timing evidence is insufficient, keep the traces on independent axes.
3. **Review each claim separately.** Check imported values against the source before assessing the model. [Lean](VERIFICATION.md) can check selected arithmetic. Physical accuracy needs independent measurements and review. Keep an unconverged run visible for diagnosis and ineligible for acceptance.

The proposed motor test uses air cooling. For a spacecraft in vacuum, document conductive paths and radiative exchange separately. A ground convection result cannot establish orbital temperatures.

## Other priority exchanges

Each row extends an existing workstream. The names identify candidate producers and consumers. Qualify a specific export, version and direction before claiming compatibility.

| Workstream | First exchange to test | Evidence of a correct transfer |
| --- | --- | --- |
| 6.1 CAD and assemblies | FreeCAD, Fusion and SOLIDWORKS → STEP part and placement data. Extend the [current single-part converter](EXCHANGE.md#cad-applications). | Compare dimensions, axis orientation, instance transforms, units and revision IDs. Report lost constraints and retain the original document. |
| 5.2 Structures | [Gmsh](https://gmsh.info/doc/texinfo/gmsh.html#MSH-file-format) physical groups → [CalculiX](https://www.calculix.de/) input deck (`.inp`) → displacement and stress results (`.frd`). | Preserve named load and support regions. Check bar extension, stress and support reaction against a uniaxial reference. Record whether stresses are nodal or at integration points. |
| 2.4 Materials and chemistry | [CoolProp](https://coolprop.org/coolprop/HighLevelAPI.html) coolant properties and Cantera gas properties → cited material data. | Reproduce a property at the stated temperature, pressure, phase and composition. Retain property model, units and source version. Flag extrapolation. |
| 3.1 Camera optics | [Transfer and verify](OPTICS.md) the reference window stack as an ordered surface table in [RayOptics](https://ray-optics.readthedocs.io/en/latest/) and [Optiland](https://optiland.readthedocs.io/en/latest/). First-order and marginal rays now run at three wavelengths. | Compare paraxial focus shifts at the F, d and C wavelengths with the plate formula and both programs. Preserve thickness, glass indices and sign conventions. Flag unsupported coatings and tilts. |
| 4.2 Electrical power | KiCad simulation export and ngspice → circuit operating points. Extend the [existing DC check](RADIO.md#dc-operating-point). | Match node voltage, branch current polarity and dissipated power on a known resistive load. Keep model libraries external. |
| 4.3 Radio | openEMS and network analyzer exports → [Touchstone files read with scikit-rf](https://scikit-rf.readthedocs.io/en/latest/skrf/io/generated/skrf.io.touchstone.Touchstone.html). | Check port order, frequency units, complex representation, reference impedance and calibration plane against a known two-port network. |
| 4.4 Mission analysis | GMAT → CCSDS Orbit Ephemeris Message (OEM) → independent [Orekit](https://www.orekit.org/site-orekit-latest/apidocs/org/orekit/files/ccsds/ndm/odm/oem/OemParser.html) readback. | Match position and velocity at shared epochs after checking time scale, origin, coordinate frame and units. Reject extrapolation beyond the file’s time span. |
| 8.4 Laboratory recordings | LabVIEW → NI TDMS channel groups and timestamped samples. | Compare units, sample intervals, clock origin, gaps and group identities against an exported reference table. |
| 8.6 Digital twins | [OpenModelica](https://openmodelica.org/doc/OpenModelicaUsersGuide/latest/fmitlm.html) and compatible Simulink exports → [FMI](https://fmi-standard.org/) 2.0 Co-Simulation models. | [Inspect FMU metadata](FMI.md) and compare eight pinned examples with FMPy. [Run isolated tests](FMI.md#isolated-execution) for a signed step, timed events, numerical decay and reset. [Replay a synthetic input](TWIN_REPLAY.md) using an explicit dimensionless mapping. Qualify physical unit mappings separately. |

## Implementation order and safeguards

Reuse two test cases first. The motor bench links OpenFOAM, ParaView, SimScale and LabVIEW. The existing camera stack gives RayOptics and Optiland a small independent comparison. Start live model coupling only after recorded signals can be replayed and calibrated.

- **8.3–8.5** — Qualify the indexed recorder under physical load and independently qualify the [calibration workflow](CALIBRATION.md). The [recording receipt](RECORDINGS.md#what-the-checks-establish) connects an extracted window to its original run. A [`.mechspc` project](PROJECTS.md) can link one grid by size and checksum. Missing, relocated and altered files and a simulated Drive restore are covered. Extend this to larger datasets and interrupted transfers while preserving the 8 MB project limit.
- **7.1 and 8.6** — Bind each result to its source digest, project revision, tool version, region, channel and units. Preview changes and require explicit application. Opening a file must never execute scripts, case directives, shared libraries or FMU binaries.
- **8.8–8.10** — [Read-only MCP summaries and opt-in BYOK mapping proposals](INSTRUMENT_ANALYSIS.md) now accept a single frozen channel. Keep raw models and instrument data local by default. Review [tested versions, fixture sources, licenses, limitations and rejection cases](COMPATIBILITY.md).
- **Later options** — Consider isolated OpenFOAM runs and [preCICE coupling](https://precice.org/docs/adapters/openfoam/) once the individual models have passed their checks. Keep optional runtimes independent from the core installation.

The next file exchange is a user-downloaded SimScale result with its original block structure. Calibrated comparison belongs to 5.5. The wider list guides future adapter selection. [Stable release criteria](READINESS.md) still require independent approval, measured evidence and deployment qualification.
