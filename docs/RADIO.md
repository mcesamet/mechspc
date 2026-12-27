# Radio, signals and spacecraft electronics

Open **Radio & power** to compare a one-way satellite telemetry link. This is an offline analytical model. It does not operate a transmitter. The default example is hypothetical. Radio inputs are independent of mechanical design history. The last valid link is retained in the browser when storage is available. Export the JSON to preserve its inputs, solver identifier, results and 61-point range sweep.

## Reproduce the default case

Use 2,200 MHz, a 1,200 km straight-line path and 3 km/s recession. Set transmitter output to 2 W, gains to 3 and 25 dBi, other losses to 3 dB and both impedances to 50 Ω. Use 290 K system noise temperature, 500 kHz equivalent noise bandwidth, 250 kb/s raw bit rate and a required Eb/N₀ of 10 dB. Set 40% power amplifier efficiency, 1 W auxiliary power, an 8 V bus and an 8 minute contact.

| Quantity | Expected |
|---|---:|
| Free-space path loss | 160.88 dB |
| Received power | −102.87 dBm |
| Signal-to-noise ratio | 14.12 dB |
| Link margin | +7.13 dB |
| Doppler shift | −22.02 kHz |
| Bus power and current | 6 W and 0.75 A |
| Energy per contact | 0.8 Wh |
| Raw data before overhead | 15 MB |

Double the distance. The margin drops by about 6.02 dB. Change only the load to 100 Ω and observe a 2:1 voltage standing wave ratio with 0.512 dB of mismatch loss. Widening the noise bandwidth lowers SNR but preserves Eb/N₀ at a fixed bit rate in the ideal white noise model.

## Model and interfaces

Next.js routes POST /api/radio to Axum. Submit the scenario object from an export. GET /api/radio/health returns ready. The material API schema describes FastAPI routes only. Each field name encodes its unit. Rust rejects unknown fields, missing required inputs and out-of-bounds values. See [the equations and bounds in code](../crates/core/src/radio.rs).

- Convert frequency to hertz and slant range to meters. Wavelength is c/f. Path loss in dB is 20 log₁₀(4πr/λ). One-way delay is r/c. First-order Doppler shift is −fv/c for positive recession speed v.
- For real resistances, Γ = (load − line)/(load + line). Delivered fraction is 1 − |Γ|². Apply this once to the available forward RF power. The line is lossless and the source matched. Use antenna gain excluding this mismatch.
- EIRP equals delivered power times transmit gain in linear units. Ideal on-axis incident flux is EIRP/(4πr²). RMS electric field is the square root of flux times free-space impedance. These values precede other path losses.
- Received power includes receiver gain and aggregate extra losses. Noise power is kTB. SNR is received power divided by noise power. Eb/N₀ is SNR × bandwidth / bit rate. Subtract the user's threshold in dB to obtain margin. The threshold is an input, not a BER-derived specification.
- Capacity is B log₂(1 + Pᵣ/(kTB)) using channel width B in Hz. Ideal coherent BPSK error probability is ½ erfc(√(Eb/N₀)). Extremely low probabilities may underflow. The model assumes ideal synchronization, raised-cosine shaping and sufficient receiver bandwidth. Disregard the BER when bandwidth is insufficient. The design screen separately checks required bandwidth, capacity and margin.
- PA input is forward RF output divided by fractional efficiency. Add auxiliary power for bus demand. Divide by voltage for DC current. Multiply by contact duration in hours for Wh. PA loss plus auxiliaries excludes reflected-power dissipation. The raw bit count assumes continuous transmission and excludes error correction, headers, retransmission and downtime.

## Wave physics and signal controls

The free-space-3 solver accepts older scenarios. The four additional inputs below have defaults for replay. Older stored results retain their original solver identifier.

Near a matched load, the solver uses log1p of the negative squared reflection coefficient to preserve tiny losses. For reflection magnitude at least 0.5 it evaluates the transferred power fraction directly. Transmitter heat adds amplifier loss and auxiliary demand separately so even a small auxiliary load survives at ideal efficiency. The workbench lists all simultaneous failures. See the [precision tests](VERIFICATION.md#numerical-conditioning).

| Field | Range and fallback | Effect |
|---|---|---|
| phase_index | 1–100, default 1 | Compare λ₀/n inside a transparent sample at the carrier frequency. This phase index does not change vacuum path loss or predict group delay |
| aperture_m | 0.001–1,000 m, default 1 | Largest antenna dimension D. Fraunhofer estimate 2D²/λ₀. The UI flags distances below max(2D²/λ₀, 10D, 10λ₀), a conservative screening convention. Check both antennas independently for real installations |
| rolloff | 0–1, default 0 | Raised-cosine BPSK occupied width in kHz equals bit rate in kb/s times (1 + rolloff) |
| channel_khz | 0.001–10⁷ kHz, defaults to noise bandwidth | Width available to fit the waveform and compute ideal channel capacity. Equivalent noise bandwidth still controls receiver noise and SNR |

With frequency f in Hz, period is 1/f, vacuum angular wavenumber is 2π/λ₀ and individual photon energy is hf. The matched effective receive area is Gᵣλ₀²/(4π) with dimensionless gain. SI constants use [BIPM definitions](https://www.bipm.org/en/measurement-units/si-defining-constants). At 2.2 GHz the vacuum wavelength is 0.136269299 m. An index of 1.5 gives 0.0908461994 m. A 1 m aperture gives a 14.68 m Fraunhofer distance.

The Rust mismatch calculation uses 4RₗR₀/(Rₗ+R₀)² to avoid subtracting nearly equal values. See the [Lean equivalence proof and test coverage](VERIFICATION.md). Occupied width is a spectral estimate. The current model does not synthesize or filter waveforms.

## Scope

This is a far-field free-space link estimate. It does not establish line of sight, clearances, antenna patterns, noise figure cascades, polarization, interference, fades, packet delivery, actual receiver acquisition, converter transients, thermal equilibrium or spectrum authorization. It is not a full-wave Maxwell solver or a circuit simulator. Use measured component data and independently verify system margins before hardware decisions.

## Further electrical work

1. Add frequency-dependent complex antenna and feedline data with Touchstone import, calibrated S-parameters and reference-plane tracking. Compare cascades against a network analyzer.
2. Add pulse shaping, receiver filtering, coding and packet overhead. Compare predicted and measured BER curves with confidence intervals.
3. Link contact timing to an orbit and ground station model. Use the existing [power reference](POWER.md) to validate integrated transmitter energy against generation, converter losses, peak current and storage limits.
4. Model converter efficiency, current limits, voltage droop and PCB thermal paths with component-level test cases. Keep full-wave simulation and electromagnetic compatibility measurements separate from link feasibility.

## Independent calculations

Expand **Lean** in Radio & power to inspect 15 rational checks, save a snapshot locally or download verification evidence. The [verification guide](VERIFICATION.md#radio-and-power-dashboard) gives the supported quantities and replay procedure. A negative margin can coexist with complete arithmetic agreement.

## Mission study

Open **Radio & power → Mission study**. Preview uses the current workbench design and current radio settings. Review the station name, orbit, loss allowances, battery and material assumptions. The thin-lens list and exposure record accept JSON as shown in [the worked example](examples/mission.json). Missing exposure evidence stays visible. Defaults are illustrative. Recheck the entered strength, modulus and exposure data against the selected grade.

1. Import the example with **Open mission JSON**. The study shows the imported station and payload. Its 8-minute pass exceeds the ideal visibility duration by about 3.52 seconds even though the radio margin is positive.
2. **Replace workbench and link** changes both drafts. Set the radio duration and the first slot's `transmit_min` to 7.5 to fit this ideal pass. Preview again. Before saving, the browser compares base margin, power, far-field boundary and field strength with the independent Rust implementation. Disagreement blocks the local preview. This check applies to the browser draft, not standalone API requests.
3. Export mission JSON for recovery, or save a shared revision. Save before switching views. The shared history lists the latest 50 records. Loading one calculates a fresh preview. A digest mismatch means inputs have changed. It does not establish authorship or guarantee identical solvers.

### Engineering limits

- **Radio** uses the existing free-space inputs. Enter additional atmospheric loss, linear polarization angle and fade allowance only once. The polarization loss is −20 log₁₀(cos θ) dB. The rate ceiling is the minimum of the adjusted Shannon capacity, raised-cosine BPSK channel limit and the bit rate at zero adjusted margin. Requested MB excludes coding and protocol overhead. A single field limit at the receiver does not qualify equipment for EMC.
- **Visibility** uses Earth radius 6371 km, gravitational parameter 398600.4418 km³/s², a stationary observer and a circular overhead track. For elevation mask e and orbit radius r, the half-angle is acos(6371 cos(e)/r) − e. Divide twice this angle by orbital angular speed. Station is a label. This ideal duration ignores rotation, terrain, real orbital elements and acquisition delays. All transmissions must fit within one pass from first start to last end.
- **Energy** follows 1–96 ordered slots over at most one day. Transmission starts at each slot boundary. Solar power equals panel peak times the slot percentage. Subtract other loads and the active radio bus draw. Multiply surplus by one-way efficiency and divide deficits by it. The minimum includes the initial state and each change in load. Negative energy represents unmet demand. See [power assumptions](POWER.md).
- **Structure** uses tensile force divided by annular area and linear axial strain. The first fixed-free rod mode is √(E/ρ)/(4L). Check slenderness, supports and material suitability independently. The rod approximation is particularly limited for windows. The mass ranking uses only workbench constraints. Apply mission checks separately to each candidate.
- **Exposure** compares reported total mass loss and collected volatile condensable material against illustrative 1% and 0.1% thresholds. Dose and UV duration use supplied limits. Oxygen fluence times erosion yield gives lost thickness. No environmental loads are inferred from orbit altitude.
- **Optics** propagates height and slope in air by a translation followed by thin refraction at each element. A positive focal length converges. Zero system power leaves focal length and back focus undefined. The example gives a 4× afocal telescope. The thin-lens matrix is separate from the three-line window analysis and omits aberrations and vignetting.

### Storage and trust

Send the mission object to `POST /api/missions/preview` for normalized inputs and results. Use `POST /api/missions` to append a snapshot. Read summaries at `GET /api/missions` and individual snapshots at `GET /api/missions/{identifier}`. With [reviewers configured](MATERIALS.md), each archive operation requires a bearer token. All configured reviewers can read the entire archive. The UI clears the credential after each action. Without configured reviewers, access is shared within the deployment. Keep it private. The preview and local MCP tool have no archive write capability. Never put secrets into mission fields. Saving includes all stocks, references and bench data.

## Offline mission search

Run in the repository root with uv and Python 3.12. Use an exported mission or the example. A saved result is recomputed first. A difference stops the study and lists changed fields. Verify the same source revision and numerical backend before investigating differences. The check does not authenticate files or restore the database.

```sh
uv run --project services/api --frozen python tools/mission_study.py docs/examples/mission.json --workers 2 > study.json
python -c 'import json; print(json.dumps(json.load(open("study.json"))["search"]["best_mission"]))' > candidate.json
```

The sweep compares 50%, 75%, 93.75% and 100% of every scheduled transmission duration at 50%, 75% and 100% of both power and bit rate. Slot lengths are fixed. One to four CPU workers may run simultaneously. Each case must pass nominal conditions and a second calculation with additional fade and less solar input. Defaults are 1 dB and 10%. Override these with `--extra-fade-db` and `--solar-loss-pct`. The search maximizes requested data, breaking ties by lowest radio energy. It is a discrete comparison with two scenarios. It cannot establish statistical confidence or a global optimum.

Check that `best_mission` is non-null before importing candidate.json in **Mission study**. In the synthetic example 27 of 36 candidates pass. The selected 1 W, 250 kb/s, 7.5-minute candidate requests 14.0625 MB for 0.4375 Wh of radio energy. Orbit-specific visibility, physical tests and independent review remain separate.

### DC operating point

With ngspice installed, append `--lead-ohm 0.1` to the study command. This runs a generated DC netlist for the original schedule's peak load. Only validated numbers enter the generated file. The ideal bus drives a series lead resistance and a current sink at peak watts divided by nominal voltage. The example gives 7.9 V at the load. The worker checks agreement with Ohm's law and returns both results and the deck. This approximation excludes converter regulation, temperature, transients, solar support and battery internal dynamics.

## Sampled station visibility

```sh
uv run --project services/api --frozen --with sgp4==2.27 python tools/mission_contacts.py docs/examples/mission.json docs/examples/station.json > contacts.json
```

The [station example](examples/station.json) uses the historical Vallado verification case 00005 already exercised in the [scientific worker](../services/scientific/worker.py). This eccentric orbit is separate from the illustrative 550 km circular orbit in the browser. The station label must match. Supply latitude, east-positive longitude, ellipsoidal height in km and two checksum-bearing lines for a custom track. Use 1–48 hours starting at the element epoch.

SGP4 supplies TEME position and velocity. The observer uses the WGS84 ellipsoid and approximate Greenwich mean sidereal time with UT1 equal to UTC. Samples are 10 seconds apart. Each visible interval reports its first and last visible sample, maximum elevation, peak absolute Doppler, minimum adjusted margin and contiguous samples with nonnegative margin. A duration fit checks the span from first to last transmission. Rate, acquisition, interference, pointing, precise timing and power still require separate review.

Six visible intervals appear during the example day. Only one contains nonnegative margin and its sampled span is 360 seconds. The 480-second request cannot fit. Constant losses and gains, discrete sampling and neglected polar motion limit accuracy. Never use this example as a live contact schedule.
