# First prototype | Interchangeable camera spacer

[Workbench](../README.md) · [Materials guide](MATERIALS.md)

**Decision** · Can a builder keep an optical assembly within a provisional axial movement allowance by changing stock or geometry while spending less than $50 on a ground demonstrator?

Use a hollow cylindrical spacer between two reference faces on a camera alignment fixture. A replaceable sleeve lets the team compare materials while retaining the same camera, target and support. The first measurements concern free expansion. The assembled camera may behave differently due to clamping, lens changes and motion of the supports.

## Worked design

All property values and prices here are invented test fixtures for checking the software. They are unsuitable for procurement or engineering approval. Use verified grade records and quotes for a build.

| Input | Assumption |
|---|---|
| Outer and inner diameter | 30 mm and 24 mm |
| Initial length | 20 mm at the reference temperature |
| Uniform change in part temperature | +40 K |
| Limits for the spacer | Mass ≤ 16 g, absolute free axial movement ≤ 25 µm |
| Cost limit | $50 for one bench build including common supplies |
| Model | Constant isotropic properties, free expansion, no preload |

Annular volume V = π(D² − d²)L/4 = 5,089.3801 mm³. Divide by 1,000 for cm³. Mass in grams equals density in g/cm³ times volume in cm³. Axial change in µm equals L in mm × expansion coefficient in µm/(m·K) × ΔT in K / 1,000.

| Illustrative stock | Density g/cm³ | Expansion µm/(m·K) | Mass g | Axial change µm | Stock pack | Build total | Numerical screen |
|---|---:|---:|---:|---:|---:|---:|---|
| A · alloy analogue | 2.70 | 23 | 13.74 | 18.4 | $12 | $36 | Within example limits |
| B · polymer analogue | 1.18 | 70 | 6.01 | 56.0 | $5 | $29 | Drift exceeds limit |
| C · steel analogue | 7.90 | 17 | 40.21 | 13.6 | $9 | $33 | Mass exceeds limit |

**What changes the decision?** Stock A has 6.6 µm of remaining movement allowance. A 60 K change would produce 27.6 µm and exceed the limit. Stock B would need a free length no greater than 8.93 mm at 40 K. A possible redesign is a replaceable 8 mm insert with a 12 mm support. The insert alone moves 22.4 µm. The support and interfaces have only 2.6 µm left under a worst-case additive budget. Model their mass, motion and cost before comparing the assembly. Reducing optical spacing without redesigning the support is invalid.

### Link to optical physics

For a simple paraxial cone at effective f-number 5, a 5 µm allowable geometric blur diameter gives an approximate axial defocus allowance of 5 × 5 = 25 µm. Assume spacer movement transfers one-to-one to defocus for this exercise. At 550 nm the ideal Airy disk diameter to first zero is approximately 2.44 × 0.55 × 5 = 6.71 µm. The geometric blur allowance is only one contribution. Predicting image quality requires diffraction, aberrations, sampling, alignment, wavelength and thermal lens effects. Check sharpness experimentally.

### Source and build locally

1. Inventory reusable camera modules, mounting plates and offcuts. Measure the interface and clear aperture. Confirm whether stock needs machining. Record any tool cost.
2. Find two locally available materials with grade and condition identifiers. Record source revisions and supported temperature ranges. Verify that the actual geometry can be fabricated for the quote.
3. Example common costs are $8 fasteners and supports, $4 printed target and consumables, $6 fabrication and $6 freight. Add the whole stock purchase. For multiple parts compute usable cuts per pack including kerf and rejects, then round pack count up. Report borrowed equipment, taxes, labor and remaining stock separately.
4. Create the spacer drawing, assemble the fixture without modifying the camera, check clearances and record dimensions and surface condition. Use a supervised lab for temperature testing within equipment and material limits.
5. Record starting length, part temperature, humidity, instrument calibration and fixture drift. At each stable test point repeat measurements at least three times, include a return to baseline and log hysteresis. A 0.01 mm caliper has 10 µm increments and cannot resolve the 6.6 µm margin reliably. Seek a calibrated displacement setup with combined expanded uncertainty ≤ 2 µm for this example.
6. Use a fixed target, fixed exposure and locked focus for a separate image test. Compare center and edge sharpness over the temperature points. Keep raw readings and images alongside the modeled values.
7. Compare the measured movement interval with the limit. Flag an interval crossing the limit as inconclusive. Investigate systematic discrepancies before adjusting parameters. Document missing vacuum, contamination, radiation, fatigue and integration tests.

## Required outputs

Export a drawing with units, material evidence table, stock and labor estimate, alternatives, assumptions, sensitivity plot, test sheet and machine-readable run record. Show separate columns for numerical screen, evidence completeness and physical validation. All three fixtures above remain illustrative and physically unverified.
