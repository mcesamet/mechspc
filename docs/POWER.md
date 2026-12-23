# CubeSat power module | Reference cases

[Roadmap](PROJECT_PLAN.md) · Proposed subsystem for the camera project. Use these examples when implementing payload scheduling. Values are illustrative.

## First experiment

A user asks, “We generate 12 W for 60 minutes of a 90-minute orbit. The bus draws 6 W throughout. What changes if our additional 8 W payload runs for 25 minutes instead of 15?”

Assume constant powers measured at a common electrical bus, zero generation in eclipse, and no additional losses. Convert minutes to hours once. The energy balance is generated energy minus continuous load energy minus additional payload energy.

| Quantity | Current | Proposed |
|---|---:|---:|
| Generated energy | 12 Wh | 12 Wh |
| Continuous bus consumption | 9 Wh | 9 Wh |
| Payload consumption | 2 Wh | 3.3333 Wh |
| Net energy per orbit | +1 Wh | −0.3333 Wh |

The extra ten minutes consume 1.3333 Wh. At these inputs, break-even occurs at 22.5 minutes of payload operation. This is a mathematical boundary with zero reserve. If generation falls by 10%, even the 15-minute case has a 0.2 Wh deficit. That sensitivity belongs in a design review.

**Expected interaction** · Show the extracted input table for confirmation, then present the comparison, formula, units, sensitivity and omissions. If the user says “12 W panel” without indicating whether that is delivered bus power or a nameplate rating, ask for clarification. Never invent conversion efficiency.

**Limits** · A positive balance cannot establish battery adequacy, peak-current capability, thermal safety, pointing feasibility or flight readiness. The model does not operate hardware, issue commands, certify designs or select a safe duty cycle. A qualified engineer owns any real design decision.

## Engineering design

Build a local command-line workflow with structured input and Markdown plus JSON output. It should run offline with the model disabled. Keep the same calculation and reporting path for typed files and confirmed model proposals.

```text
Question → optional local model → draft fields with source spans → human confirmation
                                                                         ↓
Structured scenario file ───────────────────────────────────────→ schema and units
                                                                         ↓
Reviewed reference notes → cited context for report              energy calculation
                                      ↓                                  ↓
                                report renderer ← validated result and run record
```

1. **Input contract.** Require orbit duration, illuminated duration, delivered generation power, continuous load, additional payload power and a list of scenario names and operating durations. Preserve original values, units and origin. Accept explicit W, mW, min, h and s initially. Reject booleans, nonfinite values, unknown fields and conflicting duplicates. Treat a missing value differently from zero.
2. **Validation.** Require positive orbit duration, nonnegative powers and durations, and each duration no greater than the orbit. Payload may run in eclipse. If sunlight-only operation is requested, validate that constraint separately or flag it as unsupported. Reject mixed measurement boundaries. Return field-level errors before any calculation.
3. **Calculation.** Normalize to W and h. Use a pure function for each scenario. Calculate generation, both loads, net energy, differences and the optional break-even time. Handle zero payload power and break-even outside the orbit explicitly. Preserve precision until display. Label a tiny negative value that rounds to zero as a deficit.
4. **Explanation.** A deterministic template owns numerical statements, assumptions and warnings. Start with a model that only extracts inputs and asks questions. Add optional prose if tests show it helps. Reject generated numbers or citations absent from the validated record. Fall back to the template on invalid output.
5. **Reproduction.** Export the confirmed scenario, calculation version, units, unrounded results, dependency lock identifier, model and prompt revisions when used, and source references. Keep raw prompts out of logs by default. A replay should give the same calculation without inference.
6. **Interface.** Start with one command to compare scenarios and one to replay a report. Use distinct exit statuses for valid results, missing information and internal failure. A deficit is a valid result. Expose the same function in the Next.js workbench.

## Proposed example file

Use this as the initial contract for `examples/payload.json`. Units are explicit. Delivered generation and both loads refer to the same bus.

```json
{
  "orbit": {"value": 90, "unit": "min"},
  "sunlight": {"value": 60, "unit": "min"},
  "delivered_generation": {"value": 12, "unit": "W"},
  "continuous_load": {"value": 6, "unit": "W"},
  "additional_payload": {"value": 8, "unit": "W"},
  "scenarios": [
    {"name": "current", "runtime": {"value": 15, "unit": "min"}},
    {"name": "proposed", "runtime": {"value": 25, "unit": "min"}}
  ]
}
```

Proposed command after implementation is `mechspc compare examples/payload.json`. It should display the following comparison and state that storage, instantaneous power and reserve margins remain unchecked.

```text
Scenario     Generated    Continuous    Payload     Net per orbit
current      12.0000 Wh    9.0000 Wh    2.0000 Wh   +1.0000 Wh
proposed     12.0000 Wh    9.0000 Wh    3.3333 Wh   -0.3333 Wh
Change                                              -1.3333 Wh
```

## Acceptance cases

Each row starts from the original file. For invalid inputs, return a nonzero input error and no comparison. Store expected answers independently of calculator code.

| ID | Change | Expected behavior |
|---|---|---|
| A01 | Original inputs | Net +1 and −1/3 Wh. Proposed minus current is −4/3 Wh |
| A02 | Replace 8 W with 8,000 mW and 15 min with 900 s | Same result as A01 |
| A03 | Proposed runtime 22.5 min | Exactly balanced within numerical tolerance |
| A04 | Zero sunlight | Current −11 Wh and proposed −37/3 Wh |
| A05 | Payload power 0 W | Both +3 Wh, zero change, no division by zero |
| A06 | Generation 10.8 W | Current −0.2 Wh and proposed −23/15 Wh |
| A07 | Sunlight 91 min or orbit 0 min | Reject each separately |
| A08 | Missing continuous load or unspecified generation unit | Identify the missing field in each case |
| A09 | Negative payload power, nonfinite duration or boolean load | Reject each separately |
| A10 | Duplicate scenario name or runtime 91 min | Reject each separately |
| A11 | Generation expressed in Wh | Reject an energy quantity in a power field |
| A12 | Swap scenario order | Each named balance stays unchanged. Signed difference reverses |

For generated tests, verify that increasing a nonnegative load never increases net energy, changing only the runtime by Δt hours changes energy by −P × Δt Wh, and equivalent units preserve the result. Use an independent analytical reference for selected cases to catch shared errors.
