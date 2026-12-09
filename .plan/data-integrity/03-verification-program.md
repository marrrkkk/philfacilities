# Verification program: provenance, accuracy, duplication, and coverage

> **Status**: Proposed 2026-12-03.
> **Full literature review and citations**: [`var/reports/data-quality-verification-2026-12-03.md`](../../var/reports/data-quality-verification-2026-12-03.md)
> (generated, gitignored). This document is the durable program; the report is the evidence trail.
> **Principle**: provenance is checked by census, accuracy by probability sample, and coverage by
> area sampling and capture-recapture. LLMs are auxiliary labelers, never ground truth.

## 1. What is being measured

The registry makes three different claims. They need three different designs.

| Claim | Question | Design |
|---|---|---|
| Provenance fidelity | Does every published value trace to a preserved source claim? | Census of the canonical database; automated invariants |
| External accuracy | Is the published value true on the ground? | Stratified probability sample; human gold labels; weighted estimates |
| Coverage | Which real facilities are missing, and which campuses are unlinked? | Area sampling; capture-recapture; campus candidate census |

A single "accuracy percentage" would hide the difference. A record can be perfectly sourced and
still wrong (the source itself is wrong), and a true record can be poorly sourced. Report the three
separately.

## 2. Provenance fidelity

### 2.1 Why a census

Provenance is a structural property stored in the database. It does not need sampling. Every
published facility, location, relationship, and fused value can be checked. The target is zero
violations, not a confidence interval.

### 2.2 Invariants

Run these after every build. Each returns a count; any nonzero count fails the build.

| ID | Invariant | Query shape |
|---|---|---|
| P1 | Every published facility has at least one source link | `core.facilities` left join `source.facility_source_links` |
| P2 | Every source link points to a record in a release | join `source.records` → `source.releases` |
| P3 | Every published facility's current location has a source record | `core.facility_locations.is_current` left join `source.records` |
| P4 | Every published relationship has a source record | `core.facility_relationships` left join `source.records` |
| P5 | Every `PARENT_OF` edge has both endpoints published | join `core.facilities` twice |
| P6 | No published facility is a merge tombstone | `record_status <> 'merged'` |
| P7 | No public value comes from a restricted or unpublished release | `public_dataset_release_condition()` in SQL |
| P8 | Every assertion's `facility_id` matches its record's linked facility | join through `facility_source_links` where the link is unambiguous |
| P9 | Every location's `geom` matches its latitude/longitude | `ST_AsText(geom)` vs numeric columns |
| P10 | Every curated claim has an evidence URL and a reviewer role | scan `data/curated/` at validation time |

P8 needs care: a source record can support more than one facility after a merge. The check is that
the assertion's facility has a link to the assertion's source record, not that the link is unique.

### 2.3 Reporting

The build writes `var/reports/data-integrity/provenance-<build>.json` with:

- one row per invariant;
- the count and a bounded sample of offending IDs;
- the build manifest hash;
- the timestamp and code commit.

A violation is a release blocker. Do not publish with a known provenance violation.

## 3. External accuracy

### 3.1 Sampling frame and strata

Frame: all published canonical facilities at the build being audited.

Strata:

1. `facility_type` (school, health, government office, utility, other);
2. island group (Luzon, Visayas, Mindanao, NCR);
3. geometry presence (`map_geocoded`, address-only, none);
4. source count (1, 2, 3+).

The cross of all four is too sparse. Use a two-stage design:

- Stage 1: stratify by `facility_type × island group`; allocate proportional to size with a minimum
  of 20 per non-empty stratum.
- Stage 2: within each stratum, sample facilities with probabilities proportional to size across
  geometry/source-count cells, so sparse cells are still represented.

Record the inclusion probability for every sampled facility. The analysis uses survey weights.

### 3.2 Sample size

For a proportion near 0.9, a 95% interval of ±5 percentage points needs about 138 independent
observations. A design effect of 2 and 10% nonresponse gives about 307. For a proportion near 0.5,
the same precision needs about 384, or about 850 with the same design effect.

Use:

- **Pilot**: 100 records, purposive but stratified, to test the instrument and the LLM protocol.
- **Full round**: 400 records minimum; 800 when the budget allows, to support subgroup estimates.
- **Oversample** unresolved and campus records, then weight back to the frame.

Do not report a subgroup estimate with fewer than 30 observations; label it "insufficient sample".

### 3.3 Fields and correctness rules

| Field | Correct when | Tolerance |
|---|---|---|
| `display_name` | Normalized name matches the official name or a recognized alias | Exact after case/punctuation normalization, or approved alias |
| `facility_type` / `facility_subtype` | Matches the official classification | Exact vocabulary value |
| Location | Point falls inside the facility footprint or within the stated radius | 100 m for surveyed/rooftop; 250 m for `map_geocoded`; 1 km for campus/area points |
| `record_status` | Matches the official current status | Exact; "registry presence" is not evidence of operation |
| `ownership` / `ownership_type` | Matches the official operator/owner | Exact vocabulary value |
| Campus membership | Child is an official unit of that parent campus | Exact official list, or two independent structural signals |

### 3.4 Human gold labels

- Two reviewers label every pilot record independently.
- At least 20% of the full round is double-labeled.
- Disagreements are adjudicated by a third reviewer.
- Report Cohen's kappa or Krippendorff's alpha per field. Target α ≥ 0.80 for categorical fields.
- Store the label, the evidence URL, the reviewer role, and the adjudication in a generated
  dataset under `var/reports/data-integrity/gold/`. Never store personal data.

### 3.5 Weighted estimates

For each field:

```text
accuracy = sum(weight_i * correct_i) / sum(weight_i)
variance  = design-based variance with the stratum and cluster structure
```

Report the estimate, standard error, 95% confidence interval, and the number of observations. Use
the same weights for error rates by facility type and island group. Do not compare subgroups with
overlapping intervals as if the difference were significant.

## 4. LLM-assisted labeling

### 4.1 Role

An LLM may:

- read an evidence packet (name, address, official page excerpt, map context) and propose a label;
- flag a record for human review;
- extract a candidate unit list from an official campus page for a human to verify.

An LLM may not:

- write a canonical value directly;
- be the only labeler for a record used in an accuracy estimate;
- invent a coordinate, PSGC code, or source ref;
- process restricted or personal data.

### 4.2 Evidence packet

Every prompt gets a fixed packet:

- the canonical record's public fields;
- the source record's value and source URL;
- one to three official evidence snippets, each with a URL and a retrieval date;
- the allowed label vocabulary;
- an explicit `abstain` option;
- no instruction to guess.

The prompt template, model ID, temperature, and packet hash are recorded with every label.

### 4.3 Calibration

Before using LLM labels at scale:

1. Label the 100-record pilot with humans.
2. Run the LLM on the same records.
3. Fit a calibration model (logistic or isotonic) per field.
4. Report sensitivity, specificity, AUROC, Brier score, expected calibration error (ECE), and
   abstention rate.
5. Use PPI (prediction-powered inference) to combine a small gold set with model predictions on the
   larger sample and produce valid confidence intervals.

Acceptance for scale use:

- ECE ≤ 0.10 per field;
- sensitivity and specificity each ≥ 0.90 for the fields used;
- abstention is allowed and reported, not treated as a negative;
- the calibration report is published with the accuracy estimate.

If a field fails, the LLM is used only for triage, not for estimation.

### 4.4 Drift and re-calibration

Re-calibrate when:

- the model or prompt changes;
- the source mix changes materially;
- the gold-set accuracy differs from the PPI estimate by more than the confidence interval;
- six months pass.

Keep the old calibration report. Do not overwrite it.

## 5. Duplication

### 5.1 Within-registry duplicates

Draw a probability sample of facility pairs that share:

- the same PSGC code and a normalized-name similarity above a threshold; or
- the same point within 100 m; or
- the same official identifier in different sources.

Human-label each pair as `same`, `different`, or `uncertain`. Estimate the duplicate rate with the
pair sampling weights. Report by facility type and source count.

The existing `consolidate_facilities` and `match_candidates` flow is the remedy; the audit measures
whether it is working.

### 5.2 Merge quality

For every automatic or curated merge, record:

- the decision ID and evidence;
- the survivor;
- the moved source links, locations, and relationships;
- whether undo succeeds in a test.

Sample 50 merges per quarter and verify the survivor is the better record. A merge that loses a
source link or a child edge is a defect, not a cleanup.

## 6. Coverage

### 6.1 Area sampling

Coverage cannot be estimated from the registry alone. Select LGUs, not facilities:

- stratify by island group, income class, and urban/rural;
- sample 30-50 LGUs per round;
- within each LGU, use the best available official list (LGU health office, school division,
  university list) plus a field or phone verification for a subsample;
- match against the registry by exact source refs first, then by reviewed candidates;
- report found-but-missing and registry-only counts.

### 6.2 Capture-recapture

Use at least three independent lists, for example:

- CHED HEI directory;
- DepEd school masterlist;
- OSM;
- a curated official campus list.

Fit a log-linear model with pairwise dependence terms. Report:

- the estimated population size;
- the estimated coverage of the registry;
- the dependence terms and why they are plausible;
- a sensitivity analysis excluding the most dependent list.

Capture-recapture estimates coverage, not accuracy. Do not present them as a count of real
facilities without the model assumptions.

### 6.3 Campus coverage

Campus coverage is a census of candidates, not a sample:

- generate candidates from the sources in [02-target-architecture.md](02-target-architecture.md)
  §6.5;
- classify every candidate as `linked`, `single_unit`, `unresolved`, or `not_a_campus`;
- publish the counts and the unresolved list;
- report the linked share for the top 500 campuses by enrollment or by official list size;
- never report "all campuses linked" while an unresolved list is non-empty.

The target is 100% classified. The linked share is a progress metric, not a truth claim.

## 7. Metrics and thresholds

| Metric | Target | Action below target |
|---|---|---|
| Provenance invariant violations | 0 | Block release |
| Name accuracy | ≥ 98% | Prioritize name corrections; inspect by stratum |
| Facility type accuracy | ≥ 97% | Review subtype rules and source mapping |
| Location within 250 m (`map_geocoded`) | ≥ 90% | Improve geocoding; flag low-precision points |
| Location within 1 km (campus/area) | ≥ 95% | Review campus point policy |
| Operational status accuracy | ≥ 95% | Stop inferring operation from registry presence |
| Ownership accuracy | ≥ 95% | Review ownership mapping and inheritance |
| Duplicate rate | ≤ 1% | Tighten merge rules; audit recent merges |
| Campus candidates classified | 100% | Do not close the campus phase |
| Multi-facility campuses linked (top 500) | ≥ 80% | Continue Phase 5; name the blockers |
| Inter-rater α (categorical fields) | ≥ 0.80 | Retrain reviewers; simplify the instrument |
| LLM ECE (fields used at scale) | ≤ 0.10 | Use LLM for triage only |

Thresholds are review triggers, not marketing claims. A missed threshold is reported with the
sample size and the confidence interval.

## 8. Reporting and cadence

Every release:

- provenance census;
- campus coverage classification;
- duplicate and merge audit summary;
- changes since the last release.

Every quarter:

- full accuracy round with human gold labels;
- LLM calibration report if used;
- area-sample coverage round;
- public methodology note with limitations.

Every year:

- independent review of the sampling design and the campus rules;
- re-baseline the thresholds;
- archive the evidence.

Generated files:

```text
var/reports/data-integrity/
  provenance-<build>.json
  accuracy-<round>.json
  accuracy-<round>.md
  gold/<round>.jsonl
  duplicates-<round>.json
  coverage-<round>.json
  campus-coverage-<build>.json
  llm-calibration-<round>.json
  build-manifest-<build>.json
```

## 9. Governance

- The maintainer who applies a correction cannot be the only reviewer of its evidence.
- A disputed correction is reverted by a new curated record that supersedes it, not by a SQL edit.
- A published accuracy claim names the sample size, the design, the date, and the confidence
  interval.
- A retraction is a release note and a new build, not a silent edit.
- All audit evidence is retained for at least the life of the dataset.

## 10. References

The full citations, URLs, and reading notes are in the research report. The program draws on:

- WHO Data Quality Review and related facility-list assessment guidance;
- SQUAD and MFL (Master Facility List) assessment practice;
- prediction-powered inference (PPI) for combining a small gold set with model labels;
- recent work on LLM-assisted data quality and calibration (including Choi et al.,
  arXiv:2610.35698, and Ather 2026, as verified in the research report);
- standard survey sampling and capture-recapture texts for the design and dependence caveats.

When a reference is used in a public claim, cite the specific paper or guidance, not this plan.
