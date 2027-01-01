# Steady transport regression cases

Run the independent one-dimensional finite-volume reference calculations with Python 3.12 and the standard library. No external solver or physical measurements are used.

```sh
python tools/transport_reference.py
python tools/test_transport_reference.py
```

The [script](../tools/transport_reference.py) outputs JSON for 8, 16, 32, 64, 128 and 256 uniform cells. It assembles cell-centred balances and solves a tridiagonal system by direct elimination in binary64. It recomputes residuals from the original coefficients. Dirichlet boundary faces use a half-cell distance. These steady cases have no time step.

## Fully developed laminar flow

A straight circular pipe has radius R = 0.005 m and length L = 2 m. The incompressible Newtonian fluid has dynamic viscosity μ = 0.001 Pa·s and density 1,000 kg/m³. Prescribe signed volumetric flow Q = ±5 × 10⁻⁶ m³/s. Reynolds number based on mean speed and diameter is 636.62. Use axis symmetry and no slip at the wall. Ignore gravity, entrance effects and roughness.

The analytical upstream-minus-downstream pressure is 8 μ L Q / (π R⁴). The numerical calculation instead solves radial momentum for a 1 Pa pressure drop. Each face coefficient is μ 2π r L / Δr, with zero area at the axis. Integrate the velocity over annular cell areas and scale the response to the prescribed flow. Check the velocity profile against Δp (R² − r²) / (4 μ L), using the analytical pressure. Check the axial pressure force against wall shear. The mass residual checks normalization only.

## Solid conduction

The [thermal worker reference](SIMULATION.md#physical-reference) uses a 20 mm annulus with 30 mm outer diameter, 24 mm bore, conductivity 100 W/(m K), uniform heating P = 1 W, insulated sides and both ends held at the same temperature. Let A be the annular area. Axial face conductances are k A / Δx. Solve for the rise over the end temperature with P/N heat per cell. The analytical rise is P x (L − x) / (2 k A L). The peak is P L / (8 k A) and the spatial mean is two thirds of the peak. Compare the mean and cell-centre profile, since the maximum cell value alone can conceal discretization error. End fluxes must sum to the input power.

## Synthetic regression results

| Quantity | Analytical | 256 cells | Relative error |
| --- | ---: | ---: | ---: |
| Positive flow pressure drop (Pa) | 40.74366543 | 40.74304374 | 1.526 × 10⁻⁵ |
| Reverse flow pressure drop (Pa) | −40.74366543 | −40.74304374 | 1.526 × 10⁻⁵ |
| Mean temperature rise (K) | 0.06549586135 | 0.06549786013 | 3.052 × 10⁻⁵ |

The test requires an observed order between 1.95 and 2.05 for each refinement and final relative errors below 7 × 10⁻⁵. The script also checks force, flow, energy and algebraic residuals. A mutation test removes the wall half-cell factor and must fail. These thresholds detect software regressions in these cases only. They provide no motor cooling prediction, solver qualification or physical validation.

## Transient conduction and independent refinement

Run `python3 tools/transient_reference.py` and `python3 tools/test_transient_reference.py`. The [transient solver](../tools/transient_reference.py) uses the same annulus and conductance as the steady solid. Set density to 2700 kg/m³, specific heat to 900 J/(kg K), volumetric generation to zero and both end temperature rises to zero. The initial rise is 10 sin(πx/L) K and the final time is 1 s.

With diffusivity α = k/(ρ c), the continuum amplitude decays as 10 exp(−λt), where λ = α(π/L)². For the sampled cell-centre mode the discrete spatial operator has rate λₕ = 4α sin²(π/(2N))/Δx². Backward Euler gives the independent amplitude factor (1 + Δt λₕ)⁻ⁿ after n steps. The solver instead eliminates the tridiagonal system at each step. It checks row residuals, nonnegative monotone peak decay, the recurrence and the balance between lost stored energy and integrated outward heat at both ends.

Refine N from 8 to 256 at 64 steps and compare the exact-in-time spatial mode with the continuum amplitude. Then fix 64 cells and refine from 8 to 256 steps, comparing numerical cell values with the exact-in-time discrete mode. This separates temporal and spatial error. The combined discrepancy remains visible. The spatial order approached 2.00001 and the temporal order 0.99765. Across these cases the largest energy imbalance was below 1.5 × 10⁻¹¹ J. At 256 cells and only 64 time steps, spatial amplitude error fell below 0.000047 K while the maximum combined discrepancy remained above 0.029 K.

The comparison uses a single smooth mode with constant properties. A transient motor model needs its own convergence evidence and [bench review](BENCH.md).
