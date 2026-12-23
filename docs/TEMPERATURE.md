# Temperature-dependent material properties

## Reproduce a spacer study

In **Workbench → Add material**, enter a name, density of 2.7 g/cm³ and a price of $10. Select **Use temperature curve → Load example curve → Add to comparison**. Keep the 20 mm length, 20 °C start and 40 K change. The example is synthetic. Replace its source and values before making engineering decisions.

The highlighted interval crosses three samples. The instantaneous expansion coefficient rises from 10 to 20 and falls back to 10 µm/(m·K). Its mean is 15. The spacer grows 12 µm, compared with 8 µm if you use only the initial coefficient. The integrated specific heat gives 32,000 J/kg. Reversing the path reverses both signs. Conductivity and diffusivity refer to the new endpoint.

Select a plot property to check the measurements. Use **Material library → Save to library** to retain the source and curve or export the design as JSON. Editing the measurements invalidates an existing source review. The flat stock CSV import covers scalar properties only.

## Enter measured data

Paste 2–100 comma-separated rows without a header in strictly increasing temperature order. Give a source identifying the specimen, direction, conditions and method. Use instantaneous coefficients, since cumulative mean coefficients would be averaged twice.

| Column | Quantity | Unit |
| --- | --- | --- |
| 1 | Temperature | °C |
| 2 | Instantaneous linear expansion coefficient α | µm/(m·K) |
| 3 | Standard uncertainty of α | µm/(m·K) |
| 4 | Thermal conductivity k | W/(m·K) |
| 5 | Specific heat cₚ | J/(kg·K) |
| 6 | Standard uncertainty of k | W/(m·K) |
| 7 | Standard uncertainty of cₚ | J/(kg·K) |

Supply positive k and cₚ together at all temperatures or omit both throughout. Blank uncertainties are unknown. Enter zero only if justified. The following synthetic expansion-only table illustrates a peak that an endpoint check misses.

```csv
20,200
60,-200
```

For the same 20 mm spacer, the coefficient crosses zero at 40 °C. The triangular area up to that point gives 40 µm of movement. At 60 °C net movement is zero. A 25 µm drift limit fails because the maximum absolute movement along the path is 40 µm.

## Interpret the checks

- Each property varies linearly between measurements. Both temperatures must lie in the table. Going outside the interval leaves the comparison incomplete. The solver never extrapolates.
- The solver integrates each traversed segment with the trapezoid rule. Movement in µm equals length in mm times the signed integral of α divided by 1,000. Peak checks include segment boundaries and zeros of α. The Developer sweep can compare peak movement across designs.
- An interior measurement contributes to both adjacent segments. Sum its integration weights before propagating uncertainty. For independent measurements combine weighted uncertainties in quadrature. For fully correlated measurements sum them within each property. In the example, weights of 10, 20 and 10 K give approximately 0.230 µm or 0.360 µm of endpoint standard uncertainty respectively.
- The margin check conservatively adds endpoint standard uncertainty to nominal peak drift. The absolute weights grow along a monotonic path under either model. A nominal pass that crosses the limit with this allowance is incomplete. This screen gives no probability of failure. Missing uncertainty leaves the nominal check in place.
- Diffusivity in m²/s equals k/(ρ cₚ) using density in kg/m³. First-order uncertainty assumes independent properties and requires standard uncertainties for density, k and cₚ. Density stays constant.

The calculation assumes reversible, unconstrained, small expansion at uniform temperature within a single phase. It excludes thermal gradients, hysteresis, latent heat, geometry and temperature uncertainty, and interpolation error. It takes temperatures as inputs. Predicting orbital temperatures requires a separate heat balance and experimental validation.
