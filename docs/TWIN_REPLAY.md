# Replay a frozen signal through an isolated gain

This synthetic regression links the [same-event comparison](EVENT_COMPARISON.md) and the [FMI runner](FMI.md#isolated-execution). It checks scheduling and data movement. A scalar gain has no thermal dynamics. The output is a **dimensionless test signal**, with no physical temperature interpretation.

## Reproduce

Use Node 24 and system Python on the supported Linux host, with the [pinned OpenModelica archive](FMI.md#independent-comparisons) obtained separately. Choose a new working directory for generated files. The first two commands below only validate files and construct a preview. The Node command refuses to replace a plan.

```sh
mkdir -p instrument-runs
node tools/twin_plan.mjs docs/examples/synthetic-event.mechspc docs/examples/synthetic-binding.json docs/examples/synthetic-document.txt --write instrument-runs/plan.json
python3 tools/run_twin.py instrument-runs/plan.json
```

Inspect the input values, source hashes and interval assignments. The provided example has plan digest `247a6ecc5bca776f8e8ce98cff73f95bc3b5615c290906fa88b9f2dd942035e1`. Only after checking it, use the exact digest and explicitly select the model.

```sh
python3 tools/run_twin.py instrument-runs/plan.json --model path/to/Gain.fmu --approve 247a6ecc5bca776f8e8ce98cff73f95bc3b5615c290906fa88b9f2dd942035e1 > instrument-runs/replay.json
node tools/twin_plan.mjs docs/examples/synthetic-event.mechspc docs/examples/synthetic-binding.json docs/examples/synthetic-document.txt --verify instrument-runs/replay.json
```

The final command can also verify the [saved fixture](examples/synthetic-replay.json) without Linux or a model. The verifier reopens the source project, binding and document and reconstructs the hold from the time of each interval. It checks every output, the scheme tolerance, model and binary identities, assignments, reset flag and provenance. This detects inconsistent reports. It cannot prove who ran a model. An approval digest is a byte-level confirmation, never a credential or signature.

## Signal contract

The input uses (corrected K − 300 K)/(1 K). The model declares no units on u or y. These numbers define a software test adapter only. The standard uncertainty contribution at y is 2.5 times the reading's combined standard uncertainty divided by 1 K. Repeating a held value provides no additional independent readings. Timing, model or physical errors are outside this uncertainty.

Use a 500 µs grid anchored to the nominal trigger. At each left endpoint, use the latest nominal observation, through the interval immediately preceding the final observation. The final observation closes the window without extrapolation. Reject a sequence gap, missing origin, clock overlap, off-grid observation, uncertainty radius above 2 µs, interval plus both radii above 1004 µs, or duration above 500 ms. No missing value is silently filled. This convention does not establish physical arrival order relative to a solver tick.

| Observation time (µs) | Input source sequence | Held input | Observed y | Standard uncertainty contribution |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | −0.25 | −0.625 | 1.25 |
| 500 | 1 | −0.25 | −0.625 | 1.25 |
| 1000 | 1 | −0.25 | −0.625 | 1.25 |
| 1500 | 2 | 0.75 | 1.875 | 1.25 |
| 2000 | 2 | 0.75 | 1.875 | 1.25 |

Output at 1000 µs still reflects the interval that just ended. Sequence 2 is applied at the start of the next step. The sample at time zero follows initialization. A different clock convention changes the meaning of these comparisons and requires a new contract.
