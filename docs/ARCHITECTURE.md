# MECHSPC system architecture

MECHSPC connects engineering tools, physical measurements and simulation results. Upstream CAD systems retain assemblies, constraints and design history. The workbench keeps the analysis inputs, compares alternatives and records evidence for review.

Open **Developer → Architecture** to follow a connection in either direction, or [view the full-size diagram](architecture.svg). The map describes the software in this checkout. Optional components run only when configured or selected.

![Measurement, design, verification and external interfaces](architecture.svg)

## Runtime connections

The workbench runs in the browser. The default Compose installation exposes the web service on loopback at port 3000. Next.js forwards local API requests to the appropriate service. Labels show the principal data sent in each direction. The verification endpoints are part of FastAPI.

```mermaid
flowchart TB
  subgraph Inputs
    CAD["CAD, catalog and laboratory files"]
    Probe["OpenFOAM probes file T"]
    Grid["VTK XML grid and ParaView"]
    Rig["Measurement interface"]
    Gateway["Python industrial gateway"]
    Archive["Local .mechspc-run archive"]
    Gateway -->|"Decoded events and mapped packets"| Archive
    Rig -->|"Modbus TCP, MQTT, OPC UA, classic CAN"| Gateway
  end
  subgraph Browser
    UI["Workbench and Developer"]
    Link["Radio, power and mission forms"]
    DAQ["Instruments and clock intervals"]
    Plot["Simulation time and temperatures"]
    Inspect["VTK surface and field inspector"]
    Files["Project files and checksum"]
    Review["Lean checks and reviewer controls"]
    UI --> Files
    Link --> Files
    DAQ -->|"Attach frozen capture"| Files
    Plot -->|"Attach temperature file and units"| Files
    Files -->|"Check source and restore"| Plot
    Inspect -->|"Selected field and grid checksum"| Files
    Files -->|"Request matching local file"| Inspect
    Files -->|"Preview and apply"| UI
    Files -->|"Restore inputs"| Link
    Files -->|"Frozen only"| DAQ
    DAQ -->|"Timing metadata and digest on request"| Review
    UI -->|"Selected design"| Review
  end
  Probe -->|"Local file picker"| Plot
  Grid -->|"One local ASCII .vtu"| Inspect
  Inspect -->|"New .vtu export"| Grid
  CAD --> UI
  Rig -->|"Web Serial JSON lines"| DAQ
  Gateway -->|"Local stream or replay"| DAQ
  Archive -->|"Check blocks and select a window"| DAQ
  subgraph Local["Local installation"]
    Next["Next.js routing"]
    API["FastAPI design and mission services"]
    Radio["Rust radio service"]
    Core["Rust calculation library"]
    Verify["FastAPI verification routes"]
    Lean["Compiled Lean reference"]
    DB[("PostgreSQL or SQLite")]
    Next -->|"/api/radio"| Radio
    Next -->|"Design, catalog, exchange and mission"| API
    Next -->|"Checks and reviews"| Verify
    API -->|"PyO3"| Core
    Radio --> Core
    API -->|"Saved design check"| Verify
    Verify -->|"Numeric arguments"| Lean
    Lean -->|"Reference quantities and version"| Verify
    API -->|"Revisions, materials, reviews, missions"| DB
    Verify -->|"Decision history"| DB
  end
  UI --> Next
  Files -->|"Validate engineering inputs"| Next
  Link --> Next
  Radio -->|"Budget via browser"| Review
  Review --> Next
  Files <-->|"Explicit file transfer"| Disk["Local or synced folder"]
  Files <-->|"OAuth drive.file"| Drive["Google Drive"]
  MCP["Read-only MCP over stdio"] --> Next
  UI <-->|"Selected data and reviewed proposals"| AI["BYOK providers or external MCP"]
  Worker["Optional scientific and thermal workers"] <-->|"File exchange"| CAD
```

## Boundaries and failure behavior

| Component | Responsibility | When evidence or access is missing |
| --- | --- | --- |
| [Engineering exchange](EXCHANGE.md) | Imports the supported subset of STEP, DXF, FreeCAD materials, JSON, CSV and laboratory transfers. Validates against the design schema. | A failed preview leaves the draft intact. Keep the source CAD document for full fidelity. |
| [OpenFOAM temperature study](OPENFOAM.md) | Parse one scalar file locally, plot simulation time and preserve the source with a separate checksum. | A missing location is unavailable. A time reset starts another segment. No simulation value enters a device clock or an approval. |
| [VTK grid and ParaView](FIELDS.md) | Display scalar or vector arrays by point or cell, export a stationary grid and link it by content. | A project reopens without the mesh. Select the file again to check its size and digest. No project-supplied path is opened. |
| [Instruments](INSTRUMENTS.md) and [gateway](INDUSTRIAL.md) | Preserve raw packets, corrections, receipt times, gaps and stale indicators. Report bounds only for comparable channels. | A missing clock bound or incomplete declared channel set prevents a timing verdict. The interface has no actuator path. |
| [Design and materials](ENGINE.md) | Computes geometry, cost, material and thermal quantities with the installed engines. The native Rust extension has a Python fallback. | Missing material properties stay missing. Feasibility and numerical agreement have separate indicators. |
| [Radio and mission](RADIO.md) | Rust evaluates the link. Python computes mission constraints and independently evaluates shared link quantities. | A discrepancy prevents a combined mission preview or project import. |
| [Verification](VERIFICATION.md) | Compares selected results with a compiled Lean program and binds a decision to exact evidence. | Partial or failed checks cannot be approved. A checker outage leaves the solver usable. |
| [Calibration review](CALIBRATION.md) | Replay the frozen attachment locally, check reference and document digests, then evaluate eligible readings. | The project includes metadata only. Recheck document bytes on each load. A digest supplies no issuer authentication. |
| [Local recorder](RECORDINGS.md) | Keep gateway frames and readings in indexed blocks. Verify source translations offline and extract a replay with a receipt. | A run stays on the instrument computer. The browser checks a selected interval or all complete blocks. Recovery requires an explicit choice. |
| [Storage](PROJECTS.md) | Persists server revisions, library data, missions and review events. Browser storage holds link inputs and optional radio history. Portable files carry selected inputs. | Opening a project never starts a live device or restores an approval from the file. Local download remains available when Drive is offline if the local services are running. |
| [MCP](MCP.md) and [BYOK](AI_EVALUATION.md) | The local MCP bridge exposes a read-only tool set. A separate browser client can contact an external MCP or a model provider with the user's chosen context. | Neither gets a live measurement subscription or control authority. |
| [Scientific workers](SIMULATION.md) | Run separately using explicit files and isolated dependencies. | Ordinary design work remains available without these workers or a GPU. |

## Inspect or regenerate the map

The same [component and connection list](../apps/web/app/architecture.ts) drives the [interactive workbench](../apps/web/app/ArchitectureMap.tsx) and [diagram generator](../tools/architecture.mjs). The overview groups the most common paths. The interactive component panel shows individual cross-connections. For actual availability, inspect the health endpoints and the running processes.

Run these commands from the repository root with Node 24. The second command also produces a standalone HTML file. All interactive content runs locally. Documentation links open GitHub only when selected.

```sh
node --experimental-strip-types tools/architecture.mjs
node --experimental-strip-types tools/architecture.mjs --html /tmp/mechspc-architecture.html
```

See [release readiness](READINESS.md) for the distinction between implemented paths, synthetic tests and outstanding qualification.
