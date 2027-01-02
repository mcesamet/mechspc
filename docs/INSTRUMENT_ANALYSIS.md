# Share a single channel summary

In **Instruments**, replay [the synthetic example](examples/calibration-capture.json), choose **Attach capture to project** and open **Share a channel summary**. Select one channel. Selection stays local. The app reconstructs channel counters from the frozen packet list, independent of the active stream. It has no actuator path.

```json
{"format":"mechspc.channel-summary/1","origin":"simulated","unit":"K","accepted":4,"sequence_gaps":0,"late":0,"unknown_utc":0,"missing_u":0}
```

Accepted counts points in the channel history. Late packets are counted separately. Sequence gaps count skipped sequence numbers. Missing UTC or standard uncertainty counts refer to accepted points. Malformed packets without a valid channel and losses before capture cannot be assigned here. Origin describes the capture path. The unit is K, °C, V, A, W, rpm, N·m, Pa or `unlisted`. Device names, channel names, times, arbitrary units, readings, serial numbers, calibration records, project identifiers and original text are excluded. Counts can still disclose activity. Review them before sharing.

## Grant local read access

1. Download the 15-minute grant and copy the displayed SHA-256. Store it in a private directory on a trusted local filesystem. Avoid synced folders.
2. In the [stdio server environment](MCP.md#connect-your-client), set `MECHSPC_MCP_GRANT` to its absolute path and `MECHSPC_MCP_GRANT_SHA256` to the lowercase hex digest. Restart the server. Neither setting is a tool argument.
3. Call `instrument_summary` with `{}`. The tool returns only the nested summary. Each read checks the exact bytes (up to 4 KiB), schema, counts and host clock. A symlink, duplicate key, unexpected field, future issue time, validity over 900 seconds or expired grant fails closed.
4. Remove the file to prevent new reads. Remove both settings and restart to withdraw the tool. Already returned summaries and downloads may persist in clients, logs or backups. Keep the host clock accurate. The digest pins bytes selected by the host. It cannot identify who created them.

## Ask for an optional review

Expand **Optional model suggestion**. Inspect the destination, model ID and exact JSON. Use a restricted credential for a single request. Service charges, browser extensions, the provider's retention terms and network metadata such as IP address and web origin still matter. A model ID is sent verbatim. Keep it free of private identifiers. Changing the model, provider or channel clears consent and the key. Closing the panel aborts pending work. Cancellation cannot recall a sent request.

The browser sends directly to one fixed endpoint without cookies, redirects or retries. The key is used in the authorization header only. The app neither saves it in the project nor forwards it to the workbench. Replies over 256 KiB and ambiguous JSON fail. The answer must fit 2,048 characters and contain exactly a compatible quantity or `unknown`, plus one to four unique checks from `unit`, `sequence`, `clock` and `uncertainty`. No generated text, changes to data, calibration approval or device operation follows.

An optional local record contains the summary, validated suggestion, requested and reported model IDs, approval time, provider and SHA-256 of the UTF-8 request body. The provider reports its model ID. This cannot attest the weights or prove deletion. The record stays in memory unless downloaded. Clear it after review and manage exported files separately.

## Reproduce

Run `node --experimental-strip-types --test tools/test_sharing.mjs` from the checkout. In `services/bridge`, run `uv run --frozen python -I check_grant.py` to exercise a fresh MCP process and revocation. With a running stack and Playwright, `python tests/sharing.py` exercises both provider paths with intercepted replies, verifies the actual transmitted bodies against the previews and checks that exports omit credentials. These tests use synthetic data and no provider account.
