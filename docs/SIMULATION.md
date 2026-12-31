# FEniCSx and NVIDIA PhysicsNeMo

These optional offline workers share a temperature field through JSON. They run separately from the interactive API. The CPU example tests the numerical pipeline without requiring a GPU, model weights or a cloud account.

## Run the coupled example

From the repository root on Linux x86-64 with Docker Compose v2, build the two workers. Allow several GB of free space. The workers have no network during execution.

```sh
docker compose -f compose.simulation.yaml build
docker compose -f compose.simulation.yaml run --rm -T fenicsx 1 < services/simulation/example.json > field.json
docker compose -f compose.simulation.yaml run --rm -T physicsnemo < field.json > prediction.json
```

For a custom case, select a material in Workbench and enter **Add thermal properties** with a positive measured conductivity. Export JSON and replace the input file in the first run. The number after `fenicsx` is the total heat deposited in watts. The worker reads the selected geometry and conductivity and ignores previous solver outputs. It rejects material curves because the benchmark needs a single constant conductivity. The original workload, fixture and temperature validity interval must be checked separately.

## Physical reference

The [independent finite-volume checks](TRANSPORT.md) reproduce this conduction case and a fully developed laminar pipe case without running the workers.

The [DOLFINx worker](../services/simulation/thermal.py) uses continuous piecewise linear elements on an interval. The part has fixed cross-section A, length L and uniform conductivity k. Both ends are held at the same temperature. The sidewall is insulated and heating is uniform. It solves −kT″ = P/(AL) for the rise above the end temperature. The input workbench temperature change is deliberately unused. No thermal contact resistance, lateral radiation, transients or mechanical restraint are modeled.

For a 20 mm spacer with 30 mm outer diameter, 24 mm bore, k = 100 W/(m·K) and P = 1 W, peak rise PL/(8Ak) is about 0.098244 K. The exact spatial mean is two thirds of the peak. The worker checks the parabolic profile at mesh nodes and requires the error in the integrated mean to fall by a factor of four between 8, 16, 32 and 64 cells. A mismatch exits with failure. The output contains 65 rises in kelvin ordered from 0 to L.

## Interpolation experiment

The [PhysicsNeMo worker](../services/simulation/surrogate.py) fits a small fully connected PyTorch network to the 33 even-indexed nodes. Position is scaled to [−1,1]. Targets are scaled by the training peak. The other 32 nodes are reserved for evaluation. It rejects nonfinite data and fails if maximum held-out absolute error exceeds 0.5% of the training peak. The output includes versions, device, error and all predicted rises. This is a reproducibility threshold for this benchmark, with no hardware accuracy claim.

Each run fits a new network. Use the finite element results for the reference. The test does not demonstrate generalization to other parts, a speed advantage or validation against a measured specimen. The supplied image uses CPU PyTorch. A separate compatible CUDA installation can run `python surrogate.py cuda` on a rented GPU. GPU execution has a separate reproducibility requirement.

## Repeat tests

```sh
docker compose -f compose.simulation.yaml run --rm -T --entrypoint python3 fenicsx test_thermal.py
docker compose -f compose.simulation.yaml run --rm -T --entrypoint python physicsnemo test_surrogate.py
```

See [FEniCSx](https://github.com/FEniCS/dolfinx) and [NVIDIA PhysicsNeMo](https://github.com/NVIDIA/physicsnemo) for upstream documentation and licensing. Keep private exports and field data outside Git.

## Worker dependency restrictions

The CPU worker uses the paired PyTorch 2.14.0 and torchvision 0.29.0 CPU wheels. The simulated profile enters as JSON. Never load an externally supplied checkpoint into this worker.

Both Python worker images exclude the optional native Pillow ImageMath module affected by [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). The build checks its absence in a fresh interpreter. Pillow 13.0.0 remains a transitive requirement, so version scanners may still report it. Use the provided images for this mitigation. A direct requirements installation retains the module. Replace both pins with a patched version and remove the exclusion once both solver suites pass with the new wheels.

## Axisymmetric benchmark

For axial and radial heat flow in a cylinder or annulus, the second FEniCSx worker problem uses a manufactured source and a known solution. Use a constant conductivity. Set axial length between 0.05 and 20 wall thicknesses. Run the following commands from the repository root after building the workers.

```sh
docker compose -f compose.simulation.yaml run --rm -T --entrypoint python3 fenicsx axisymmetric.py 1 < services/simulation/example.json > field2d.json
python -c 'import json; print(json.dumps(json.load(open("field2d.json"))["lab"]))' > peak.json
```

The argument after the filename is total heat in watts. For a real draft, substitute an exported project with the correct dimensions, selected stock and constant conductivity. Inspect `nodes_r_m_z_m_rise_k` as rows of radius, axial position and temperature rise. In Exchange, preview `peak.json` as a lab or simulation JSON file against the same stock. This transfers only the peak as a uniform temperature change. Preserve the full field for spatial analysis. Never treat the manufactured source as an observed heat distribution.

The outer radius b and both end faces have zero rise. The bore at radius a is insulated, with symmetry at the axis for a solid cylinder. The reference shape is [(b−a)²−(r−a)²] × 4z(L−z)/L². Applying the cylindrical Laplacian gives the distributed source. Its volume integral normalizes the requested heat. Quadratic elements on meshes with 8, 16 and 32 divisions per direction must decrease the relative volume-weighted L² error, ending below 0.2%. The peak must agree within 0.5%. A separate surface-flux calculation verifies the reference.

## Training measurements

The one-dimensional PhysicsNeMo worker records elapsed training and validation time and rejects training sets with no positive signal. With a separately provisioned CUDA-enabled PyTorch environment, pass `cuda` to `surrogate.py` to synchronize timing and record GPU name and peak allocated bytes. The supplied Compose image is CPU-only. An unavailable device fails explicitly. Compare repeated runs on the same input, software versions and hardware. Timing alone cannot qualify the learned approximation.
