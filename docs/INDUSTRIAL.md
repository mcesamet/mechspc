# Industrial measurement gateway

A Python process on the instrument computer reads an explicit list of sources. It converts each frame into one or more [MECHSPC v1 readings](INSTRUMENTS.md#connect-a-measurement-source) and saves a local capture for **Instruments**. The web server needs no drivers or device credentials. No readings go to a database, MCP tool or model provider.

## Start offline

Download the [synthetic motor capture](examples/industrial-capture.json) and select **Instruments → Replay capture**. Six channels appear. The last readings include 2,250 rpm, −0.27 N·m, 24 V, 3.5 A, 38.2 °C and 270°. The MQTT counter skips one sample on each of two channels. Expect two sequence gaps and **Clock alignment unknown**. Only the two supply channels have clock bounds.

To reproduce it with Python 3.12, run these commands from the repository root. No third-party packages, device access or network are needed.

```sh
mkdir -p instrument-runs
python -m tools.industrial docs/examples/industrial.json --check
python -m tools.industrial docs/examples/industrial.json --events docs/examples/industrial.ndjson --output instrument-runs/example.json
python -m unittest -v tools.test_industrial
```

The [mapping](examples/industrial.json) defines the sources. Each [offline event](examples/industrial.ndjson) pairs a decoded transport frame with its device name, host Unix receipt time in microseconds and monotonic elapsed milliseconds. The same translators process live frames. Offline mode never opens a device connection. Choose a fresh output name for every run. The repository ignores `instrument-runs/` at its root.

For [long recordings and recovery](RECORDINGS.md), use `--archive` in place of `--output`. Run `--verify-archive` with the original mapping to check the full file and repeat every translation offline.

## Map a source

Use `{"format":"mechspc.industrial/1","sources":[…]}`. Keep only the sources you intend to read. Assign a unique device label to each source block. Use separate labels for multiple register ranges, topics, nodes or identifiers on a single physical instrument. Review all addresses, units, encodings and limits against the equipment manual. The example addresses are fictional.

| Protocol | Connection and selection | Accepted measurements | Clock evidence |
| --- | --- | --- | --- |
| `modbus` | TCP host, port, unit_id 1–247, function 3 (holding) or 4 (input), zero-based address, count 1–125 | One contiguous register block. Bytes within each received word start in network order | Gateway receipt |
| `mqtt` | Host, port, explicit tls boolean, one literal topic, MQTT 3.1.1, QoS 0 | One UTF-8 JSON object up to 4,096 bytes. Each channel names a numeric field. Retained snapshots are skipped | Set source_time to true for publisher time or false for gateway receipt |
| `opcua` | An explicit opc.tcp endpoint and port. Anonymous user, optional signed and encrypted application channel. One NodeId such as ns=2;s=Temperature or ns=2;i=17 | One numeric scalar with Good status 0 and SourceTimestamp. Repeated cached polls are suppressed | SourceTimestamp in Unix microseconds |
| `can` | Linux SocketCAN interface already configured by the operator. Decimal frame_id and explicit extended flag | Classic data frames with exactly length bytes (1–8). Remote, error and FD frames are ignored | Interface receipt timestamp rounded to microseconds |

Modbus TCP and OPC UA require `period_ms` from 100 to 60,000. This is the wait after each read. Network delays add to it. Each source runs independently. For MQTT source time, include integer `seq` and `t_us` in the object. A publisher may supply either the pair `offset_us` and `uncertainty_us` or a [bounded clock reference](INSTRUMENTS.md#clock-evidence) in `sync`. These metadata keys are reserved. In receipt mode omit all source timing metadata, including the sequence. An OPC UA mapping can include a `sync` object for its SourceTimestamp clock. Only PTP and NTP references apply to these polled values. The local Modbus and CAN receipt paths cannot claim a source clock bound. Other sources use a local frame counter. A continuous local counter cannot show losses before ingestion. Neither a host timestamp nor the presence of an OPC UA source time proves clock alignment.

Each channel specifies `channel` and `unit`. Binary channels also specify a zero-based `byte` within the returned block, `type` (u8, i8, u16, i16, u32, i32, f32 or f64) and `order` (big or little). For 32-bit values, word-swap reverses two big-endian 16-bit words. This supports byte-aligned fields. CANopen object dictionaries, DBC bitfields and CAN FD need separate translators.

The conversion is `raw × scale + bias` with defaults 1 and 0. Optional `calibration` and `u` carry a label and standard uncertainty in the output unit. The gateway checks the clock envelope and preserves it. Instruments applies the signed rate correction. The [calibration review](CALIBRATION.md) checks declared applicability separately. Supply reading uncertainty excluding the correction only when the source budget supports this interpretation. Use a known reference before trusting a conversion.

## Connect deliberately

**Use only authorized measurement interfaces.** Read requests, subscriptions and polling still generate traffic. Some devices change internal state on read. Use an isolated test network, least-privilege permissions and independent protection. For CAN, configure a hardware listen-only interface if the bus must remain passive. The gateway sends no CAN frames, changes no interface settings and provides no actuation or device write commands.

Install optional clients in a separate Python 3.12 virtual environment. The [requirements](../tools/industrial/requirements-live.txt) pin the direct clients. [PyModbus](https://github.com/pymodbus-dev/pymodbus), [aiomqtt](https://github.com/empicano/aiomqtt), [Paho](https://github.com/eclipse-paho/paho.mqtt.python), [asyncua](https://github.com/FreeOpcUa/opcua-asyncio) and [python-can](https://github.com/hardbyte/python-can) retain their respective licenses. The following commands assume a POSIX shell.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install --only-binary=:all: -r tools/industrial/requirements-live.txt
python -m unittest -v tools.test_industrial_live
```

The client tests use local TCP peers and an in-memory CAN bus. No real equipment is required. Copy the example to `instrument-runs/bench.json`, remove unused sources and replace the remaining settings with verified ones. Run the first command to validate the mapping. Run the second only after reviewing the targets.

```sh
python -m tools.industrial instrument-runs/bench.json --check
python -m tools.industrial instrument-runs/bench.json --live --seconds 30 --output instrument-runs/run.json --stream instrument-runs/run.ndjson
```

Only `--live` connects. Unencrypted network clients default to literal 127.0.0.1. Prefer an authenticated local proxy or tunnel. The explicit `--allow-plaintext` flag allows remote unencrypted traffic for isolated measurement networks. MQTT with `tls: true` uses the system CA store by default and verifies the host. For remote equipment, use the protected connections below. Keep credentials out of the mapping. Use DNS names or IPv4 addresses. Set broker message size and rate limits. QoS 0, bounded incoming queues and OS buffers can lose measurements under load.

## Protected connections

For MQTT, set `"tls": true` and add `"profile": "SUPPLY"` to the source. For secure OPC UA, add `"profile": "BEARING"`. Use uppercase names of up to 32 characters with digits and underscores allowed after the first letter. Match the host and port or entire endpoint exactly in a separate, operator-controlled profile file. The following example assumes a local broker on port 8883 and a secure server on 4840. Replace them and the referenced files with your lab's settings.

```json
{
  "format": "mechspc.profiles/1",
  "profiles": {
    "SUPPLY": {
      "host": "127.0.0.1",
      "port": 8883,
      "ca": "broker-ca.pem",
      "client_certificate": "reader.pem",
      "client_key": "reader-key.pem"
    },
    "BEARING": {
      "endpoint": "opc.tcp://127.0.0.1:4840/bench/",
      "application_uri": "urn:lab:mechspc",
      "client_certificate": "station.der",
      "client_key": "station-key.pem",
      "server_certificate": "bearing-server.der"
    }
  }
}
```

Keep this file and its keys in a private directory outside the repository. Paths must resolve inside that directory. Add `--profiles /path/to/connections.json` to the live command. Mapping checks and offline conversions do not access the profiles. A selected profile is mandatory for live use, even on loopback. Failure does not trigger an unprotected retry.

- **MQTT** can use a private CA bundle, a client certificate and key pair, or both. Omit `ca` to use the system roots. A profile with `username` requires the corresponding `MECHSPC_SUPPLY_MQTT_PASSWORD` environment variable. Set it through a trusted secret manager. Prefer a subscribe-only broker account restricted to the configured topic.
- **OPC UA** uses Basic256Sha256 with SignAndEncrypt. Obtain the exact server certificate through a trusted channel and register the station certificate with the server. The client pins the peer, checks its validity interval, application URI and key usage. The client application URI must match its certificate. User access is anonymous within that protected channel. Enforce read-only access on the server. Review certificate renewal and revocation separately. This mode does not fetch a revocation list.
- For encrypted PEM keys use `MECHSPC_SUPPLY_KEY_PASSWORD` or `MECHSPC_BEARING_KEY_PASSWORD`, substituting your profile name. Never commit a key, password or real deployment profile.

## Watch a local run

1. Start the recorder with `--stream` and either `--output` or `--archive` on the same computer as the browser.
2. In **Instruments → Follow gateway**, choose the new **run.ndjson** file. Use a browser with the File System Access picker on localhost or HTTPS. The browser reads the selected file locally every 250 ms. The initial age includes time since the first packet arrived. Keep the system clock stable during the run.
3. **Stop** only detaches the viewer. The recorder ends at its own duration or capacity limit. Opening a finished stream later can show stale readings. Use **Replay capture** with **run.json** to inspect the original timeline or if file access is unavailable. With an archive, use **Long recordings and recovery** to inspect a window from the finished file.

The viewer checks the run identifier, expected channel count and packet count. It waits for complete lines and rejects truncation. An incomplete channel set takes precedence over the timing verdict even after exporting and replaying a partial run. A hard process failure can leave the viewer waiting without an end marker. Stop viewing if the recorder has exited. Do not replace, edit or share an active file. The run identifier detects accidental file changes and does not authenticate the writer. An export while a run is incomplete is a partial record. Sampling rate, file polling and display refresh all differ. This path does not provide deterministic real-time behavior.

## Compatibility checks

The [industrial jobs](../.github/workflows/materials.yml) run the offline and live client tests with Python 3.12 on Linux x64, Windows x64 and macOS on Apple silicon and Intel. On Windows, use `py -3.12` to select the interpreter and `.venv\Scripts\python.exe` to run commands inside the environment. Create the local output directory before running the recorder.

| Path | Automated evidence | Remaining validation |
| --- | --- | --- |
| Modbus TCP | Both read functions against a local peer, including CLI file output | Device register layout and safe polling rate |
| MQTT | Local broker fixture, exact subscription, retained message exclusion and mutual TLS | Real broker policies, queue saturation and reconnect behavior |
| OPC UA | Local server, cached values, timestamp preservation, protected session and wrong peer rejection | Vendor namespace stability, certificate management and access rules |
| Classic CAN | Standard and extended identifiers on a virtual bus | Physical SocketCAN on Linux, controller setup and timestamp quality |
| Web dashboard | Headless Linux Chrome, simulated file selection, growing files and replay of Python output | Native file picker permissions and concurrent file access on each OS |

A green software test does not certify a controller, a clock or a physical bus. Windows and macOS can replay CAN captures. Live CAN requires Linux SocketCAN.

## Capture limits and recovery

The optional stream is append-only UTF-8 JSON Lines with a run header, normalized packets and a final count and reason. The JSON output is a complete replay document. Files contain normalized observations, clock and calibration metadata. Keep them private. Retain the mapping and original equipment logs separately if you need an audit trail.

The mapping permits 16 sources, 64 channels and 64 KiB. Offline events are limited to 32 KiB per line. A live run lasts 1–3,600 seconds (default 30). With `--output`, the gateway stops before a complete frame would exceed 5,000 packets or 4 MB. With `--archive`, that limit ends only the optional stream. The archive retains complete frames up to its [storage limits](RECORDINGS.md#storage-and-live-acquisition). The final recording must contain data from every configured source. An invalid frame, a disconnect or a missing source fails the run. Inspect the source settings and availability, then use new filenames. A stream ending in error or missing its final record is incomplete. A stopped browser cannot stop the separate Python process.

This diagnostic path is for bench observations. Timing certification, high-rate archival, hardware interlocks and closed-loop control remain separate work in the [delivery plan](INSTRUMENTS.md#phase-8-delivery-plan).
