# Temperature calibration review

Use **Instruments** to evaluate one signed correction on one channel of a frozen project capture. The review uses the accepted source observations, independent of the plot window or replay speed. It never replaces a value in the recording, the timing evidence, a comparison or a model input. The camera bench has a [different zero and scale model](CAMERA.md).

## Reproduce the synthetic example

1. Replay [four synthetic observations](examples/calibration-capture.json) and choose **Attach capture to project**. Expand **Calibration**. A different live run does not change the attachment.
2. Select [the reference](examples/calibration-reference.json). Check the device, channel, clock interval, range, uncertainty inputs and declared laboratory. The reference alone gives no corrected output.
3. Select [the exact synthetic document bytes](examples/synthetic-document.txt). Save the file with its final LF intact. This text is a test sentinel with no metrological authority. A matching SHA-256 establishes only byte equality against the selected reference.
4. Inspect each observation. The first reports 300 K. The declared correction is −0.25 K, so the result is 299.75 K. The other two in-range observations are on the inclusive 280 and 320 K limits. The fourth, 321 K, has no result. **Download calibration review** saves the input metadata, digests, per-reading status and calculated values. Review files can contain sensitive instrument and lab identifiers.
5. **Attach calibration reference**, then download the project. On reopening, reselect the original document. To compare offline with Node 24, run the commands below from the repository root.

```sh
node tools/check_project.mjs study.mechspc --certificate docs/examples/synthetic-document.txt
node --test tools/test_calibration.mjs
```

Omit `--certificate` for an unchecked report. A supplied mismatching file fails the command. Add `--review calibration-review.json` with the document to compare the downloaded review field by field against a fresh calculation. Inspect the issues, evaluated count and per-row statuses even on success. The checker also accepts a timing verification and `--grid`. A [run receipt](RECORDINGS.md) separately compares the captured packet sequence. It makes no calibration claim.

## Reference contract

The closed `mechspc.calibration/1` JSON object is UTF-8 without a BOM, at most 16 KiB. All keys in the example are required. Duplicate and unknown fields are errors. Select a separate nonempty document up to 16 MB. Its bytes are hashed locally without opening it in a viewer. No embedded path or link is followed.

| Fields | Interpretation |
| --- | --- |
| `id`, `device`, `channel` | Exact calibration label and instrument/channel identifiers, 1–80 characters. The gateway must maintain the physical instrument identity and prevent reuse of labels. |
| `laboratory`, `traceability`, `correlation_basis` | Nonempty descriptions up to 256 characters each. Independently check the original, chain, applicability, uncertainty budget and dependency basis. |
| `document_sha256` | Lowercase hex SHA-256 over original bytes. The metadata is a transcription. A hash cannot establish that the transcription is correct or the issuer genuine. |
| `issued_us`, `valid_from_us`, `valid_until_us` | Nonnegative safe integer Unix microseconds. Issue ≤ start < end. The entire closed measurement interval must lie in [start, end). An interval touching the exclusive upper limit from below is ambiguous. An interval starting there is expired. Receipt time, replay time and the current date never substitute for measurement UTC. |
| `quantity`, `unit`, `model` | Only temperature, K, additive. The packet must report kelvin. No implicit conversions, scale factors or curve extrapolation. |
| `minimum`, `maximum`, `correction` | Apply the range to the reported value. Limits are ordered, nonnegative and at most 10⁶ K. The signed correction has magnitude at most 10⁶ K and cannot make the lower limit negative. Ensure it has not already been applied upstream. |
| `kind`, `uncertainty`, `k` | Standard with k = 1, or expanded with 1 < k ≤ 100. The stated uncertainty and packet standard uncertainty must each be in [10⁻¹², 10⁶] K. Missing or zero uncertainty cannot stand in for data. |
| `reading_u`, `correlation` | The operator must establish that packet u excludes this correction. Supply a finite correlation strictly between −1 and 1 with a basis for this channel. Zero explicitly asserts zero covariance. Unknown dependence, total uncertainties already containing this component and perfect correlation are unsupported. |

A missing target channel, a discrepancy with a declared channel count, any malformed or late packet, or an observed sequence gap blocks the entire review. An undeclared channel count cannot establish completeness. A bounded window cannot establish what happened before or after it. Within an otherwise usable recording, checks are per observation. A missing or conflicting label, missing clock evidence, ambiguous validity, missing standard uncertainty or out-of-range value withholds that observation. The supported measurement timing contracts are described in [Instruments](INSTRUMENTS.md).

## Calculation and evidence

For reported temperature x and signed correction C, compute y = x + C. Let a be reading standard uncertainty, b = U/k the standard uncertainty of C and r the supplied correlation. Both sensitivities equal one. Covariance is r a b in K². Combined variance is a² + b² + 2 r a b. For negative r the implementation evaluates (a − b)² + 2 a b (1 + r) to reduce cancellation. Take the nonnegative square root for combined standard uncertainty.

The synthetic inputs give b = 0.8/2 = 0.4 K, a = 0.3 K and r = 0. Variance is 0.09 + 0.16 = 0.25 K², so combined standard uncertainty is 0.5 K. With r = ±0.5, variance changes to 0.37 or 0.13 K². Correlation applies within one reading only. A common correction across samples can remain systematic. This review never averages it away or computes a confidence interval.

Calculations use binary64 without intermediate display rounding. The summary shows combined uncertainty to at most four significant digits. The expanded input view and JSON retain the calculated numbers for reproducibility. Display digits are not a claim about resolution. No model discrepancy, drift, response lag, positioning, timing-to-temperature conversion or unreported source of uncertainty is added.

The [equation register](VERIFICATION.md#equation-register) covers the corrected temperature and variance. Lean proves the signed correction can be reversed over rationals and the two variance expressions agree. The five [vectors](../verification/calibration.csv) contain x, C, a, U, k, r, y and variance. Tests compare the production calculation and square root to these cases. Neither the proof nor these synthetic checks approve a certificate, sensor or engineering decision.
