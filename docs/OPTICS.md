# Transfer a plane window stack

A separate [optical transfer tool](../tools/optics/transfer.py) exports the selected catalog window and up to seven additional plates. It compares the [workbench stack calculation](GLASS.md#parallel-plate-stacks) with [RayOptics 0.9.12](https://pypi.org/project/rayoptics/0.9.12/) and [Optiland 0.7.1](https://pypi.org/project/optiland/0.7.1/). No optical library is imported by the browser, API or launcher.

## Reproduce the two-plate check

Use a dedicated Python 3.12 environment with Node 24 for portable projects. The [locked wheels](../tools/optics/requirements.txt) target Linux x64 on Ubuntu 24.04. Other hosts can resolve the [direct requirements](../tools/optics/requirements.in) in a separate environment. The optional dependencies include Qt and VTK. No GUI is opened. Use new destinations and a byte-preserving shell.

```sh
python -m pip install --only-binary=:all: --require-hashes -r tools/optics/requirements.txt
python -m tools.optics docs/examples/camera-stack.json > planes.json
python -m tools.optics docs/examples/camera-stack.json --check planes.json > comparison.json
python -m unittest -v tools.optics.test_transfer
```

Review `planes.json` before the second command. It records the project digest, catalog digest, ordered entry and exit planes, medium after each face, refractive indices, distances, tolerances, f-number and wavelength units. The verification command reconstructs the transfer and rejects changed bytes before loading either tracer. Inputs can be a [version 1 design](examples/camera-stack.json) or a supported portable project with a camera configuration. Versions 2–5 also pass the Node project checksum reader. This is a one-way optical subset. It never edits the source design or sends data to a service.

## Coordinate convention

The first entry face is at z = 0 mm. Positive z points downstream. The ray starts at y = 1 mm and z = −1 mm. The launch slope for the first-order check is −0.01. The finite-angle ray has slope −1/(2N) for f-number N. Direction cosines are normalized before tracing. The design has no gap input, so the test inserts 1.5 mm of air between plates and ends 1 mm after the last exit. These distances define comparison planes only. The model uses infinite parallel planes with air index 1. It predicts neither clear aperture nor vignetting.

At every wavelength the two tracers use exactly the supplied F, d and C indices. RayOptics receives nanometers and Optiland receives micrometers. Each traces an all-air control along the same path. At the common output plane a ray with height y and slope u intersects the axis at an additional distance −y/u. Subtract the control intercept from the plate intercept. Positive shift means the focus moved downstream.

For both tracers the adapter compares the height and slope after every interface, checks the final direction and repeats the run at both thickness extremes. Entry-to-exit thickness must stay within 0.01–100 mm including tolerance. Coatings, curves, tilt, vendor dispersion fitting, thermal index drift and powered surfaces are outside this transfer. Unrecognized optical fields are rejected.

## Observations

For two N-BK7 plates, 2 mm each, at f/4 with 0.01 and 0.02 mm thickness limits, the Windows x64 test gave the following displacements.

| Line | Wavelength in nm | First order in µm | Marginal ray in µm | Worst first-order thickness effect in µm |
| --- | ---: | ---: | ---: | ---: |
| F | 486.13 | 1372.535109 | 1384.128117 | ±10.294013 |
| d | 587.56 | 1362.869198 | 1374.440190 | ±10.221519 |
| C | 656.27 | 1358.550372 | 1370.111296 | ±10.189128 |

The largest shift difference was 1.57 × 10⁻¹¹ µm. Adding a 1.25 ± 0.015 mm N-F2 plate and exchanging the additional plates changed the ordered table. As expected for ideal parallel plates, total focus shift was invariant. The largest discrepancy in these two mixed cases was 2.91 × 10⁻¹¹ µm. The comparison limits are 10⁻⁷ µm for axial shift, 2 × 10⁻¹⁰ mm for ray height and 2 × 10⁻¹² for slope. A deliberate intermediate height error fails even when the final output is unchanged.

All paths share the catalog indices and geometry. Agreement tests transfer, propagation and arithmetic. Independent material certificates, alignment, controlled temperatures and calibrated through-focus measurements are still needed. The [RayOptics](https://pypi.org/project/rayoptics/0.9.12/) and [Optiland](https://pypi.org/project/optiland/0.7.1/) packages retain their BSD-3-Clause and MIT licenses respectively.
