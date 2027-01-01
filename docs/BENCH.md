# Bench comparison with predeclared limits

This local diagnostic compares a frozen calibrated temperature channel with an exported history. It neither operates a bench nor approves a measurement. Use a new plan per model revision. Retain plan and run information locally. These files can reveal laboratory and instrument identifiers.

## Protocol

1. Before collecting observations, define the model, probe file digest, channel, frame, expected coordinates, operating point, planned trigger, time bounds, observation count, duration and engineering limits in a [plan](examples/bench-plan.json). Obtain the digest using the first command below. Record it and the unmodified plan in an independently dated record. The program cannot prove when a hash was made.
2. Use a separate [observation](examples/bench-observation.json) to identify the actual project digest, measured sensor location in the same frame, ambient temperature, speed, torque, setup record and convergence record. Check these declarations against the originals separately. Names and record identifiers are inert text. A convergence flag is an operator declaration.
3. Supply the project, [trigger binding](EVENT_COMPARISON.md), calibration document and independently recorded plan digest. The [reviewer](../tools/bench_review.mjs) rechecks the source files, timing, calibration and complete data window. The binding specifies the nominal probe coordinates. The observation provides surveyed coordinates. A mismatch of time origins, units, channel identity, frame, source, sample count or duration stops comparison. Keep unaligned traces separate.
4. Review each row and the signed bias, root mean square residual and maximum absolute residual. A declared convergence failure or off-design condition keeps the diagnostics and blocks a decision. Compare the solver and setup record identifiers against independently retained evidence.

```sh
node tools/bench.mjs docs/examples/bench-plan.json
node tools/bench.mjs docs/examples/bench-plan.json 1af55f972a441cb7258e70ffced966fa7fb9ad726e908e65e55846680f3f126d docs/examples/bench-observation.json docs/examples/synthetic-event.mechspc docs/examples/synthetic-binding.json docs/examples/synthetic-document.txt
node --test tools/test_bench.mjs tools/test_event.mjs
```

Use Node 24. The fixture uses simulated readings and a prescribed ramp. The loader also accepts explicitly planned serial or gateway recordings with matching trigger evidence. These paths were tested with synthetic packet data only. Origin labels cannot authenticate physical measurements. The separate [FMI replay](TWIN_REPLAY.md) remains limited to simulated origins.

## Decision rule

For each row let r be corrected reading minus model. The plan defines a screening allowance g in K, the sum of the following contributions.

- A chosen multiplier times the [combined reading standard uncertainty](CALIBRATION.md).
- A model error allowance in K.
- A temperature gradient bound in K/m times the Euclidean placement offset in m.
- A temperature rate bound in K/s times the sum of lag bound and clock radius in seconds.

This is a conservative arithmetic screen for the declared allowances. It does not derive a coverage probability. The chosen multiplier cannot turn an arbitrary standard uncertainty into a guaranteed bound. Justify the assumptions, operating tolerances, calibration dependence, other sources of error and transfer of gradient and rate bounds separately. See [NIST on combined standard uncertainty](https://www.nist.gov/pml/nist-technical-note-1297/nist-tn-1297-5-combined-standard-uncertainty).

For absolute bias, use the absolute mean residual ± mean allowance with the lower endpoint clamped to zero. Never divide a common uncertainty by the square root of the number of samples. For peak error take the maximum of the individual lower endpoints and the maximum of the upper endpoints for |r| ± g, again clamping below zero.

| Outcome | Condition |
| --- | --- |
| blocked | Convergence, placement, ambient, speed or torque check failed |
| inside | Both upper endpoints are at or below the corresponding limits |
| outside | At least one lower endpoint exceeds its limit |
| inconclusive | Remaining cases, including an interval crossing a limit |

Exit status 0 means inside or a successful plan fingerprint, 2 indicates a reported non-passing outcome, and 1 indicates invalid evidence. Every report sets `physical_validation` to false. The fixture gives zero bias, RMS 0.204124 K and peak 0.25 K. A 0.1 mm placement difference, 2 µs clock radius, 0.1 ms lag allowance, 0.1 K model allowance and twice 0.5 K standard uncertainty give a 1.256 K allowance. The upper peak endpoint is 1.506 K.
