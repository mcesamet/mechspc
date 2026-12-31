# Same-event temperature regression

This offline check exercises a versioned binding between a **simulated** instrument and a prescribed scalar temperature history. It rejects serial and gateway origins. No physical alignment, lab approval, model execution or equipment control occurs.

Use Node 24 in the repository root with the [example project](examples/synthetic-event.mechspc), [binding](examples/synthetic-binding.json) and [synthetic document](examples/synthetic-document.txt).

```sh
node tools/check_project.mjs docs/examples/synthetic-event.mechspc --certificate docs/examples/synthetic-document.txt --binding docs/examples/synthetic-binding.json
node --test tools/test_event.mjs
```

The offline checker revalidates the project envelope, calibration source, recording and probe checksums, then hashes the operator-selected document. The binding is a separate, explicit input. Never read a file named by a binding. The reference uses the project's validated payload digest as its revision. A re-saved or edited payload can require a new binding, even if its plots look identical.

| Simulation time (s) | Reported (K) | Corrected (K) | Model (K) | Corrected minus model (K) |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 300 | 299.75 | 299.5 | +0.25 |
| 0.001 | 301 | 300.75 | 300.75 | 0 |
| 0.002 | 302 | 301.75 | 302 | −0.25 |

Measurement standard uncertainty is 0.5 K for each observation. This excludes model uncertainty, clock-to-temperature sensitivity, thermal lag and positioning effects. No confidence interval, goodness-of-fit test or pass threshold follows. The illustrative spacer design in the project does not determine these prescribed values.

## Binding contract

`mechspc.temperature-binding/1` uses the exact fields in the example and at most 16 KiB. The comparison requires the following evidence.

- Match the project payload and probe source digests, model revision recorded in the producer field, region, selected probe and zero-based segment, device and channel. Require kelvin, metres and seconds. Source data for other probes remain independent.
- Supply the common Cartesian frame and operating conditions. Sensor coordinates must exactly match the selected probe coordinates. These are declarations for a synthetic regression. A physical study would require independent documentation of both locations, frames, transforms and operating conditions.
- Use the same trigger reference, event ID, anchor device time and UTC origin throughout the channel. The selected simulation segment must start at zero. Every corrected UTC centre must match event UTC plus simulation time at integer microsecond resolution. Closed time intervals cannot overlap. The stated radius limit must fit the capture tolerance.
- Apply the [calibration rules](CALIBRATION.md) to every accepted observation. Require at least two complete samples, equal counts and no missing values. The only supported policy is `exact-complete`. No interpolation, nearest-neighbour matching, extrapolation, resampling or restart stitching occurs.

The report retains the binding, digests, source sequence, corrected UTC and radius, simulation time, measurement uncertainty and signed differences. Changing the declared origin of a file cannot establish real provenance. The [tests](../tools/test_event.mjs) independently regenerate the example and exercise mismatched revisions, clock events, locations, timestamps, missing samples and unit changes. FMI execution, validated physical residuals and live coupling remain outside this check.
