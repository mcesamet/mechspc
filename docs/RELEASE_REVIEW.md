# Review one release candidate

**Current disposition · blocked.** MECHSPC is an alpha. All twelve [software milestones](MILESTONES.md) have reproducible checkpoints. Independent engineering review, real measurements, deployment assurance, production recovery and platform release evidence are still open. Automated tests confirm the software behavior and the refusal path. They provide no personal approvals.

## Prepare

Use the same clean checkout and private directory practices as [engineering review](ENGINEERING_REVIEW.md). The optional tools require Python 3.12, Node 24 and Git. Verification of signed records also needs the pinned [signature library](../tools/acceptance/requirements.txt).

```sh
python -m tools.acceptance.release prepare --out ../candidate
python -m tools.acceptance.release check
```

The first command creates two unsigned packets in a new folder. The second lists every missing decision. A report with no external approvals exits 2 and reports zero of 23 registered outputs and zero of five areas. A malformed or unverifiable submission exits 1. Every nonzero result blocks the decision. Exit 0 from the **check** command requires accepted pairs for every output, all five areas and the final decision. Preparation only creates templates.

## Evidence

Each directory uses the [same detached signatures, time-limited assignments and digest-named attachments](ENGINEERING_REVIEW.md#establish-authority). Keep the trusted authority digests separate. Use the latest externally controlled records. Reviewers must independently confirm identities, chronology, original records, actual hardware, licensing, completeness of issue history and all evidence contents. The checks below verify selected file relationships and arithmetic. They cannot infer these facts from names, checksums or signatures.

1. In `engineering/`, obtain the named maintainer and independent reviewer decisions. Export the verified report as exact bytes using the original checkout and authority pin.
2. In `areas/`, complete all five templates in the table. The [criteria](../tools/acceptance/criteria.py) and the generated packets list every required attachment. Copy each file unchanged to `areas/evidence/<sha256>` and use the hash for its field.
3. The authority for each stage must name the exact packet SHA-256. Every signer is assigned specific subjects. An unresolved finding, missing owner or missing reviewer blocks completion.

| Review | Required evidence and mechanical checks |
| --- | --- |
| Engineering | `equation_decisions` must be the exact complete report from `python -m tools.acceptance check` with the engineering directory and its pin. Include supported scope, unsupported quantities and the discrepancy register. |
| Measurements | Rerun the [bench comparison](BENCH.md) with the approved plan, observation, project, trigger binding and original calibration document. Only serial or gateway origins can proceed. The example certificate is rejected. The acquisition start must match the dated record and the guarded result must be inside. Retain original setup and convergence evidence, the demonstrator, transfers and uncertainty budgets for each discipline. |
| Protection | Review isolation, identity, revocation, Drive, provider handling, audit retention, physical safeguards and advisory dispositions. Missing or expired advisory reviews and open blockers fail. |
| Recovery | Verify the [backup manifest and restoration receipt](DISTRIBUTION.md#test-recovery-and-roll-back) for the same launcher and source. Retain independent workload, interruption, upgrade, rollback and recording recovery results. Keep the actual private database dump separate. |
| Distribution | Attach successful GitHub check runs and four version-matched ZIPs, platform tests, signing and notarization evidence. The reader inspects the manifest and each listed member without extracting or running code. Independently verify the signer and operating system trust decisions on each target. |

### Machine-readable records

- For `dated_plan` use `{"format":"mechspc.dated-plan/1","plan_sha256":"…","declared_s":0,"acquired_s":1}` with the real digest and integer Unix seconds from the independently retained declaration and first accepted observation. The declaration must predate acquisition. The tool cannot establish when a document was actually created.
- For `advisories` use the shape below. Replace the placeholders with the exact candidate, verified review dates and complete current advisory inventory. Allowed reviewed outcomes are `fixed`, `mitigated` and `not-applicable`. Each requires a rationale. Address the [Pillow advisory](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) explicitly, including the [worker restriction](SIMULATION.md#worker-dependency-restrictions). A scanner warning and the effectiveness of a mitigation must both be considered.
- For `backup_manifest` retain the original `backup.json`. For `restored_rows` retain standard output from a successful `restore-check`. Check the exit status and the original data independently.
- For `check_runs` retain the complete JSON response from `GET /repos/mcesamet/mechspc/commits/<commit>/check-runs?per_page=100`. Check it against GitHub directly. Every returned result must have the candidate SHA and a successful conclusion. The packet lists the 20 required jobs. Run the development launcher workflow against the same revision if its path filter did not trigger. The check requires an untruncated response.

```json
{
  "format": "mechspc.advisories/1",
  "source": {"commit": "…", "tree": "…"},
  "checked_s": 0,
  "valid_until_s": 0,
  "open_blockers": [],
  "dispositions": [
    {"id": "GHSA-rr9w-vmjp-9cg9", "disposition": "", "rationale": ""}
  ]
}
```

## Final decision

Use independently obtained pins. The following shell commands assume those values were set locally in a trusted environment. Preserve the exact report bytes, including the final LF. Do not publish the review directories.

```sh
python -m tools.acceptance check --reviews ../candidate/engineering --authority-sha256 "$ENGINEERING_PIN"
python -m tools.acceptance.release decision --root ../candidate --engineering-pin "$ENGINEERING_PIN" --areas-pin "$AREAS_PIN"
python -m tools.acceptance.release check --root ../candidate --engineering-pin "$ENGINEERING_PIN" --areas-pin "$AREAS_PIN" --decision-pin "$DECISION_PIN"
```

The middle command creates a new `decision/` directory only after the output and area checks pass. Obtain a final owner and independent reviewer decision covering meeting minutes, residual risks and approved scope. The final reviewer cannot share a recorded owner name or key with either preceding board. Changing any earlier accepted decision changes the final packet. The last command rechecks all stages. With incomplete work, omit the missing stage’s pin and use `check` to see the remaining blockers.

No command in this procedure creates a tag, changes a release, signs a binary, contacts a provider, drives equipment or publishes attachments. Release publication remains a separate human decision.
