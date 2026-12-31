# OpenFOAM temperature probes

MECHSPC reads a scalar temperature history from OpenFOAM's `probes` function object. The reader runs in the browser without an OpenFOAM installation. It preserves the source file, locations and simulation times. No case, dictionary, script or solver runs during import.

## Try the example

Open the [probe and timing project](examples/probe-and-timing.mechspc) in **Project files** and choose **Apply to workspace**. Save your current work first. The example combines three independent inputs for a file transfer test. The design is the default camera spacer, the temperature history comes from a synthetic two-cell mesh and the clock example uses simulated motor channels.

1. In **Instruments**, choose probe **#0** and **Maximum**. Expect **304.35 K at 0.75 s** at (0.005, 0.005, 0.005) m.
2. Select **#1** and **Maximum**. Expect **301.15 K at 1 s** at (0.015, 0.005, 0.005) m. Move the slider or use the arrow keys to read every sample.
3. The recording below has a **381 µs** bound at a **1,000 µs** tolerance. Changing probe, segment or cursor leaves that result unchanged. **Check timing with Lean** checks the measurement intervals only.

![MECHSPC showing the first probe at the peak of its synthetic temperature history](screenshots/openfoam.png)

## Open a file from a case

1. Stop any active acquisition. Select **Instruments → OpenFOAM temperature probes** and choose the file `postProcessing/<function>/<start-time>/T` from an existing export. A named region may add a directory. Use [this small T file](examples/openfoam/T) to try the reader.
2. Enter the distribution and version, case region, time unit, coordinate unit and temperature unit. Check the original case settings and field dimensions. The probe text has no authoritative unit or region declaration. The example uses **OpenFOAM Foundation 13**, **region0**, **s**, **m** and **K**. Here `housing` names the function object.
3. Choose **Preview temperatures**. Confirm the coordinates, available locations and time range. Readings use the units you selected. Changing labels does no numerical conversion. **Edit source details** corrects the labels.
4. Select **Attach probes to project**. If you subsequently change the file, units, location or segment, choose **Update project probes** to keep the new selection or **Restore attached probes** to discard the preview. The sample cursor is temporary. **Export original T** returns the current preview's source bytes.
5. Save through **Project files** before leaving the workbench. **Detach probes** removes the project attachment from this workspace. Previously saved files remain unchanged.

## What the plot means

The first three numbers in each `# Probe` declaration are Cartesian coordinates in the source frame. The `# Time` heading maps each output column to a probe ID. This matters when a location falls outside the mesh. OpenCFD can [omit the column](examples/openfoam/omitted/T) or [emit a sentinel](examples/openfoam/sentinel/T). In both examples probe 1 is unavailable and probe 2 still gives 294.25 K at time zero.

A repeated or decreasing time starts a separate segment. Inspect segments individually. Open different start-time files separately. Missing readings leave a break. The reader never fills missing temperatures or averages overlapping runs. The plot limits the number of vertices while preserving extrema. The inspector reads the accepted source values.

| Input | Accepted subset |
| --- | --- |
| File | One UTF-8 `T`, `T.txt` or `T.dat` file, up to 2,000,000 bytes. ASCII data, optional initial UTF-8 byte order mark, LF or CRLF. |
| Locations | 1–64 consecutive IDs from 0, each with three finite coordinates in m or mm. The reader recognizes `# Not Found`. |
| Time | Up to 5,000 rows across at most 64 segments. Simulation time may be negative and has magnitude at most 10¹² in s or ms. |
| Temperature | One finite scalar per declared output column in K or °C. Values below absolute zero fail. The out-of-bounds markers −10³⁰⁰ and −10³⁷ represent missing values. |
| Invalid inputs | Unmapped or duplicate columns, repeated headers, incomplete rows, vector or tensor values, executable directives and wholly unavailable histories fail. A renamed scalar file cannot establish its physical meaning. |

Keep the case and mesh as the authority for coordinate frames, dimensions, reference temperature and sampling method. For spatial fields and velocity vectors, open a [VTK grid](FIELDS.md#compare-an-openfoam-export) separately. Whole cases, pressure conversion, solver execution and automatic sensor registration are outside this reader. See [the compatibility roadmap](INTEROPERABILITY.md#54-import-existing-simulation-results) for further exchanges. Comparing a model with a physical measurement requires evidence for the location, quantity, shared event, sensor calibration and uncertainty. A simulation second alone says nothing about UTC or hardware synchronization.

## What a project keeps

A [version 3 project](PROJECTS.md#file-contract) and any version 4 or 5 project with probes contain one `payload.probes` object. It stores `field` (`T`), `producer`, `region`, `timeUnit`, `lengthUnit`, `unit`, zero-based `probe` and `segment`, `source` and `sha256`. The interface numbers segments from 1. The inner digest covers the exact original UTF-8 bytes including line endings, padding and any leading byte order mark. The outer digest covers the full project payload. These checks detect changes and confer no evidence of authorship or physical correctness.

The raw file stays in the tab until you export or transfer it. The project includes **all locations and times**. Review coordinates, source labels and raw data before saving to Google Drive or sharing a copy. Saving without the probe attachment or grid link keeps version 2 compatibility. The recording, if present, has its own timing evidence. Neither the temperature source nor its labels go to the calculation or timing API.

## Reproduce the writer check

[The optional writer test](../tools/check_openfoam.py) makes an original 20 × 10 × 10 mm block with two cells. It prescribes six pairs of temperatures at 0.25 s intervals, runs `blockMesh` and uses the installed postprocessor to sample the cell centers. It takes no case path and writes only in a temporary directory. This tests result exchange with real writers. The values were prescribed directly, so this exercise measures neither heat-transfer accuracy nor sensor error.

Run the applicable command from the repository root in a shell configured for that distribution. No OpenFOAM dependency is needed for routine app or reader tests.

```sh
# Foundation 13 (foamPostProcess)
python tools/check_openfoam.py foundation-13
# OpenCFD v2312 (postProcess)
python tools/check_openfoam.py opencfd-2312
```

| Writer tested on Linux x86-64 | Output | SHA-256 of the unmodified file |
| --- | --- | --- |
| [Foundation 13](https://cpp.openfoam.org/v13/probes_8C_source.html) build 20260624 and [OpenCFD v2312](https://api.openfoam.com/2312/probes_8C_source.html) package 2312.260127-2 | Two locations, 12 values, identical bytes | `95a34f1620e58c4083cffb46b249eb52c023a2985fdbefee9e0b5290b48bb5f9` |
| OpenCFD v2312 with `includeOutOfBounds false` | IDs 0 and 2 in the data | `41bd72ccc8d61137132bcb5af5b59d2978a86dedf2f95818bdc985beae998511` |
| OpenCFD v2312 with `includeOutOfBounds true` | ID 1 contains a sentinel | `6a6de46803d01b445ba7d430b1c6753fe4d9599f240e765a5a303b84e907e553` |

The plain repository fixtures remove trailing column padding on each line. The example project retains the exact two-probe output. The [reader tests](../tools/test_project.mjs) compare positions, times and temperatures against the prescribed values and exercise separate restart and malformed-input cases. [Browser tests](../tests/openfoam.py) cover the project round trip, graph direction, missing values and clock isolation.
