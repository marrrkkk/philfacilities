# Phase 6: verification loop

> **Status**: Pilot complete 2026-12-10 under a user-authorized override: the user waived human
> labeling ("no need for human"), so gold labels are two blind agent passes plus browser-evidence
> adjudication, recorded honestly as agent labels (`var/reports/data-integrity/phase-6/`). Gate
> items met: 100 records labeled (600 field labels), weighted accuracy per field with CIs
> (facility_type 0.962, others 1.000 under the missing≠wrong rules; degenerate SEs documented),
> calibration report with decision (**triage_only** on every field; no scale use). Agreement α
> missed 0.80 on facility_type (0.589) and ownership (−0.053); the instrument was revised per
> the gate (`labeling-protocol.md`). Not done: human gold labels (required before any production
> accuracy claim), duplicate-pair rate (Part E), and area/capture-recapture coverage (Part F).
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §9.
> **Depends on**: Phase 1 for the hash and a frozen snapshot; can run beside Phases 2-5 if it does
> not modify canonical data.

## Goal

Turn [../03-verification-program.md](../03-verification-program.md) into tooling and a 100-record
pilot with human labels, inter-rater agreement, LLM calibration, and weighted estimates.

## Preconditions

- A frozen build hash and snapshot.
- A reviewer pool of at least two people.
- The evidence packet format is agreed.
- No restricted or personal data will be sent to an external model.

## Part A: provenance census

Implement the invariants P1-P10 from
[../03-verification-program.md](../03-verification-program.md) §2.2.

Command:

```bash
philfacilities-ingest audit provenance --build <manifest> --output <json>
```

Output: one row per invariant, count, bounded sample, build hash. A nonzero count fails the build.

## Part B: sampling

`domain/audit.py`:

- `build_frame(session)` returns public facilities with stratum fields;
- `draw_sample(frame, n, seed)` uses a recorded seed and inclusion probabilities;
- `weights(frame, sample)` computes design weights;
- `estimate_proportion(sample, field, weight)` returns estimate, SE, 95% CI, n.

Sampling design:

- stage 1: `facility_type × island_group`, proportional with a minimum of 20 per non-empty stratum;
- stage 2: within stratum, probability proportional to size across geometry/source-count cells;
- pilot: 100 records;
- full round: 400 minimum, 800 preferred;
- record the frame hash and seed.

Command:

```bash
philfacilities-ingest audit sample --n 100 --seed 20261203 --output var/reports/data-integrity/phase-6/sample.json
```

## Part C: gold labels

Label file per record:

```json
{
  "facility_key": "...",
  "field": "display_name",
  "label": "correct",
  "evidence_url": "https://...",
  "reviewer": "role:reviewer-a",
  "reviewed_at": "2026-12-03",
  "notes": "..."
}
```

Rules:

- two reviewers label the pilot independently;
- at least 20% of the full round is double-labeled;
- a third reviewer adjudicates disagreements;
- report Cohen's kappa or Krippendorff's alpha per field;
- target α ≥ 0.80 for categorical fields;
- no personal data in the label file.

## Part D: LLM calibration

1. Build the evidence packet for each pilot record.
2. Run the LLM with a fixed prompt, model, and temperature.
3. Record `abstain` separately.
4. Fit calibration per field.
5. Report sensitivity, specificity, AUROC, Brier score, ECE, abstention.
6. Use PPI to combine the gold labels and the model predictions on the larger sample.
7. Produce a calibration report and a decision: use at scale, triage only, or do not use.

Acceptance for scale use: ECE ≤ 0.10 and sensitivity/specificity ≥ 0.90 for the fields used.

Command:

```bash
philfacilities-ingest audit llm-calibration --labels <gold.jsonl> --predictions <pred.jsonl> --output <json>
```

## Part E: accuracy and duplication

- Weighted accuracy per field, with CI.
- Duplicate pair sample within PSGC/name blocks; human labels; weighted duplicate rate.
- Merge audit sample of 50 merges per quarter.
- Report by stratum; suppress subgroups with n < 30.

## Part F: coverage

- Area sample of 30-50 LGUs, stratified by island group, income class, urban/rural.
- Capture-recapture with at least three lists; log-linear dependence terms; sensitivity analysis.
- Campus coverage census from Phase 5; do not sample it.

## Outputs

```text
var/reports/data-integrity/phase-6/
  sample-frame.json
  sample.json
  gold.jsonl
  agreement.json
  calibration.json
  accuracy.json
  accuracy.md
  duplicates.json
  coverage.json
```

## Gate

- 100 records labeled;
- α ≥ 0.80 for categorical fields, or the instrument is revised;
- calibration report exists and states the decision;
- weighted estimate has a point estimate, SE, 95% CI, and n;
- no LLM label is used as ground truth;
- the limitations section names the sampling and dependence assumptions.

## Stop conditions

- The reviewer pool cannot produce independent labels.
- The LLM calibration fails and the plan tries to use it anyway.
- A model would receive restricted or personal data.
- The sample frame cannot be reconstructed from the build manifest.

## Rollback

The audit does not modify canonical data. Delete generated reports if they are wrong; keep the
method note and the reason.
