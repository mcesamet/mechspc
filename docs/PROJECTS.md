# Portable projects and Google Drive

Use **Project files** in the header to save a working copy or reopen one. The `.mechspc` extension identifies the workbench and the enclosed version marker describes the schema. The file is UTF-8 JSON readable with a text editor. This project-specific extension has no operating system registration requirement. Keep upstream CAD files, raw laboratory reference records and calibration certificates alongside the project.

## Try a round trip

1. Download the [camera and timing example](examples/camera-and-timing.mechspc). Its mission and two-channel motor data are independent synthetic examples in one file. No model-to-device binding is implied.
2. Choose **Project files → Open a project or existing JSON**. Select the file and check the design, material count, mission, radio settings and capture summary.
3. **Apply to workspace** replaces the inputs after validation. A file with a design clears optional sections it omits, so an unrelated capture cannot follow the new project. A standalone radio or capture JSON file changes only that section. Save pending edits first. An active instrument session will stop.
4. Inspect the inputs under **Radio & power → Mission study**. Use **Preview mission** to calculate a new result. In **Instruments**, the attached recording opens frozen. Expect a 381 µs envelope at a 1,000 µs tolerance and one late packet. **Check timing with Lean** sends timing evidence to the verification API.
5. Make a change and choose **Project files → Download .mechspc**. You can also choose **Save as…** on supported browsers. Open the saved copy and check the preview again.

## Save an existing study

| Starting point | How to include it |
| --- | --- |
| Workbench or previously saved revision | Open the design from **History**, or load the JSON from a previous export. The design includes the current stocks, geometry, project limits, costs, evidence and optional camera and bench setup. |
| Existing `mechspc.project/1`, bare design or saved revision JSON | Open it in **Project files**, inspect and apply. Download the new format to create a separate copy. The original remains available. |
| Radio link | Open **Radio & power** to recover a browser draft or load an exported link report. Select the radio option when saving. |
| Mission | Open a mission export or restore a shared mission revision. Enter or preview mission inputs. The mission and link must use a consistent transmission duration. |
| Instrument run | Stop acquisition and choose **Attach capture to project**, or load a `mechspc.capture/1` file. Use **Replace project capture** after changing the chosen run or timing tolerance. A standalone capture uses the final packet time and a default 1,000 µs tolerance. |
| [Long recording](RECORDINGS.md) | Inspect an interval and open it frozen. Attach the capture, then download its receipt separately. The project stores only the capture and timing settings. Keep the original archive and mapping for [offline comparison](RECORDINGS.md#reproduce-the-window-with-node-24). |
| [OpenFOAM temperature history](OPENFOAM.md) | Confirm units, producer and region in **Instruments**. Choose **Attach probes to project**, then include the source when saving. [Try a project with both attachments](examples/probe-and-timing.mechspc). |
| [VTK and ParaView fields](FIELDS.md) | Use **Link grid to project**. Keep the original `.vtu` file separately. Reopen [this linked project](examples/linked-fields.mechspc) and select its [original grid](examples/openfoam/housing.vtu) to verify the reference. |
| CAD, laboratory file, material library or partial change | Use [Exchange](EXCHANGE.md) to merge the supported inputs into a design. Keep the original source document for anything outside that schema. |

Valid inputs can be saved while an engineering study is incomplete. An unavailable property can stay unknown. Correct invalid geometry or omit a malformed optional study before saving. The project file holds inputs. Server revision history, reusable library versions, raw upstream CAD documents, model-provider keys, Google access tokens and calculation approval records stay outside the file. Inherited material-review claims require local validation. Imports detach foreign library version references.

## Connect Google Drive

**With Drive for desktop**, choose your synced folder in **Save as…** or move the downloaded file into the folder. Reopen a synced file with the same local file picker. Verify sync in the Drive client. This path works without configuring an OAuth client for MECHSPC.

**Direct browser access** uses [Google Identity Services](https://developers.google.com/identity/oauth2/web/guides/use-token-model) and [Drive API v3](https://developers.google.com/workspace/drive/api/guides/manage-uploads).

1. In a Google Cloud project you manage, enable the Google Drive API and configure the consent screen. Add approved test users when the Google app is in testing.
2. Create an OAuth client of type **Web application**. Add the exact authorized JavaScript origin of the workbench, including scheme, hostname and port. For example, `http://localhost:3000` and `http://localhost:3810` are different origins. Use HTTPS for a hosted installation. Avoid opening the default trusted local stack to the public internet.
3. Enter the public client ID ending in `.apps.googleusercontent.com` in **Project files → Google Drive**. Administrators can set `GOOGLE_DRIVE_CLIENT_ID` in the Compose environment and recreate the web service to prefill the same ID. The ID is public. Never supply a client secret, password or API key here.
4. Select **Connect Google Drive**, allow the sign-in window, then select **Continue with Google**. Confirm the app and account. Access uses the [`drive.file` scope](https://developers.google.com/workspace/drive/api/guides/api-specific-auth) for files created by or explicitly opened with the application. MECHSPC requests no additional Google scopes.
5. Choose **Review upload**. Inspect the file name and included sections. Review raw lines, quotes and source records for private information. Including a probe file transfers every location and time segment, even when viewing a single probe. A linked grid contributes selected field details and a checksum. Back up the grid separately. Select **Save new copy to Drive** to create a file in My Drive. Each save makes a new file, even when the name matches an earlier one. No file is automatically shared.
6. **Drive copy verified** appears after the browser reads the new file back and compares it with the original. Choose **List Drive projects** to browse this app's copies, newest first. Select a file to validate it locally and preview the inputs before applying.
7. **Disconnect** or close **Project files** to discard the browser grant. Connections expire and require a new sign-in. To remove an existing Google authorization, use [Google account connections](https://myaccount.google.com/connections).

The Google library loads in a separate sign-in window after a user action. A random, origin-scoped channel carries a short-lived access token back to the workbench. Requests to Drive go directly from the browser to Google. MECHSPC keeps the token in memory while the dialog is open. Ordinary input validation still uses the configured local design and radio services. The raw capture and temperature file stay in the browser unless the user chooses a transfer.

If sign-in is blocked, check the JavaScript origin, browser popup permissions and Google Workspace policy. A denied request, quota error, missing scope, interrupted read-back or an expired grant cannot confirm a save. An interrupted upload may already have created a file. Check Drive before retrying. The list filters on the private application property `mechspc=project`. Manually uploaded copies and files created with a different app may require the local file picker.

## File contract

| Field | Meaning |
| --- | --- |
| `format` | `mechspc.project/2` for plain projects and optional captures, `mechspc.project/3` with embedded probes, `mechspc.project/4` with an external grid link and optional probes, `mechspc.project/5` with a calibration reference and capture |
| `sha256` | Lowercase hexadecimal SHA-256 of the UTF-8 bytes of `JSON.stringify(payload)`, without extra spaces or a final newline. Preserve the property order used by the writer. |
| `payload.design` | Required workbench design including its stock snapshots |
| `payload.radio` | Optional radio scenario in the current service's explicit units |
| `payload.mission` | Optional mission settings, excluding the shared `design` and `radio`. Both are required when including a mission. |
| `payload.capture` | Optional `recording`, `frozen_ms` and `tolerance_us`. The recording retains raw lines, source and receipt clocks, elapsed time, sequence information and optional declared channel count. |
| `payload.probes` | Required in version 3, optional in versions 4 and 5 and excluded from version 2. The [attachment contract](OPENFOAM.md#what-a-project-keeps) includes all source text, a separate SHA-256 digest, field, region, producer, units and selected probe and segment. |
| `payload.grid` | Required in version 4 and optional in version 5. The [external link](FIELDS.md#keep-a-link-in-a-project) records a byte count, SHA-256, producer, region, coordinates' unit, optional time and time unit, array association, name and unit. No file paths or raw grid values are included. |

Version 5 requires `payload.calibration` with the [reference](CALIBRATION.md) text in `source`, its UTF-8 `source_sha256` and the `capture_sha256` of the validated recording serialized with JSON.stringify. The raw certificate, path, local document match and derived values stay outside the project. The reference includes instrument and lab identifiers. Excluding the capture also excludes calibration. Replacing the capture clears the link.

For an older reader, uncheck **Include calibration reference**, **Include VTK link** and **Include attached OpenFOAM source** as needed and save a separate copy. Keep the original with its linked file. Opening an unsupported version fails before applying any inputs.

The checksum detects accidental changes. Anyone editing the file can recalculate it. It supplies neither encryption nor proof of authorship. Unknown versions, duplicate keys, invalid UTF-8, excessive nesting and inconsistent checksums fail before import. The project limit is 8,000,000 bytes, the capture limit is 4,000,000 bytes of serialized packets or 5,000 packets, and the design passes through the existing two-million-character exchange limit. Keep backups private.

## Offline evidence check

For a versioned model-to-channel binding, see the [synthetic comparison](EVENT_COMPARISON.md).

Use Node 24 to verify the file checksum without connecting to any service. Supply an optional downloaded timing report to compare every submitted clock interval, sample age, capture digest and timing decision input with the frozen capture. The utility also checks embedded probe source bytes, parses the temperature file and reports the selected probe, units, counts and unavailable locations. It does not calculate a physical error or approve the simulation. It leaves the files unchanged.

```sh
node --experimental-strip-types tools/check_project.mjs docs/examples/camera-and-timing.mechspc
node --experimental-strip-types tools/check_project.mjs docs/examples/probe-and-timing.mechspc
node --experimental-strip-types tools/check_project.mjs docs/examples/linked-fields.mechspc --grid docs/examples/openfoam/housing.vtu
node --experimental-strip-types tools/check_project.mjs study.mechspc mechspc-verification.json
services/api/.venv/bin/python tools/replay.py mechspc-verification.json
```

For any project with a grid link, the grid remains unchecked until you supply its path after `--grid`. The utility compares file size and digest. For version 5 add `--certificate document` to check the separately selected bytes and recompute eligible rows. Use the [field inspector](FIELDS.md) to validate the actual arrays.

The last command needs the API dependencies and compiled Lean checker. It compares the saved calculation with a fresh evaluation. The offline checksum utility cannot validate the engineering input schema, a hardware clock or an authenticated human decision. See [verification](VERIFICATION.md#timing-and-arithmetic-review) and [clock evidence](INSTRUMENTS.md#clock-evidence) for the boundaries.
