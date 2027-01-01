# FMI 2.0 Co-Simulation inventory

Use Python 3.12 to inspect a local Functional Mock-up Unit before considering a signal mapping. The [reader](../tools/fmi_inventory.py) uses the standard library. It reads the ZIP directory and the root modelDescription.xml, hashes the original archive and XML separately and writes a JSON report to standard output. No file is extracted, imported as code or sent to a service. Keep the original FMU separately.

```sh
python tools/fmi_inventory.py Gain.fmu
python tools/test_fmi_inventory.py
```

## Interpretation

The `mechspc.fmi-inventory/1` report identifies the model, GUID, generating tool when supplied, Co-Simulation identifier and selected declared capabilities. An FMU may also declare Model Exchange. A Model Exchange declaration alone is insufficient. A default experiment step is a suggestion in simulation time. It establishes no real-time deadline or equipment sampling rate.

Each scalar retains its one-based XML index, name, type, value reference, causality, variability, quantity, declared type and effective unit. Output indices are checked against the ordered output variables. A value reference can differ from the XML position. The reader preserves base-unit attributes and follows declared types. It performs no display-unit conversion. Missing real port units are listed explicitly. A missing unit and the declared dimensionless unit `1` have different meanings.

Review the report locally. Identifiers can disclose project information. Archive and XML hashes identify the checked bytes without authenticating a supplier. No model variables are connected automatically. The separate [same-event regression](EVENT_COMPARISON.md) still accepts only simulated captures and prescribed temperature histories.

## Independent comparisons

Eight unmodified third-party files were read with both this inspector and FMPy 0.3.32 using its validated model description reader. The [comparison](../tools/check_fmi_examples.py) checks archive digests against the [manifest](../verification/fmi.json), model identity, generator, experiment settings, variable names, types, value references, causality, variability, effective units and ordered outputs.

| Source | Variables | Selected result |
| --- | ---: | --- |
| [OpenModelica Gain](https://github.com/OpenModelica/OMSimulator/blob/d932f88086ed5e03922e637a210f705fd7a5af1a/testsuite/tests/resources/LinearTransformation/resources/Gain.fmu) | 3 | Compiler 1.24.2, suggested step 0.002 s. Input u and output y have no unit declaration. Parameter k explicitly uses 1. |
| [FMI Kit for Simulink TestModel1_sf](https://github.com/modelica/fmi-cross-check/tree/55c6704bbcaed3e0f4f788a02af0aba08b7faa4a/fmus/2.0/cs/win64/DS_FMU_Export_from_Simulink/2.3.0/TestModel1_sf) | 34 | Kit 2.3.0, MATLAB R2015b, suggested step 0.001 s, six outputs. The upstream folder flags noncompliance with later cross-check rules. |
| [Modelica Association Reference FMUs v0.0.42](https://github.com/modelica/Reference-FMUs/releases/tag/v0.0.42) | 37 | Six FMI 2.0 examples. BouncingBall inherits position and velocity units. Feedthrough includes all five scalar types. |

For reproduction, obtain the two named files and the six FMUs from the release's `2.0` directory under their upstream terms. Place the eight files in a dedicated directory. The optional check uses FMPy only on the pinned examples. No vendor binaries are distributed here.

```sh
uv run --no-project --python 3.12 --with fmpy==0.3.32 python tools/check_fmi_examples.py path/to/examples
```

## Boundaries and losses

The archive limit is 64 MiB with at most 2,048 entries, 512 KiB of central directory data and 512 MiB declared expanded size. Use a single disk, no archive comment and stored or deflated members. Encrypted entries, links, ambiguous paths, duplicate case-folded member names and unsupported compression fail. Only the description is decompressed. Other members are neither inspected for behavior nor certified for execution.

The XML limit is 2 MiB of UTF-8, 32 levels, 25,000 elements, 64 attributes per element and 4,096 variables. Directives, DTDs, aliased value references, extra scalar children and inconsistent output lists are unsupported. This subset omits dependency graphs, initial states, display units and vendor extensions. It does not perform full schema or model conformance testing. See the [FMI specification](https://github.com/modelica/fmi-standard/releases/tag/v2.0.5).

## Isolated execution

The separate [command](../tools/run_fmu.py) runs only the exact Gain, Stair and Dahlquist hashes in the [inventory manifest](../verification/fmi.json). Opening a project or inspecting metadata cannot invoke this command. The Simulink example and other archives remain inspection-only.

The local reference environment uses an unprivileged x86-64 Ubuntu 26.04 account with system Python 3.14, bubblewrap 0.11.1 with user namespaces enabled, libseccomp2 and ordinary system C/C++ libraries. A hosted Ubuntu 24.04 trial with bubblewrap 0.9.0 refused network namespace setup before any model ran. Supply the archives separately as described above. The runner retrieves nothing. If isolation is unavailable the operation fails. Never disable host isolation settings to run a test.

```sh
python3 tools/test_fmi_runtime.py
python3 tools/run_fmu.py path/to/examples/Gain.fmu
python3 tools/check_fmi_runtime.py path/to/examples
```

### Scope and containment

The host hashes a bounded snapshot before opening the ZIP and copies only the selected Linux shared object from that same snapshot. The [launcher](../tools/twins/sandbox.py) starts [bubblewrap](https://github.com/containers/bubblewrap) with separate user, PID, network, IPC, mount and host name namespaces. The worker receives a read-only root, system interpreter and libraries, an empty resources directory, a fresh environment, the checked binary and a numeric request. There is no project mount, device tree, home directory, host network or service socket. The host retains the report and compares it independently.

Before dynamic loading the [worker](../tools/twins/worker.py) installs [libseccomp](https://man7.org/linux/man-pages/man3/seccomp_init.3.html) rules allowing a small set of system calls. It checks a denied call and applies a four-second CPU limit, 256 MiB address-space ceiling, 32 file descriptor ceiling, zero core size and 256 KiB per output file. The parent enforces a ten-second wall deadline. Any non-OK FMI status, missing sample, nonfinite result, discrepant replay, reference failure or worker failure aborts the report. An interrupted run discards the process. There is no host execution fallback.

This is a constrained test facility for known examples. It shares the host kernel, trusts the checkout and system installation, and cannot certify arbitrary native code. A matching digest identifies the reviewed file version without proving safety. Use a separately administered disposable machine for higher assurance. No browser, model provider or MCP tool has access to this runner.

### Numerical contract

All cases use the [FMI 2.0 Co-Simulation ABI](https://github.com/modelica/fmi-standard/releases/tag/v2.0.5) on Linux x86-64. Time starts at zero. The first observation follows initialization. Later observations follow each successful step. The importer terminates, resets the same instance, initializes it again, repeats the complete run and requires identical samples before freeing it. Simulation time is derived from integer microseconds. Wall-clock scheduling is outside this test.

| Profile | Test | Observed reference comparison |
| --- | --- | --- |
| Gain | Set k to 2.5. Hold input 0, 1 and −0.5 for 10, 20 and 20 intervals of 20 ms. Read at interval ends. | 51 values including the initial value. Maximum absolute error 0, limit 10⁻¹⁰. Both signal units remain unspecified. |
| Stair | Check the integer output at 100 ms intervals through 3.5 s. | 36 values. Counter starts at 1 and changes exactly at 1, 2 and 3 s on this grid. |
| Dahlquist | Compare the internal 100 ms Euler step for dx/dt = −x to (9/10)ⁿ through 2 s. | 21 values. Maximum scheme discrepancy 1.11 × 10⁻¹⁶, limit 2 × 10⁻¹⁵. Maximum discrepancy from exp(−t) is 0.0192010011. |

For step h = 0.1, the logarithm series gives 0 ≤ −log(1−h)−h ≤ h²/(2(1−h)). The difference between the exact solution and the Euler sequence is at most t exp(−t) h/(2(1−h)), bounded by 1/(18e). A finer communication grid did not refine the solver. A 20 ms trial repeated states between internal steps. No accuracy claim transfers to other models.
