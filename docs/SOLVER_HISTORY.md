# Solver history and steady conduction

In **Instruments → Solver history CSV**, select [SU2 history](examples/su2-history.csv). Choose **Inner_Iter** and **rms[T]**. The browser keeps the signed solver column on its original scale. Inspect the trace and download the mapped JSON. The final row is iteration 77 with −14.01849029. In this steady case Time_Iter and Outer_Iter are constant. Neither is a time coordinate in seconds.

For a second example, select [probe history](examples/probe-history.csv). This synthetic profile converts milliseconds to seconds and Celsius to kelvin. One blank reading produces a gap at 0.001 s. Check the original row, unit and value alongside the converted sample. The downloaded table records the SHA-256 of the input bytes, original and converted numbers, row numbers, missing values and omitted headers. Keep the original separately. The table has no implied sensor clock and leaves the project unchanged.

| Accepted headers | Meaning |
| --- | --- |
| Inner_Iter, Outer_Iter, Time_Iter, Iteration | Nonnegative integer counts |
| Time [s], Time (s), Time [ms] | Physical time in the stated units |
| rms[T], rms[P], rms[Rho] | Raw residual column, no SI interpretation |
| Temperature [K], Temperature [degC], T (K), T (degC) | Absolute temperature, converted to K |

Use one header and 2–10,000 data rows in a UTF-8 comma-separated file up to 2 MB. Quoted fields can contain commas or doubled quotes. The subset excludes multiline records, duplicate headings, inconsistent row widths and more than 64 columns or 200,000 data fields. Select one strictly increasing axis. Separate restart segments at the producer before importing. Blank values mean unavailable. Unsupported columns are omitted and listed. A bare T or p cannot identify a physical unit or pressure convention. Generic column compatibility leaves Fluent, COMSOL and SimScale qualification open.

## Independent producer run

The [square configuration](examples/square.cfg) generated the history and [ASCII restart](examples/su2-field.csv) with the Linux OpenMP build of [SU2 8.6.0](https://github.com/su2code/SU2/releases/tag/v8.6.0), one thread. The upstream archive SHA-256 was `b306dcb7e76caec54e376542916aae14a32abd6c2f6fa8b871ec10ffe80b41ac`. No solver is distributed. [SU2 history selection](https://su2code.github.io/docs_v7/Custom-Output/) is independent of the restart fields.

The steady unit square has a 17 × 9 grid, constant conductivity 2 W/(m K), 300 and 320 K at opposite x boundaries and insulated y boundaries. The exact field is 300 + 20x K with x in metres. **Temperature in this restart is scaled by the 300 K reference.** The checker uses that scale solely for this configuration. It verifies point order, all coordinates and all 153 temperatures. A field with the same headings from a different simulation requires its own interpretation.

```sh
python3 tools/check_su2.py
node --test tools/test_solver_history.mjs
```

To reproduce with a separate solver installation, copy the configuration into an empty directory, run `OMP_NUM_THREADS=1 SU2_CFD square.cfg`, then use `python3 tools/check_su2.py --history path/to/history.csv --field path/to/field.csv` from the repository. The checker reports a failing numerical result before returning a nonzero status. Recheck the original settings and both source hashes when investigating a mismatch.

The stored case reached a final residual column below −14 after 78 iterations. The largest nodal discrepancy was 2.345 × 10⁻⁵ K against a fixture limit of 5 × 10⁻⁵ K. These regression limits were chosen using this run. Linear conduction tests scale, boundary conditions and transfer. See the [transport tests](TRANSPORT.md) for curved profiles and mesh refinement. Physical validation requires independent measurements.
