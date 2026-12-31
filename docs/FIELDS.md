# VTK fields and ParaView

**Instruments → VTK and ParaView fields** opens a local VTK XML unstructured grid (`.vtu`). Inspect one time step, compare point and cell arrays, and export a copy for ParaView. This works without a solver or GPU. The input stays on your computer. A project can record a reference to the original file.

![MECHSPC showing a synthetic finned sleeve with the warmest cell selected](screenshots/fields.png)

## Try a temperature field

Open [sleeve.vtu](examples/sleeve.vtu) in the grid panel and choose **Cell · T**. **Field maximum** selects cell 216 at about 347.68 K. Rotate the model or pick a surface cell. Use the slider and arrow keys to inspect interior cells. Switch to **Cell · U** to inspect vector magnitude or a signed component. **Point · Radius** displays values at mesh vertices.

The [example generator](../tools/example_sleeve.py) creates 456 hexahedra and 1,032 vertices. Coordinates and radius are in mm, time is in s, temperatures are in K and velocity is in m/s. Its prescribed values exercise the reader and colour scale. No physical thermal prediction or experimental result follows from this example.

## Compare an OpenFOAM export

1. Download both [the linked project](examples/linked-fields.mechspc) and [its original grid](examples/openfoam/housing.vtu). Save the raw files. A GitHub HTML preview cannot be read as a grid.
2. Save outstanding work. In **Project files**, open the project and apply the preview. The [two-probe temperature history](OPENFOAM.md) is embedded. The grid panel says **file needed**.
3. Choose `housing.vtu` in the grid panel. Expect **Original grid matched**. The file has 12 points and two cells in `region0` at 0.75 s. Bounds are 0 to 0.02 m in X and 0 to 0.01 m in Y and Z, subject to Float32 rounding.
4. Compare the two **Cell · T** entries with the two probe readings at 0.75 s. This fixture samples cell centres. Its cell values display as 304.35 K and 300.65 K. The exporter's **Point · T** array also contains 302.5 K on the shared plane. Counting a point value as a third sensor reading would be incorrect.
5. Select **Cell · U**. The two vectors are (1, −2, 3) and (−4, 5, 6) m/s. Switch **Vector component** to X and select **Field minimum**. The second cell should show −4. The view rotates the mesh on screen without changing the vector basis.
6. Choose **Export for ParaView** and open the new `fields.vtu` in ParaView. Select **Apply** and compare the **Information** and **Spreadsheet View** panes with the original. **Export original grid** returns the exact original bytes instead.

Only the active selection has the user-confirmed unit in the project link. Other arrays stay in their source units. Names such as `p`, `T` or `U` alone cannot establish dimensions. Inspect the upstream case before applying any interpretation. The [separate clock example](INSTRUMENTS.md#clock-evidence) in the project has no assumed common time origin with the grid.

## Keep a link in a project

**Link grid to project** records the selected point or cell field, its unit, region, producer and version, coordinate unit, optional time and time unit, byte count and the SHA-256 digest of the original file. Confirm stationarity and units first. Choose **Edit grid link** to keep a different selection. Save with **Project files**.

- A [version 4 project](PROJECTS.md#file-contract) or a version 5 project with a grid contains one `payload.grid` reference with format `vtk.vtu/1`. There is no embedded mesh, file name, path or network address. The link contains metadata that may itself be private.
- Keep the original file alongside the project. The workbench only reads a file you select. A moved or renamed copy with identical bytes works. Modified contents or line endings require the original copy or an explicit new link. A normalized export can have the same engineering values and a different digest.
- Google Drive receives the link in the project. Back up the grid separately. A restored project with no local grid can still show its other inputs. Opening the project performs no automatic file search.
- **Detach grid link** removes the reference from this workspace. The preview and previously saved projects remain available.

Verify the link offline with Node 24. Omitting `--grid` checks the project and reports `file_checked: false`. Supplying the file checks its size and digest. Opening the file in the browser also validates its structure, selected field, time and any declared region.

```sh
node --experimental-strip-types tools/check_project.mjs docs/examples/linked-fields.mechspc --grid docs/examples/openfoam/housing.vtu
```

## Supported exchange

| Feature | Accepted subset |
| --- | --- |
| Container | One stationary, single-piece VTK XML `UnstructuredGrid`. ASCII arrays embedded in UTF-8 text up to 8,000,000 bytes. Optional initial byte order mark. |
| Topology | Linear triangles, quads, tetrahedra, hexahedra, wedges and pyramids. At most 25,000 points and 10,000 cells. The reader checks cell type, offsets, connectivity length and point IDs. |
| Values | Up to 64 named point and cell arrays and 600,000 field components total. Scalars and XYZ vectors. Float32, Float64 and standard signed and unsigned VTK integer types within the JavaScript safe integer range. |
| Context | One optional `TimeValue` and a simple OpenFOAM region comment. Active scalar and vector names, array types and point or cell association survive the generated export. |
| Presentation | Orthographic preview of exterior faces with depth testing. Values are rounded for display. A view that exceeds the rendering budget can still be inspected numerically. No interpolation or unit conversion is applied to the source arrays. |
| Exclusions | Binary or appended arrays, legacy `.vtk`, parallel pieces, multiblock `.vtm`, high-order cells, polyhedra, arbitrary field metadata and known motion fields. The reader rejects unsupported declarations and never follows external references. |

In ParaView, use **Save Data** with the XML unstructured grid writer and select **ASCII** for the data mode. Export a single supported region and time. Keep the upstream case. The generated XML rewrites numbers, ordering, comments and formatting. It omits cached range hints and the case name. It keeps the parsed region comment where available. A visual preview cannot certify element quality, mesh convergence, stationarity or a solver result.

## Inspect case metadata

The optional local inventory reads bounded headers from an unpacked case. It uses the Python standard library. Run it only on the case you intend to inspect.

```sh
python tools/openfoam_case.py /path/to/case --region region0
```

The inventory checks the `system/controlDict` header, declared list sizes under `constant/polyMesh`, the owner's cell count when present, and seven literal dimension exponents for supported scalar and vector fields in numeric time directories. For a named region it uses `constant/<region>/polyMesh` and `<time>/<region>`. The exponents follow OpenFOAM's mass, length, time, temperature, amount, current and luminous intensity order. It reads at most 32 KiB of each selected file, 512 entries per directory, 128 time directories and 512 field headers.

The inspector rejects links, compressed fields and signs of mesh motion such as a `dynamicMeshDict` or time-dependent `polyMesh`. It does not execute dictionaries or expand includes. It cannot prove that an arbitrary case is stationary. Confirm the mesh history in the source program.

## Repeat the independent checks

The two-cell grid came from OpenCFD v2312 package 2312.260127-2. [The generator](../tools/check_openfoam.py) creates the same two-cell case as the probe test, adds a vector field and runs `foamToVTK -ascii -no-boundary -time 0.75 -fields '(T U)'` in a temporary directory. The original grid digest is `07cdd2f79cd5b0caed5c5393525eda3899fa23de1cb9f00cb2053de95b4e88ad`.

Run the following commands in their respective environments. The independent comparisons use native readers. Use only trusted files with those readers.

```sh
# In a configured OpenCFD v2312 shell
python tools/check_openfoam.py opencfd-2312 --vtk

# With the optional Python VTK package
python tools/example_sleeve.py > sleeve.vtu
python tools/check_vtk.py docs/examples/openfoam/housing.vtu fields.vtu

# With ParaView's Python interpreter
pvpython tools/check_vtk.py --paraview docs/examples/openfoam/housing.vtu fields.vtu
```

The [comparison tool](../tools/check_vtk.py) compares coordinates, connectivity and order, cell types, bounds, field names and associations, active fields, components, all numeric tuples, time and the region comment. Add `--case /path/to/case --region region0` to check declared counts, region, time and field shapes against the inventory. Matching headers cannot prove that the two files came from the same solve.

On Linux, standalone VTK 9.3.1 and ParaView 5.13.2 both reproduced the numeric data for the two-cell grid and the sleeve after browser export. A deliberate sign change in one velocity component failed the comparison. [Browser regression tests](../tests/fields.py) also compare typed arrays independently and exercise invalid input, missing grids, content changes and relocation. See the [compatibility roadmap](INTEROPERABILITY.md) for the remaining exchanges.
