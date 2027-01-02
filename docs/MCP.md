# Local MCP bridge

The optional Model Context Protocol server lets an assistant use the running mechspc workbench. The assistant supplies arguments and explains the results. FastAPI and the Rust radio service perform the calculations. This bridge has no dependency on an AI provider or GPU.

## Install and verify

Start the [Docker stack](../README.md#run-locally-with-docker) on the same machine as the MCP client. Install [uv](https://docs.astral.sh/uv/), then run the following from the repository root. Keep the full checkout because the bridge shares the workbench's validation modules and engineering guides.

```sh
docker compose up -d --build --wait
cd services/bridge
uv sync --frozen --python 3.12
uv run --frozen python smoke.py
```

The smoke test starts a child process and performs a real MCP handshake. It reads the guides, checks that forbidden requests fail, and compares results with worked examples. Two SDK warnings about unlisted tools are expected when it tries disabled library access and an unsupported save operation. A successful run ends with a message confirming that the checks passed. The test expects the Rust engine from Compose.

## Connect your client

Use a client supporting local stdio servers. Replace the two absolute paths below with paths inside your checkout. Merge the entry into the client's existing configuration and restart the client. No long-running MCP daemon or additional network port is required.

```json
{
  "mcpServers": {
    "mechspc": {
      "command": "/absolute/path/mechspc/services/bridge/.venv/bin/python",
      "args": ["-I", "/absolute/path/mechspc/services/bridge/bridge.py"],
      "env": { "MECHSPC_PORT": "3000" }
    }
  }
}
```

On native Windows use `.venv/Scripts/python.exe` and absolute paths with forward slashes. For a client using TOML, such as Codex, the equivalent entry is

```toml
[mcp_servers.mechspc]
command = "/absolute/path/mechspc/services/bridge/.venv/bin/python"
args = ["-I", "/absolute/path/mechspc/services/bridge/bridge.py"]

[mcp_servers.mechspc.env]
MECHSPC_PORT = "3000"
```

The isolated Python interpreter uses only the installed environment and the checkout's API modules. Set `MECHSPC_PORT` to your web port if you changed `PORT` in Compose. Restart the client after changing settings. Run `uv sync --frozen` inside `services/bridge` after a dependency update.

## Try a reproducible study

Ask the client to call `workbench_health`, then `example_inputs` with `{"case":"spacer"}`. Pass the returned `arguments` directly to the named tool. For a saved JSON export use its `design` object alone. The workbench recalculates all results.

> Compare the three example stocks at 40 K. Show mass, peak movement and cost with margins. Repeat at 60 K. Name the solver, distinguish missing evidence from exceeded limits, and explain what changed.

At 40 K the alloy has 6.6 µm of drift margin. At 60 K its 27.6 µm movement exceeds the 25 µm limit. The polymer fails on drift and steel exceeds the mass limit in both cases. These examples use synthetic stock and prices.

| Tool | Inputs and behavior |
|---|---|
| `workbench_health` | Empty object. Checks the database, material engine and radio service. Reports whether library search is available. |
| `instrument_summary` | Optional [single channel grant](INSTRUMENT_ANALYSIS.md#grant-local-read-access). Accepts only `{}`. No readings or live access. |
| `example_inputs` | Choose `spacer`, `sweep`, `composition`, `csv` or `radio`. Returns the tool name and a complete sample request. |
| `inspect_design` | A design with 1–30 stocks. Set `quantity` and [pack terms](MATERIALS.md#compare-supplier-orders) to compare supplier orders. Returns normalized inputs, solver, order cost and yield, peak drift, optical results where applicable, quote and review status, margins and zero-based dominance indices. |
| `preview_exchange` | Validate a project, patch, DXF profile, material file, polymer grade evidence, lab run or FEniCSx result using a base design and supplied text. Runs locally with no network or storage access. See [Exchange](EXCHANGE.md). |
| `run_sweep` | Supply a design, parameter, low, high and count. Accepts 2–101 points across `delta_k`, `start_c`, `length_mm` or `outer_mm`. |
| `composition_bounds` | Mass or atomic bands and optional balance. A 1–2% Mg range with Al balance gives 98–99% Al. |
| `preview_materials` | CSV text and optional existing names. Check all row errors. Nothing is saved. |
| `search_references` | Search offline identities by `kind` (chemical, polymer or mixture), `q`, `limit` and `offset`. Separate from private stock. |
| `verify_design` | Recompute selected engineering outputs with Lean. Report skips, disagreement and unavailable checks explicitly. |
| `glass_catalog` | Empty object. Returns twelve optical grades with source and temperature limits. Prices remain unknown. |
| `preview_mission` | A [mission input](examples/mission.json). Computes a local screening result without reading or saving revisions. No reviewer credentials are needed. |
| `radio_budget` | A radio scenario. Returns the solver, inputs, budget and 61-point range curve. The example uses 0.8 Wh over eight minutes. Check far-field distance and occupied bandwidth before using the margin. |
| `search_materials` | Optional. Search latest saved stocks with a nonempty `q`. Filters include `status`, `priced`, `max_price`, `offset` and `limit` (1–10). |

The resources `mechspc://guides/exchange`, `mechspc://guides/materials`, `mechspc://guides/temperature`, `mechspc://guides/glass`, `mechspc://guides/radio` and `mechspc://guides/verification` expose fixed Markdown guides. Clients without resource support can use all tools.
The read-only resource `mechspc://guides/equations` returns the local JSON register. Compare its revision with the revision in calculation results before interpreting a field mapping.

## Trust and limits

- Remote calculations target fixed routes at `127.0.0.1`. The host chooses the port. Tool arguments cannot supply URLs, paths or HTTP methods. The bridge ignores proxy settings and refuses redirects. It exposes no file browser, command execution, revision history, review or save tools.
- To enable saved materials, set `MECHSPC_MCP_LIBRARY` to `"1"` in the client's server environment. This grants search across the shared library, including source notes, quotes and lot details. Pagination limits response size and provides no access control. Remove the setting and restart to disable it.
- Local execution does not ensure local processing by the assistant. Check [security guidance](../SECURITY.md) before sending sensitive designs. Treat free text as untrusted. Model output cannot establish flight readiness.
- Per process, at most four workbench calls run concurrently. A 15-second deadline includes waiting for a slot. The bridge checks decoded tool arguments up to 256 KiB and limits upstream bodies and serialized results to 512 KiB each. The MCP envelope and duplicate text representation add overhead. Split large comparisons, reduce sample count or request smaller pages.
- If the client times out, check `docker compose ps` and both [health endpoints](../README.md#3-verify-the-installation). If a response fails validation, ensure the web stack and bridge use the same checkout. Failures return MCP tool errors without forwarding upstream error pages.

## Regression tests

From `services/bridge`, run the unit suite without Docker. The final command needs a running stack and exercises optional search using a synthetic query. Use a disposable library.

```sh
uv run --frozen coverage run -m pytest -q
uv run --frozen coverage report
uv run --frozen python smoke.py --test-library
```

The browser also acts as an optional [Streamable HTTP client](EXCHANGE.md#external-mcp-and-guided-mapping). This separate client can pass a reviewed external tool result to the import preview or the BYOK mapping prompt. The stdio server never forwards credentials or makes provider calls.


For [polymer screening](MATERIALS.md#polymer-grade-screening), use `search_references` to obtain an exact code. Pass the matching stock and evidence text through `preview_exchange` with format `polymer`. Use the returned design in `inspect_design` or `run_sweep`. Read `identity_report.tg_margin_k` with `missing` and `exceeded`. External HTTPS servers can accept a separate browser bearer token. Never put tokens into tool arguments or provider prompts.

## Source and bench review

Call `preview_exchange` with the current base and [evidence JSON or series CSV](EXCHANGE.md#property-evidence) as text with format `evidence` or `series`. Inspect the returned design and read the row's `source_comparison`. After an operator chooses a record, preview `select_source` using JSON text with stock, quantity, zero-based index, snapshot from that group and rationale. Keep the original readings. The snapshot guards against using an older comparison.

Inspect a [stack project](examples/camera-stack.json) using its inner design. The row carries `stack`, a setup `binding` and a `bench` result when applicable. Use the binding from the measured setup when recording a new run. Never refresh a stale binding to reinterpret old readings.

## Read one archived summary

Archive access is disabled in the bridge by default. The optional `mission_summary` tool takes no arguments. It returns an identifier plus adjusted link margin in dB, battery reserve margin in Wh, ideal visibility in minutes and an issue count. It cannot list the archive. It excludes mission names, reviewer names, geometry, readings, issue text and source records.

1. Configure [reviewer authentication](MATERIALS.md) on the API and save a mission. Copy its revision UUID from the save confirmation. Review the whole deployment's access controls before sharing any results. The workbench's ordinary design and material interfaces still assume a trusted deployment.
2. For [file-based access](ACCESS.md), add a time-limited entry in `readers` and skip the static environment configuration in this step. For static access, generate a separate random token for the revision using the reviewer guide's procedure. On the API set `MECHSPC_MISSION_READERS` to a JSON object mapping each permitted revision UUID to its own lowercase SHA-256 token digest. Keep `MECHSPC_REVIEWERS` configured. Reader and reviewer digests must be distinct. Recreate the API service after configuration changes. An invalid reader configuration can block mission archive access.
3. In the trusted MCP host's secret store, set `MECHSPC_MCP_MISSION_ID` to the chosen UUID and `MECHSPC_MCP_MISSION_TOKEN` to the matching raw reader token. Restart the bridge. Never paste a credential into a model conversation, project file or tool arguments. Leave library search off unless separately needed.
4. The bridge sends the fixed identifier to `POST /api/mission-summary` with a bearer token. It checks the returned identifier and rejects extra fields. The token cannot authorize archive browsing, full reads, writes or reviewer decisions. Remove the reader mapping and restart the API to revoke it. Remove the matching host secret as well.

The summary reflects the stored calculation. Reopen the revision and recalculate before relying on a result after a solver update. This static token mechanism has no automatic expiry or delegated consent flow.
