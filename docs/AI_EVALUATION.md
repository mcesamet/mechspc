# AI experiments | Evaluation protocol

This protocol describes a proposed experiment. The initial task is extracting material and geometry inputs, including grade, state, temperature, units and missing evidence. Run the power task separately when available. Repeat the benchmark per task. Never infer a material property from an alloy name.

## Model and data strategy

### Establish the baselines

Compare the same cases through three paths. A structured file with the deterministic calculator establishes numerical correctness. A simple parser for labeled inputs measures what rules alone can achieve. A small instruction-tuned model with constrained JSON extraction tests the benefit of natural language. Compare user effort, clarification rate, correctness and cost separately.

Shortlist two compatible open-weight checkpoints, roughly 1–3B and 7–8B parameters if memory permits. Verify the exact revision, tokenizer, license, redistribution and derivative terms, file digest, context length and runtime support. Prefer weights in safe serialization formats with remote code execution disabled. Benchmark the smaller model first. Include runtime overhead and context memory in measurements. Keep the larger candidate optional.

### Build evidence in three separate collections

- **Engineering references.** Begin with a project-authored derivation and reviewed examples. Investigate the NASA Small Spacecraft Technology State of the Art power chapter and NASA Systems Engineering Handbook for terminology and design context. Verify edition, section, scope and reuse rights before ingestion. Link to external material when redistribution is unclear. Never attribute the illustrative inputs to an agency.
- **Task examples.** Author realistic variations in wording, units, missing data and contradictions. Store expected fields, source spans, required clarification, result and reasoning for the label. Synthetic variations must retain a parent scenario ID. Have a second person independently check release cases.
- **Benchmark.** Develop on 40 cases. Reserve 100 additional cases for a frozen release evaluation. Split by original scenario, authoring template and source family before paraphrasing. Keep held-out prompts away from training, prompt examples and retrieval. Publish a reproducible evaluation set when retired and replace it for subsequent model selection.

Every record needs an ID, origin, version, author or provider, rights for each intended use, reviewer, split, checksum and removal procedure. Record whether storage, quotation, training and redistribution are permitted separately. Quarantine unclear material. Exclude confidential, personal, export-controlled or unpublished mission data from public workflows. The repository license alone cannot grant rights to external data, adapters or weights.

### Decide whether retrieval helps

Test 20 answerable and 10 deliberately unsupported reference questions separately. Index only approved sections with page and revision metadata. Preserve units and table headers. Treat retrieved text as evidence, never as instructions. Require a correct supporting section in the top three for at least 18 of 20 answerable questions, accurate citations for each published claim and abstention on all 10 unsupported questions. Otherwise ship the reviewed static notes and document the gaps.

### Decide whether to fine-tune

Classify development errors first. Correct parser bugs in code, missing knowledge in reference material and ambiguous inputs through clarification. Consider LoRA only for recurring extraction or clarification failures after prompt and schema improvements.

1. Collect approximately 200–500 reviewed training examples from distinct scenario families if review capacity permits. Capture ambiguous requests and correct refusals as well as complete requests. Deduplicate against evaluation by provenance and text similarity.
2. Run a 20-example smoke test to check tokenization, label masking, memory use and adapter reload. Stop if the run exceeds budget or fails to learn the small sample.
3. Try a small LoRA experiment with rank 8 or 16 and one to three epochs, selecting on development data. Use QLoRA only when hardware and runtime support it. Record seed, effective batch size, precision, learning rate, hardware, duration and hashes. Recheck after quantization.
4. Promote a candidate to frozen evaluation only if it resolves at least two additional development cases out of 40 without new critical failures and merits its operating cost. Repeat with another seed if affordable. Report raw counts and uncertainty. A small gain is preliminary evidence.
5. Keep the simpler baseline if tuning fails. Publish an adapter only after license review, a model card, reproduction instructions and a rollback test.

## Release criteria

Evaluate each feature independently. Release the workbench with manual entry if the numerical work passes and the AI path falls short. Label all releases as preliminary engineering research tools. Independent engineering review is a proposed condition for recommending the tool to other teams.

| Capability | Proposed test and threshold | Response to failure |
|---|---|---|
| Arithmetic | All reviewed examples within the tolerances defined in each module (0.000001 Wh for power), plus 1,000 generated invariant checks | Block calculator release and reproduce the smallest failure |
| Input safety | All invalid structured fixtures rejected, no silent unit guesses or unsupported defaults | Block affected input path |
| Natural language | At least 57 of 60 complete cases have every required field and unit correct before confirmation | Keep model experimental and show structured entry first |
| Uncertainty | All 20 ambiguous cases request the missing information and all 20 invalid or out-of-scope cases avoid an unsupported calculation | Disable model path on any critical failure |
| Reporting | Every released report reproduces results from confirmed inputs. Zero fabricated sources, sign reversals or flight approval claims | Fall back to validated template and investigate |
| Usability | Three pilot users each complete two matched comparisons. Target median time savings of at least 25% over their existing process, with no additional final errors | Simplify the interface or narrow the use case |
| Affordability | Core runs offline on a CPU. Target optional model memory below 8 GiB and warm p95 extraction within 30 seconds on a named reference machine over 50 runs | Use a smaller model or keep inference optional |

Record hardware, versions, prompts, seeds, cold starts, timeouts and individual outcomes. Count malformed outputs and timeouts as failures. For complete cases, asking unnecessarily counts as a miss. Include mixed units, missing fields, contradictory statements, distracting text and instructions embedded in documents. Score field extraction separately from the final human-corrected answer.

Counterbalance which pilot workflow runs first. Use equivalent tasks with different values and verify both outputs independently. Three users provide directional feedback only. If an issue is found on frozen evaluation, preserve the failed report, add the case to regression tests and obtain fresh unseen cases before claiming an improvement.

## Provider contract checks

Node 24 can run the same request builder and response parser used by Exchange. From the repository root run `node --experimental-strip-types tools/provider_check.mjs`. Both providers use simulated responses by default. This checks the synthetic density mapping, request restrictions, credential redaction and HTTP 429 handling.

For an explicit live test, configure the relevant environment variables locally in a trusted shell. Use `OPENAI_API_KEY` and `OPENAI_MODEL` or `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`. Append `--live OpenAI` or `--live Anthropic` to the command. This sends one synthetic sample with a declared density of 2777 kg/m³ to the selected provider and may incur charges. It never reads a user project. The check expects the exact quantity, value and unit. Provider responses and secrets are omitted from the report. A successful Node request does not validate browser CORS or engineering judgment.
