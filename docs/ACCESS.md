# Local access policy

The Compose stack assumes a trusted, single installation. The optional access file limits review and archive operations. Ordinary designs, stock, previews and public calculation statuses are still shared. Keep loopback binding, protect local storage, restrict browser extensions and avoid exposing the services publicly. Neither a token nor a matching hash establishes professional independence.

## Enable a policy

Create an absolute directory outside the checkout, accessible to the host administrator and readable by the API container (UID 10001). Use a dedicated directory inside a private parent. Mount only policy data. Create a regular UTF-8 file named `access.json` there. Start with all grants withdrawn.

```json
{"format":"mechspc.access/1","members":[],"readers":[]}
```

Set `MECHSPC_ACCESS_DIR` to that absolute directory. Leave `MECHSPC_REVIEWERS` and `MECHSPC_MISSION_READERS` empty. For Compose use both files on every deployment, including upgrades.

```sh
docker compose -f compose.yaml -f compose.access.yaml up -d --build --wait
```

For a standalone API set `MECHSPC_ACCESS_FILE` to the absolute path to the file. An empty path, missing file, symlink, malformed JSON, unknown field, duplicate key, file over 128 KiB or mixed configuration rejects protected calls. Test the effective policy after startup. A default stack launched without the override runs in the original shared mode. Restrict who can change the deployment, filesystem and clock.

## Issue and withdraw

Use the [credential procedure](MATERIALS.md#reviewer-authentication) once per principal. Use random secrets and store only lowercase SHA-256 digests here. Add members with the following fields.

| Field | Contract |
| --- | --- |
| `name` | One to 80 ASCII letters, digits, dots, dashes or underscores. Names must also be unique ignoring case. |
| `token_sha256` | Digest of the exact UTF-8 bearer token. Use a separate token for every member and every revision reader. |
| `from_s`, `until_s` | Integer Unix seconds on the API host. Start inclusive and end exclusive. Keep lifetimes short. |
| `scopes` | Nonempty list of unique strings from the table below. Grant only the operations required. |

| Scope | Allows |
| --- | --- |
| `materials.review` | Record a material decision under the matching name and read source review history. |
| `calculations.review` | Read private notes and approve or withdraw an eligible arithmetic check. |
| `missions.read` | List saved mission revisions and read their contents. |
| `missions.write` | Create a revision. Reading other revisions requires a separate scope. |

Each entry in `readers` has `revision` (canonical lowercase revision UUID), `token_sha256`, `from_s` and `until_s`. A reader can access only the [bounded summary](MCP.md#read-one-archived-summary) for that revision. Up to 256 members and 256 distinct revision readers are allowed.

Write a complete replacement beside the policy, verify its ownership and permissions, then atomically replace `access.json`. Mounting the directory allows the API to see the replacement. Remove a grant or rotate its digest and verify the old token fails on the next operation. An invalid file denies protected calls with HTTP 503. An inactive or missing token receives 401 and an active token lacking scope receives 403. An empty summary reader set disables that endpoint. Revocation cannot cancel work already authorized, erase prior disclosures or undo recorded decisions. Withdraw obsolete approvals separately. Public calculation status omits names and reasons.

## Verification boundary

The API suite exercises clock boundaries, separate roles, revision readers and replacement. [Docker CI](../tests/authenticated/policy.py) verifies scope changes, withdrawal, invalid configuration and recovery through the web proxy without restarting the API. These are synthetic checks. Deployment isolation, credential handling, audit retention, dependency advisories, physical interlocks and independent review still need evidence. The static reviewer and reader settings remain available for compatibility when the access file is absent from the environment.
