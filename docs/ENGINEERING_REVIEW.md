# Independent engineering review

Use this offline procedure for a specific source candidate. It has no connection to the running workbench and no publication command. A decision in the [arithmetic review log](VERIFICATION.md) concerns a single set of inputs. An engineering review concerns the equation itself, its domain and evidence. Physical validation needs a separate record.

## Freeze the packet

Use a fresh clean Git checkout, Python 3.12 and a private evidence directory outside the repository. Preserve LF bytes on checkout. On Windows a fresh `git -c core.autocrlf=false clone` avoids transforming pinned sources. Use a separate Python environment for the optional verifier. CI exercises it with disposable in-memory keys and synthetic records only.

```sh
python -m pip install --only-binary=:all: -r tools/acceptance/requirements.txt
python -m tools.acceptance prepare --out ../private-review
python -m tools.acceptance check
```

The first command installs [signature verification support](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/). The second creates a new directory exclusively. The last reports the missing decisions and exits 2. The current register has 23 subjects. Use `python -m tools.acceptance packet` to emit only the deterministic packet bytes.

Inspect `packet.json` against the intended Git commit and tree. The tool reruns exact rational and dimensional checks, compares the register revision and hashes proof sources, fixtures, referenced implementations, tests and guides. The packet lists each subject's version, owner role, expression, units, limits, theorem and fixture column. Reproduce the [Lean and numerical checks](VERIFICATION.md) separately. Keep the signed packet unchanged. A new source candidate requires a new review.

## Establish authority

An accountable administrator verifies real identities, key ownership, competence and independence outside this tool. Fill `authority.template.json` and save the result as `authority.json`. Each entry requires a unique ID, personal name, raw 32-byte Ed25519 public key in lowercase hex, one role (`owner` or `reviewer`) and an explicit nonempty list of permitted subject IDs. Use integer Unix seconds for the authority's inclusive start and exclusive end.

Distribute the SHA-256 of the exact approved authority file through a trusted channel separate from the evidence directory. Verify it again before every assessment. Replace that pin to revoke authority and reissue affected decisions. Protect the host clock, checkout, evidence store and audit history. Anyone controlling both the pin and the evidence can substitute their own roster. Distinct credentials alone cannot demonstrate that two humans are independent.

## Review each output

1. The owner documents the edition and location of the source, units, applicability, uncertainty and limits. The independent engineer derives a reference and exercises a reproducible independent case, a boundary and a negative control. Include the versioned inputs, commands, observed differences and predeclared tolerances. Document unsupported quantities separately.
2. Place each original evidence file in `evidence/` under its lowercase SHA-256 with no extension. Record its digest under the corresponding key in the subject template. A single report may cover multiple checks. Use nonempty regular files, at most 256 MiB each and 1 GiB of distinct referenced data per assessment. Attachments are hashed as bytes and never run.
3. Complete the subject template with the authority digest, assigned IDs, review time in Unix seconds and a decision of `accept`, `dispute` or `withdraw`. Every issue has a unique `id`, a `finding` digest and either a separate `resolution` digest or null. Open issues block completion. Preserve earlier snapshots and distribute the current authority pin to prevent reuse of superseded approvals.
4. Both people inspect the same exact JSON bytes and independently sign them using their approved external Ed25519 tool. Save `reviews/<subject>.json` and two raw 64-byte detached signatures as `reviews/<subject>.owner.sig` and `reviews/<subject>.reviewer.sig`. Even whitespace changes invalidate a signature. Never place private keys in this folder. Leave an unsigned subject absent. An incomplete signature set is invalid.
5. Check the private folder from the original clean checkout using the independently approved digest.

```sh
python -m tools.acceptance check --reviews ../private-review --authority-sha256 "$APPROVED_DIGEST"
```

For a valid invocation, exit 0 means every subject has a matching accepted pair and all declared issues are closed. Exit 2 means missing, disputed, withdrawn or unresolved work. Exit 1 means verification was unavailable or invalid. Treat any nonzero result as blocked. The status report omits names, keys and attachment contents. No record is written to Git, the API or the equation register. This tool cannot establish completeness of the submitted history, professional competence, scientific validity of attachments or a stable release decision.
