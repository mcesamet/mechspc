# Local simulation result folders

In **Instruments → Simulation result folder**, select one dedicated, unpacked folder. Use a browser supporting directory selection. This inspection uses only the files selected in that tab. It never runs a case, extracts an archive, resolves a URL or opens a path from an imported document. It does not change the current project or existing VTK link.

Choose **Download result inventory** to retain relative paths, SHA-256 digests and byte counts for the files read. The report also lists the relative names of ignored files. Check for private names before sharing. Preserve the original folder as the source of record. No vendor export has been qualified by the synthetic cases below.

## Fluid inventory

Try [the synthetic fluid folder](examples/result-folders/fluid). The empty `synthetic.foam` marker sits beside `system/controlDict`, `constant/polyMesh` and the two time directories. The browser checks presence and nonzero length of controlDict and the mesh points, faces, owner, neighbour and boundary. It does not parse that configuration or reconstruct mesh connectivity. Run the independent [header reader](../tools/openfoam_case.py) to check literal classes, counts, region and field dimensions.

```sh
python tools/openfoam_case.py docs/examples/result-folders/fluid
```

The example has four points, four faces and one cell. It is an inventory fixture with empty field boundary sections, not a solver case. Inspect the signed internal fields.

| Folder | Kinematic p (m²/s²) | U (m/s) in source XYZ |
| --- | ---: | --- |
| 0 | 2.5 | (1, −0.25, 0) |
| 0.5 | −0.125 | (−1, 0.25, 0) |

This first reader accepts one default region, 1–64 distinct nonnegative decimal time folders and one literal uniform ASCII `p` and `U` per time. Each field is limited to 128,000 bytes. Use the exact header vocabulary in the example, seven SI exponents, an internal field and an empty boundary section. Comments, directives, nested regions, compressed fields, common moving-mesh indicators and inconsistent dimensions fail. Other files listed under ignored are outside the check. Folder names do not establish a physical clock.

Pressure dimensions [1 −1 −2 0 0 0 0] denote Pa and [0 2 −2 0 0 0 0] denote m²/s². No density conversion or gauge-to-absolute adjustment is inferred. Velocity requires [0 1 −1 0 0 0 0]. No coordinate transformation occurs. For a nonuniform temperature history, use the [separate probe reader](OPENFOAM.md).

## Structural inventory

Try [the synthetic structural folder](examples/result-folders/structural). The root `.vtm` contains a named assembly with nonconsecutive leaf indices 2 and 5. The report preserves ordered block names and indices, exact relative references, region where present, grid time, bounds, counts and field association. Each leaf passes the existing [stationary ASCII VTU checks](FIELDS.md). No blocks are merged and local point indices never become global node identifiers.

1. Select **Bracket** and enter “Synthetic fixture 1” as the upstream run. Choose the Displacement vector at point 1, Y axis, at time 0.5 s. The local point is (1, 0, 0) m.
2. The independently specified test input is −0.125 mm. Use metres for coordinates and millimetres for displacement. Confirm the correspondence and compare. File minus upstream is 0 mm. Entering +0.125 mm instead gives −0.25 mm.
3. Download the report. A changed input or block clears the prior comparison. The upstream value and correspondence are operator declarations. Match the same point, axis, frame, units, time and run before interpreting the difference. There is no engineering acceptance threshold.

## Limits and losses

One root marker, at most 512 files and 32,000,000 bytes total, including ignored files. Use simple relative ASCII paths with forward slashes. Case-folded collisions, traversal, encoded paths, drives and absolute references fail. The manifest is at most 128,000 bytes with eight levels of named indices and 32 distinct referenced grids. Missing, duplicate and unreferenced VTU files fail. External entities, processing instructions and unknown metadata are unsupported. No displacement comparison is available without a grid timestamp and point vector.

For a second reader, run `python tools/check_result_fixtures.py` with VTK 9.3.1 in an isolated environment. This optional check reads only the trusted bundled examples. It checks the block metadata, local point coordinates, displacement vectors, time and OpenFOAM dimensions.

The [browser tests](../tests/result_folders.py) cover the examples and rejection cases. A user-downloaded SimScale run still needs its original folder, solver version and independently recorded point or probe value. Matching file structure alone cannot establish compatibility.
