# Path to a stable release

The twelve milestones below organize the remaining work in [release readiness](READINESS.md) and [interoperability](INTEROPERABILITY.md). They overlap the numbered workstreams. Evidence applies only to the named cases. A software checkpoint can pass while physical or independent acceptance stays open.

| Milestone | Evidence in this checkout | Outstanding acceptance |
| --- | --- | --- |
| 01 · Isolated execution | [Three pinned FMI 2.0 examples](FMI.md#isolated-execution), step response, events, reset and decay | Additional producers, target platforms and independent isolation review |
| 02 · Synchronization | [Clocked synthetic replay](TWIN_REPLAY.md) with a declared gap policy and independent readback | Physical timing, sensor placement, unit mappings and measured residuals |
| 03 · Exchange | [Result inventories](RESULT_FOLDERS.md), probes, fields and [SU2 history and readback](SOLVER_HISTORY.md), plus [optical stack transfer](OPTICS.md) | Original SimScale, Fluent and COMSOL transfers with producer evidence |
| 04 · Validation | [Steady and transient transport](TRANSPORT.md) and [predeclared comparison](BENCH.md) | Independent setup, convergence, calibration and measured uncertainty evidence |
| 05 · Acquisition | [Million-packet readback and injected storage faults](RECORDINGS.md), [TDMS waveforms](TDMS.md), timing and [piecewise calibration](CALIBRATION.md#piecewise-linear-calibration) | Physical load and power loss, independent clocks and traceable calibration |
| 06 · Hardware in the loop | Read-only [industrial adapters](INDUSTRIAL.md) and [deadline observer](OBSERVER.md) | Deadline, loss and fault handling on an isolated rig |
| 07 · Analysis | [Scoped summaries, revocable MCP reads and optional model suggestions](INSTRUMENT_ANALYSIS.md) | Independent data-flow review and provider retention evidence |
| 08 · Protection | [Expiring grants and live revocation](ACCESS.md) on trusted local deployments | Independent review of isolation, permissions, dependency risks and safe fault responses |
| 09 · Compatibility | [Platform trials](COMPATIBILITY.md) for recordings, projects v2–v5 and original SU2 readback | Real device, firmware and browser combinations with independent rate and loss measurements |
| 10 · Engineering acceptance | [Equation evidence](VERIFICATION.md) and [paired review packets](ENGINEERING_REVIEW.md) | Independent review and discrepancy disposition for every supported output |
| 11 · Distribution | [Launcher manifests, fresh installs and recovery rehearsal](DISTRIBUTION.md) | Real deployments, schema migrations, signing, notarization and platform acceptance |
| 12 · Release decision | [Offline candidate assessment](RELEASE_REVIEW.md) with explicit blocked state | Review one candidate against all five [evidence areas](READINESS.md#five-areas-that-still-require-release-evidence) and obtain independent release approval |

Keep optional runtimes out of the default service stack. File inspection, numerical execution, hardware access and external disclosure are separate decisions. Preserve originals, identify the exact inputs and version the contracts at module boundaries.
