# Stable release readiness

**MECHSPC remains in alpha.** [v0.1.0-alpha.1](https://github.com/mcesamet/mechspc/releases/tag/v0.1.0-alpha.1) is the earlier launcher pre-release. The development branch has newer features. Building launchers or passing a test suite does not authorize a stable release.

## How much work remains

Track the [twelve overlapping release milestones](MILESTONES.md) separately from the original phase numbers.

The plan covers **36 workstreams across eight phases**. The [software compatibility roadmap](INTEROPERABILITY.md) adds **5.4** for simulation result exchange and **5.5** for model verification and physical validation. The [OpenFOAM probe reader](OPENFOAM.md) can preserve a scalar temperature export alongside a bench recording. The [VTK field inspector](FIELDS.md) supports one stationary ASCII grid. Tests cover an OpenFOAM export and a synthetic finned sleeve. A calibrated comparison still needs a documented sensor location, time reference and uncertainty. Other candidate integrations extend existing workstreams.

The **8.4 software checkpoint** adds [indexed recordings and recovery](RECORDINGS.md) to the bounded plots from 8.3. The [8.5 software checkpoint](CALIBRATION.md) checks additive and piecewise linear temperature corrections against synthetic evidence. The first [8.6 regression](EVENT_COMPARISON.md) uses a synthetic trigger. An offline [FMI inventory](FMI.md) agrees with FMPy on 74 scalar variables across eight pinned archives. The [isolated FMI runner](FMI.md#isolated-execution) exercises three exact model versions offline. The [8.7 observer](OBSERVER.md) now evaluates timestamped traces and a synthetic timing trial. Physical calibration, live coupling, rig qualification and independent acceptance of stages 8.8 through 8.10 remain open. Storage and physical display qualification are still open. Earlier adapters and clock corrections also need physical qualification. These counts cannot predict the number of commits, sprints or weeks until 1.0.

| Stage | Next result needed |
| --- | --- |
| 8.3 Display | Extend the [sustained synthetic tests](INSTRUMENTS.md#measure-display-delay) to real devices and longer sessions. Measure acquisition loss, clock uncertainty, operating system buffering and physical presentation against an independent timing reference. |
| 8.4 Storage | Two readers checked [1,000,000 synthetic packets](RECORDINGS.md#throughput-experiment) and the writer tests inject storage failures. A process interruption preserved 512 committed frames and lost 13 pending frames. Test actual power failure, disk exhaustion, retention and sustained acquisition on each supported filesystem. |
| 8.5 Calibration | Independently verify traceability, validity intervals, dependency assumptions and propagated uncertainty against real instruments. General covariance models and uncertain knot positions remain open. |
| 8.6 Digital twins | Verify the declared sensor location and conditions independently. Check time origins, resampling, missing samples and simulation residuals against a measured run. |
| 8.7 Hardware in the loop | Use the [observer](OBSERVER.md) to review timing evidence. Qualify deterministic deadlines, communication loss handling and safe shutdown on isolated equipment. Keep control outside the browser and AI. |
| 8.8 MCP and BYOK | [Single channel sharing](INSTRUMENT_ANALYSIS.md) tests revocation, consent, redaction and model records. Review deployments and actual provider retention independently. |
| 8.9 Safety and permissions | [Local permissions](ACCESS.md) separate reviews and archives with expiry and live revocation. Independently review isolation, revocation, interlocks, watchdogs and fault responses before considering any actuation. |
| 8.10 Compatibility | [Transfer and recording checks](COMPATIBILITY.md) span four CI platforms. Add measured results by physical device, firmware, browser, transport and rate. |

## Five areas that still require release evidence

These group existing requirements for a stable release. They overlap the numbered workstreams. Each area needs evidence against the same release candidate. Run the [offline release assessment](RELEASE_REVIEW.md) to prepare the review forms and check the current blockers.

1. **Engineering acceptance.** Name responsible maintainers and independent reviewers for all supported equations. The [register](../services/api/equations.json) has 23 outputs with roles and no recorded independent sign-offs at this checkpoint. The [offline review tool](ENGINEERING_REVIEW.md) checks paired decisions and attachment hashes for a named candidate. Close discrepancies and document unsupported quantities. Arithmetic approval on a run has a narrower scope.
2. **Measured validation.** Establish physical error and uncertainty budgets for supported materials, camera, radio, power, thermal, timing and sensor models. Reproduce representative CAD and laboratory transfers. Compare a real motor bench and demonstrator against independent references.
3. **Security and governance.** Review deployment isolation, identity, access control, revocation, Google authorization, provider-data handling, dependency advisories and audit retention. The default workbench assumes a trusted local installation and shared data. An OAuth test double or a reviewer token alone cannot qualify an enterprise deployment.
4. **Reliability and recovery.** Test sustained workloads, high-rate acquisition, interruptions, resource pressure and supported upgrades. Restore real deployment backups in isolation and verify recovered projects, review events and library versions. CI rehearses [same-schema upgrade and rollback](DISTRIBUTION.md) with synthetic data.
5. **Distribution and release review.** Verify installation, upgrades and rollback on each supported platform, obtain signing and notarization where applicable, and get independent acceptance of the release candidate. Development launchers remain unsigned and require Docker.

## What the numerical evidence supports

The numerical thresholds below apply to individual comparisons. They do not specify accuracy in a real installation.

| Check | Evidence at this checkpoint | Interpretation |
| --- | --- | --- |
| Formal statements | 34 rational theorems, seven integer clock theorems and three observer theorems, replayed with Lean 4.37.1 | Identities and bounds under stated assumptions |
| Rust model fixture | Four rows × 16 quantities, relative threshold 2 × 10⁻¹³, exact at zero | Detects changes to shared definitions, units or implementation |
| Python thermal fixture | Five synthetic paths × three results | Selected interpolation and heat calculations |
| TypeScript calibration fixtures | Ten synthetic inputs with two results each | Signed corrections, interpolation and propagated variance |
| Live checks | Up to eight selected design quantities and 15 radio quantities with relative tolerance 2 × 10⁻¹² and zero absolute tolerance | A skipped quantity is shown separately and blocks arithmetic approval |
| Clock checks | Two endpoints per observed channel plus span and threshold decision, exact integer agreement | With supplied bounds, every possible sample instant lies in the computed envelope. A matched failure is still outside tolerance. |
| Independent timing cases | 768 synthetic observations in 12 sets compared against rational interval endpoints, plus browser replay with reordered packets | Tests signed drift, rounding and common time comparison. Hardware accuracy remains unmeasured. |
| Live plotting | [Time-window tests](../tools/test_acquisition.mjs) cover extrema, late readings, trigger mismatches and gaps. A [browser test](../tests/instruments.py) checks loss indicators and unchanged raw exports through zoom and inspection. | Does not qualify actual hardware, sustained archival or monitor latency. |

### Reproduce an end-to-end comparison

With a current local stack running on port 3000, run `python tools/precision_report.py`. Use `--port` for another local port. The script sends ten synthetic radio scenarios, verifies that input values survive the HTTP round trip and compares 50 Rust outputs against [mpmath fixtures](../crates/core/tests/precision.csv) generated at 100 decimal digits and rounded to binary64. It also checks 150 live Lean quantities.

The table records one Linux run of this revision. The maxima describe this sample only. Slight differences can occur across platforms.

| Quantity | Largest observed difference | Regression threshold |
| --- | ---: | ---: |
| Free-space path loss | 2.84 × 10⁻¹⁴ dB | 2 × 10⁻¹² dB |
| Received level | 2.84 × 10⁻¹⁴ dB | 2 × 10⁻¹² dB |
| Mismatch loss | 1.78 × 10⁻¹⁶ relative | 2 × 10⁻¹³ relative |
| Channel capacity | 7.01 × 10⁻¹⁵ relative | 2 × 10⁻¹³ relative |
| BPSK bit-error probability | 2.37 × 10⁻¹² relative | 1 × 10⁻¹⁰ relative |
| Live Lean radio comparisons | 1.30 × 10⁻¹⁵ relative to exact rationals | 2 × 10⁻¹² relative to the rounded reference |

Five mismatch cases and three bit-error cases have a binary64 reference of zero and require exact agreement. Underflow can produce zero even when a mathematical probability is positive. The reference scenarios use idealized models. Losses in an actual radio link, sensor bias, material variability and environmental uncertainty need separate measurements.

See [verification procedure](VERIFICATION.md), [instrument qualification](INSTRUMENTS.md#independent-check-and-physical-qualification), [architecture](ARCHITECTURE.md) and [project recovery](PROJECTS.md).
