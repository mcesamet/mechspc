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

The next qualification step requires an isolated runner and a known step response, reset behavior, time origin, missing-data policy and independent numerical reference. No FMU runtime, hardware coupling or general vendor support is claimed.
