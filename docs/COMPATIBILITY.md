# Compatibility observations

[Materials and web checks](../.github/workflows/materials.yml) runs the industrial tests and [transfer script](../tools/compatibility.py) on Ubuntu 24.04 x64, Windows Server 2025 x64, macOS 15 Apple silicon and macOS 15 Intel. Each industrial job writes a summary. Successful main-branch pushes retain one JSON report per host for 14 days. The report identifies the checkout, platform, Python, Node, client versions, mapping and source hashes, work performed and measured timings. Read the job outcome as well as the report.

## Reproduce one observation

Run in a clean checkout with Node 24, Git and a separate Python 3.12 environment. The live client suite uses local test servers and virtual CAN. No instrument or access profile is required.

```sh
python -m pip install --only-binary=:all: -r tools/industrial/requirements-live.txt
python -m unittest tools.test_industrial tools.test_recording_recovery tools.test_industrial_live
python -m tools.compatibility
```

Three independent temporary files receive 20,000 register frames each. A frame produces two packets. The 5 ms spacing belongs to the synthetic clock. The generator does not sleep. Writer duration includes conversion and finalization. Latency measures the block write, flush and sync path. Python and Node separately read each closed archive. Verification time is excluded. Report the median of three write rates and the largest of the three nearest-rank 99th percentiles. Do not use a hosted runner to size a real-time controller.

The report marks tracked edits. Use a fresh checkout to exclude untracked files and unrelated interpreter changes as well. A version or hash records what was tested. It gives no assurance about other vendor configurations.

## Recorded cross-platform run

The [archived measurements](examples/compatibility-a20c9d4.json) come from [a20c9d4](https://github.com/mcesamet/mechspc/commit/a20c9d4ba1a0e0e4f97b3ed5f74cc1ec4408f9d7). All 12 files had 100 blocks, 40,000 packets and 11,800,453 bytes apiece. Both readers agreed on every file. The p99 column shows the largest trial p99 for that host.

| Runner and job | Python | Node | Range in packets/s | Median packets/s | p99 ms |
| --- | --- | --- | ---: | ---: | ---: |
| [macos-15](https://github.com/mcesamet/mechspc/actions/runs/53320675887/job/165128480808) | 3.12.10 | v24.24.0 | 64,405–77,680 | 70,221 | 1.628 |
| [macos-15-intel](https://github.com/mcesamet/mechspc/actions/runs/53320675887/job/165128480769) | 3.12.10 | v24.24.0 | 16,410–18,658 | 18,534 | 2.206 |
| [ubuntu-24.04](https://github.com/mcesamet/mechspc/actions/runs/53320675887/job/165128480776) | 3.12.16 | v24.22.3 | 29,809–44,222 | 35,545 | 94.725 |
| [windows-2025](https://github.com/mcesamet/mechspc/actions/runs/53320675887/job/165128480798) | 3.12.10 | v24.24.0 | 16,771–30,207 | 18,624 | 30.152 |

The Ubuntu trial with a 94.725 ms p99 still averaged over 29,000 packets/s. This is a reason to measure stalls separately from average throughput. Scheduler, filesystem, shared load and cache effects are not controlled. Run `python -m tools.check_compatibility` to reproduce the rows from the frozen data.

## Transfer scope

| Input and direction | Verified case | Known limits and rejection |
| --- | --- | --- |
| [Projects](PROJECTS.md) v2–v5 → Node | One pinned payload for each schema. Recompute calibrated event residuals of +0.25, 0 and −0.25 K. | Changed certificate bytes must produce a checksum error. No original document is embedded. |
| OpenCFD v2312 [VTU](FIELDS.md) → project reference | Reopen the original housing grid and verify the external bytes. | Single static ASCII grid. Matching bytes alone cannot establish a physical sensor position. |
| [SU2 8.6.0](SOLVER_HISTORY.md) → ASCII history and restart → Python | The same Linux-produced files on each host. Recheck 78 iterations and all 153 nodes against the stated steady reference. | Fixed square grid, no physical time. Reject a failed residual or temperature limit. This checks readers on each OS. |
| Register frames → [run archive](RECORDINGS.md) → Python and Node | Three 40,000-packet files, block counts, translated values and index continuity. | Invalid records, incomplete tails and wrong mappings require explicit handling. Device, firmware, live rate and physical durability remain untested. |
| [Industrial clients](INDUSTRIAL.md#compatibility-checks) → bounded captures | Loopback Modbus TCP, MQTT and OPC UA plus virtual classic CAN. Separate jobs test conversion without clients. | No controller setup or measured bus timing. Live SocketCAN requires Linux. |
| [Synthetic TDMS](TDMS.md) → browser and Node | Two complete segments from npTDMS 1.14.0. Check all 16 samples against a reference table and keep a two-interval gap. | Contiguous unscaled numeric waveforms only. No LabVIEW or device qualification. |
| [Plane window stack](OPTICS.md) → RayOptics 0.9.12 and Optiland 0.7.1 | F, d and C lines, mixed glass, two thickness extremes, signed air control and all interface rays. | Ordered parallel surfaces and catalog indices only. No tilt, coatings, aperture loss or physical focus qualification. |
| [FMI 2.0](FMI.md#isolated-execution) → offline Linux child | Separately, the thermal workflow exercises three pinned archives, reset, step and event behavior. | Linux x86-64 only. Other binary digests are rejected. |
| Synthetic serial → [browser measurements](INSTRUMENTS.md#measure-display-delay) | Separate headless Chrome test checks displayed values, exported bytes and bounded stops. | Timing excludes physical presentation and the actual cable. Matrix JSON leaves browser, device and firmware unset. |

Repository synthetic fixtures use the [project license](../LICENSE). Producer programs and example archives are separate. Review the applicable [SU2 license](https://github.com/su2code/SU2/blob/v8.6.0/LICENSE.md), [Reference FMUs license](https://github.com/modelica/Reference-FMUs/blob/v0.0.42/LICENSE.txt) and [OpenModelica source and provenance](FMI.md) before redistribution. The matrix does not repackage these programs.

The [client pins](../tools/industrial/requirements-live.txt) are aiomqtt 2.5.1 and pymodbus 3.17.0 (BSD-3-Clause), paho-mqtt 2.2.0 (EPL-2.0 or BSD-3-Clause), asyncua 3.0.1 (LGPL-3.0-or-later) and python-can 4.7.0 (LGPL-3.0-only). Consult the installed licenses, including transitive dependencies, for the exact distribution. Physical and independent [release evidence](READINESS.md) remains open.
