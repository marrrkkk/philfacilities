"""External-accuracy audit: provenance census, stratified sampling, estimators.

Implements the verification program in
``.plan/data-integrity/03-verification-program.md``: provenance is checked by
census (invariants P1-P10), accuracy by a stratified probability sample with
design weights, and LLM labels are calibrated against human gold labels before
any scale use. No function here writes canonical data.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    Dataset,
    Facility,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_core.db.publication import public_dataset_release_condition
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from philfacilities_ingest.pipeline.build_manifest import DEFAULT_CURATED_ROOT, facility_key_map

AUDIT_SCHEMA_VERSION = 1
MIN_PER_STRATUM = 20
SUBGROUP_MIN_N = 30
Z_95 = 1.959964

# PSGC region prefix (first two digits) to island group. Region 13 is NCR;
# 17 is the newer MIMAROPA-region split code and stays with Luzon.
_ISLAND_BY_REGION_PREFIX = {
    "01": "Luzon",
    "02": "Luzon",
    "03": "Luzon",
    "04": "Luzon",
    "05": "Luzon",
    "17": "Luzon",
    "06": "Visayas",
    "07": "Visayas",
    "08": "Visayas",
    "09": "Mindanao",
    "10": "Mindanao",
    "11": "Mindanao",
    "12": "Mindanao",
    "14": "Mindanao",
    "15": "Mindanao",
    "16": "Mindanao",
    "13": "NCR",
}

PROVENANCE_INVARIANTS = (
    "P1",
    "P2",
    "P3",
    "P4",
    "P5",
    "P6",
    "P7",
    "P8",
    "P9",
    "P10",
)


def island_group(psgc_code: str | None) -> str:
    """Map a PSGC code to its island group; missing PSGC stays ``unknown``."""
    if not psgc_code:
        return "unknown"
    return _ISLAND_BY_REGION_PREFIX.get(str(psgc_code)[:2], "unknown")


def geometry_cell(*, has_point: bool, has_address: bool) -> str:
    if has_point:
        return "point"
    if has_address:
        return "address_only"
    return "none"


def stratum_of(row: dict[str, Any]) -> str:
    return f"{row['facility_type']}|{row['island_group']}"


def build_frame(session: Session) -> list[dict[str, Any]]:
    """Return the published-facility sampling frame with stratum fields."""

    keys = facility_key_map(session)
    locations = {
        facility_id: (has_point, has_address, psgc)
        for facility_id, has_point, has_address, psgc in session.execute(
            select(
                FacilityLocation.facility_id,
                (FacilityLocation.latitude.is_not(None) & FacilityLocation.longitude.is_not(None)),
                FacilityLocation.address_text.is_not(None),
                FacilityLocation.psgc_code,
            ).where(FacilityLocation.is_current.is_(True))
        ).all()
    }
    source_counts: dict[Any, int] = {}
    for facility_id, count in session.execute(
        select(
            FacilitySourceLink.facility_id,
            func.count(func.distinct(FacilitySourceLink.source_record_id)),
        ).group_by(FacilitySourceLink.facility_id)
    ).all():
        source_counts[facility_id] = int(count or 0)

    frame: list[dict[str, Any]] = []
    rows = session.execute(
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            Facility.facility_subtype,
            Facility.ownership,
            Facility.record_status,
        ).where(
            Facility.publication_status == "public",
            Facility.record_status != "merged",
        )
    ).all()
    for facility_id, slug, name, ftype, subtype, ownership, status in rows:
        has_point, has_address, psgc = locations.get(facility_id, (False, False, None))
        cell = geometry_cell(has_point=bool(has_point), has_address=bool(has_address))
        count = source_counts.get(facility_id, 0)
        source_cell = "1" if count <= 1 else "2" if count == 2 else "3+"
        frame.append(
            {
                "facility_id": str(facility_id),
                "facility_key": keys.get(facility_id) or f"unlinked:{slug or facility_id}",
                "slug": slug,
                "display_name": name,
                "facility_type": ftype,
                "facility_subtype": subtype,
                "ownership": ownership,
                "record_status": status,
                "psgc_code": psgc,
                "island_group": island_group(psgc),
                "geometry_cell": cell,
                "source_count": count,
                "source_cell": source_cell,
                "stratum": f"{ftype}|{island_group(psgc)}",
            }
        )
    frame.sort(key=lambda row: row["facility_key"])
    return frame


def _hash_key(seed: int, facility_key: str) -> str:
    return hashlib.sha256(f"{seed}|{facility_key}".encode()).hexdigest()


def frame_hash(frame: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for row in frame:
        digest.update(json.dumps(row, sort_keys=True, separators=(",", ":"), default=str).encode())
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def allocate_strata(
    frame: list[dict[str, Any]], n: int, *, minimum: int = MIN_PER_STRATUM
) -> dict[str, int]:
    """Proportional allocation with a per-stratum minimum, totalling ``n``."""

    sizes = Counter(stratum_of(row) for row in frame)
    if not sizes:
        return {}
    total = len(frame)
    target = min(n, total)
    allocation = {name: min(size, max(0, min(minimum, target))) for name, size in sizes.items()}
    # Largest-remainder proportional fill above the minima.
    remaining = target - sum(allocation.values())
    remainders: list[tuple[float, str]] = []
    for name, size in sizes.items():
        exact = target * size / total
        floor_extra = math.floor(exact) - allocation[name]
        remainders.append((exact - math.floor(exact), name))
        add = min(max(floor_extra, 0), size - allocation[name], remaining) if remaining > 0 else 0
        allocation[name] += add
        remaining -= add
    for _, name in sorted(remainders, reverse=True):
        if remaining <= 0:
            break
        if allocation[name] < sizes[name]:
            allocation[name] += 1
            remaining -= 1
    # Trim back if minima overshot the target.
    excess = sum(allocation.values()) - target
    if excess > 0:
        for name in sorted(allocation, key=lambda s: allocation[s], reverse=True):
            cut = min(excess, allocation[name])
            allocation[name] -= cut
            excess -= cut
            if excess <= 0:
                break
    return {name: allocation[name] for name in sorted(allocation) if allocation[name] > 0}


def draw_sample(
    frame: list[dict[str, Any]], n: int, *, seed: int, minimum: int = MIN_PER_STRATUM
) -> list[dict[str, Any]]:
    """Draw a stratified PPS sample; size measure is ``1 + source_count``.

    Within each stratum rows are ordered by a seeded hash of the stable
    facility key, then systematic PPS selection walks the cumulative size.
    Inclusion probability is ``allocation * size / stratum_size_total`` capped
    at 1, and the design weight is its reciprocal.
    """

    allocation = allocate_strata(frame, n, minimum=minimum)
    by_stratum: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in frame:
        by_stratum[stratum_of(row)].append(row)

    sample: list[dict[str, Any]] = []
    for stratum in sorted(allocation):
        rows = sorted(by_stratum[stratum], key=lambda r: _hash_key(seed, r["facility_key"]))
        take = allocation[stratum]
        sizes = [1 + int(row.get("source_count") or 0) for row in rows]
        total_size = sum(sizes)
        if take >= len(rows):
            for row, size in zip(rows, sizes, strict=True):
                sample.append(_sample_row(row, stratum, size, total_size, len(rows), seed))
            continue
        step = total_size / take
        start = int(_hash_key(seed, f"start|{stratum}")[:8], 16) / 0xFFFFFFFF * step
        cumulative = 0.0
        index = 0
        picked: set[int] = set()
        point = start
        while len(picked) < take and index < len(rows):
            while index < len(rows) and cumulative + sizes[index] <= point:
                cumulative += sizes[index]
                index += 1
            if index >= len(rows):
                break
            if index not in picked:
                picked.add(index)
                sample.append(
                    _sample_row(rows[index], stratum, sizes[index], total_size, take, seed)
                )
            point += step
        # Defensive fill if floating-point edges left the allocation short.
        if len(picked) < take:
            for idx, row in enumerate(rows):
                if idx not in picked:
                    sample.append(_sample_row(row, stratum, sizes[idx], total_size, take, seed))
                    picked.add(idx)
                    if len(picked) >= take:
                        break
    sample.sort(key=lambda row: row["facility_key"])
    return sample


def _sample_row(
    row: dict[str, Any], stratum: str, size: int, total_size: int, take: int, seed: int
) -> dict[str, Any]:
    inclusion = min(1.0, take * size / total_size) if total_size else 1.0
    return {
        **row,
        "stratum": stratum,
        "seed": seed,
        "size_measure": size,
        "inclusion_probability": inclusion,
        "weight": (1.0 / inclusion) if inclusion > 0 else 0.0,
    }


def estimate_proportion(
    rows: list[dict[str, Any]],
    *,
    z: float = Z_95,
) -> dict[str, Any]:
    """Weighted proportion with stratified (linearization) variance and FPC.

    Each row needs ``correct`` (bool), ``weight``, ``stratum`` and
    ``frame_stratum_n``. A stratum sampled once contributes no within-stratum
    variance; that limitation is reported in the result.
    """

    if not rows:
        return {"estimate": None, "standard_error": None, "ci_95": [None, None], "n": 0}
    weight_sum = sum(float(r["weight"]) for r in rows)
    if weight_sum <= 0:
        return {"estimate": None, "standard_error": None, "ci_95": [None, None], "n": len(rows)}
    estimate = sum(float(r["weight"]) * (1.0 if r["correct"] else 0.0) for r in rows) / weight_sum

    by_stratum: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_stratum[str(row["stratum"])].append(row)
    variance = 0.0
    single_strata: list[str] = []
    for stratum, srows in by_stratum.items():
        n_h = len(srows)
        frame_n = int(srows[0].get("frame_stratum_n") or n_h)
        if n_h < 2:
            single_strata.append(stratum)
            continue
        fpc = max(0.0, 1.0 - n_h / frame_n) if frame_n > 0 else 0.0
        residuals = [
            float(r["weight"]) * ((1.0 if r["correct"] else 0.0) - estimate) / weight_sum
            for r in srows
        ]
        mean_residual = sum(residuals) / n_h
        ss = sum((value - mean_residual) ** 2 for value in residuals)
        variance += fpc * (n_h / (n_h - 1)) * ss
    standard_error = math.sqrt(variance)
    low = max(0.0, estimate - z * standard_error)
    high = min(1.0, estimate + z * standard_error)
    return {
        "estimate": estimate,
        "standard_error": standard_error,
        "ci_95": [low, high],
        "n": len(rows),
        "weighted_n": weight_sum,
        "strata": len(by_stratum),
        "single_observation_strata": single_strata,
        "subgroup_sufficient": len(rows) >= SUBGROUP_MIN_N,
    }


def accuracy_report(
    labels: list[dict[str, Any]],
    *,
    weights: dict[str, dict[str, Any]] | None = None,
    frame_strata: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Weighted accuracy per field from gold label rows.

    ``weights`` maps facility_key to its sample row (weight + stratum). Rows
    without a sample row fall back to weight 1 in an ``unweighted`` stratum so
    a pilot can be reported before sampling weights exist, labelled as such.
    """

    by_field: dict[str, list[dict[str, Any]]] = defaultdict(list)
    unlabeled_weight = False
    for label in labels:
        key = label["facility_key"]
        sample_row = (weights or {}).get(key)
        if sample_row is None:
            unlabeled_weight = True
            weight = float(label.get("weight") or 1.0)
            stratum = label.get("stratum") or "unweighted"
            frame_n = int(label.get("frame_stratum_n") or 0)
        else:
            weight = float(sample_row["weight"])
            stratum = str(sample_row["stratum"])
            frame_n = (frame_strata or {}).get(stratum, 0) or int(
                sample_row.get("frame_stratum_n") or 0
            )
        by_field[str(label["field"])].append(
            {
                "correct": _is_correct(label.get("label")),
                "weight": weight,
                "stratum": stratum,
                "frame_stratum_n": frame_n,
            }
        )
    fields = {field: estimate_proportion(rows) for field, rows in sorted(by_field.items())}
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "weighted": not unlabeled_weight,
        "fields": fields,
        "limitations": [
            "Subgroups with n < 30 are flagged insufficient_sample, not reported as precise.",
            "Single-observation strata contribute no within-stratum variance.",
        ]
        + (
            [] if not unlabeled_weight else ["No sample weights matched; estimates are unweighted."]
        ),
    }


def _is_correct(label: Any) -> bool:
    return str(label).strip().lower() in {"correct", "true", "1", "yes"}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def cohens_kappa(pairs: list[tuple[Any, Any]]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    observed = sum(1 for a, b in pairs if a == b) / n
    labels = sorted({str(a) for a, _ in pairs} | {str(b) for _, b in pairs})
    pe = 0.0
    for label in labels:
        pa = sum(1 for a, _ in pairs if str(a) == label) / n
        pb = sum(1 for _, b in pairs if str(b) == label) / n
        pe += pa * pb
    if pe >= 1.0:
        return 1.0 if observed == 1.0 else 0.0
    return (observed - pe) / (1.0 - pe)


def krippendorff_alpha_nominal(units: list[list[Any]]) -> float | None:
    """Krippendorff's alpha (nominal) over units with >= 2 pairable labels."""

    coincidence: Counter[tuple[str, str]] = Counter()
    pairable = 0
    for unit in units:
        values = [str(v) for v in unit if v is not None]
        if len(values) < 2:
            continue
        pairable += 1
        for i, first in enumerate(values):
            for second in values[i + 1 :]:
                coincidence[(first, second)] += 1
                coincidence[(second, first)] += 1
    if pairable == 0:
        return None
    total = sum(coincidence.values())
    if total == 0:
        return None
    totals: Counter[str] = Counter()
    for (first, _), count in coincidence.items():
        totals[first] += count
    observed_disagreement = sum(count for (a, b), count in coincidence.items() if a != b) / total
    expected_disagreement = 1.0 - sum((count / total) ** 2 for count in totals.values())
    if expected_disagreement == 0:
        return 1.0 if observed_disagreement == 0 else 0.0
    return 1.0 - observed_disagreement / expected_disagreement


def agreement_report(labels: list[dict[str, Any]]) -> dict[str, Any]:
    """Per-field inter-rater agreement from double-labeled gold rows."""

    by_field_unit: dict[tuple[str, str], list[Any]] = defaultdict(list)
    for label in labels:
        by_field_unit[(str(label["field"]), str(label["facility_key"]))].append(label.get("label"))
    fields: dict[str, Any] = {}
    for field in sorted({name for name, _ in by_field_unit}):
        units = [
            values
            for (name, _), values in by_field_unit.items()
            if name == field and len(values) >= 2
        ]
        pairs = [(values[0], values[1]) for values in units if len(values) >= 2]
        fields[field] = {
            "double_labeled_units": len(units),
            "cohens_kappa": cohens_kappa(pairs),
            "krippendorff_alpha": krippendorff_alpha_nominal(units),
            "target_alpha": 0.80,
            "meets_target": None,
        }
        alpha = fields[field]["krippendorff_alpha"]
        fields[field]["meets_target"] = (alpha is not None and alpha >= 0.80) if units else None
    return {"schema_version": AUDIT_SCHEMA_VERSION, "fields": fields}


def _auroc(labels: list[int], scores: list[float]) -> float | None:
    positives = [(score, 1) for score, y in zip(scores, labels, strict=True) if y == 1]
    negatives = [(score, 0) for score, y in zip(scores, labels, strict=True) if y == 0]
    if not positives or not negatives:
        return None
    wins = 0.0
    for p_score, _ in positives:
        for n_score, _ in negatives:
            if p_score > n_score:
                wins += 1.0
            elif p_score == n_score:
                wins += 0.5
    return wins / (len(positives) * len(negatives))


def _ece(labels: list[int], probs: list[float], *, bins: int = 10) -> float | None:
    if not labels:
        return None
    total = len(labels)
    error = 0.0
    for b in range(bins):
        lo, hi = b / bins, (b + 1) / bins
        idx = [i for i, p in enumerate(probs) if (lo <= p < hi) or (b == bins - 1 and p == hi)]
        if not idx:
            continue
        mean_prob = sum(probs[i] for i in idx) / len(idx)
        mean_label = sum(labels[i] for i in idx) / len(idx)
        error += (len(idx) / total) * abs(mean_prob - mean_label)
    return error


def calibration_report(
    gold: list[dict[str, Any]], predictions: list[dict[str, Any]]
) -> dict[str, Any]:
    """Per-field LLM calibration against gold labels, plus a scale decision.

    Gold rows: ``{facility_key, field, label}``. Prediction rows:
    ``{facility_key, field, label|probability, abstain?}`` where the label is
    the model's ``correct``/``incorrect`` proposal. Rows in predictions that
    have no gold row form the larger unlabeled set used by the PPI estimate.
    """

    gold_by_key: dict[tuple[str, str], bool] = {}
    for row in gold:
        gold_by_key[(str(row["facility_key"]), str(row["field"]))] = _is_correct(row.get("label"))

    pred_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in predictions:
        pred_by_key[(str(row["facility_key"]), str(row["field"]))] = row

    fields: dict[str, Any] = {}
    for field in sorted({name for _, name in gold_by_key}):
        keys = [key for key in gold_by_key if key[1] == field]
        labels: list[int] = []
        probs: list[float] = []
        abstained = 0
        tp = tn = fp = fn = 0
        for key in keys:
            pred = pred_by_key.get(key)
            truth = 1 if gold_by_key[key] else 0
            if (
                pred is None
                or pred.get("abstain") is True
                or (pred.get("label") is None and pred.get("probability") is None)
            ):
                abstained += 1
                continue
            prob_raw = pred.get("probability")
            if prob_raw is not None:
                prob = float(prob_raw)
            else:
                prob = 1.0 if _is_correct(pred.get("label")) else 0.0
            predicted = 1 if prob >= 0.5 else 0
            labels.append(truth)
            probs.append(prob)
            if predicted == 1 and truth == 1:
                tp += 1
            elif predicted == 1 and truth == 0:
                fp += 1
            elif predicted == 0 and truth == 1:
                fn += 1
            else:
                tn += 1
        n_scored = len(labels)
        sensitivity = tp / (tp + fn) if (tp + fn) else None
        specificity = tn / (tn + fp) if (tn + fp) else None
        brier = (
            sum((p - y) ** 2 for p, y in zip(probs, labels, strict=True)) / n_scored
            if n_scored
            else None
        )
        ece = _ece(labels, probs)
        auroc = _auroc(labels, probs)
        meets_scale = bool(
            ece is not None
            and ece <= 0.10
            and sensitivity is not None
            and sensitivity >= 0.90
            and specificity is not None
            and specificity >= 0.90
        )
        fields[field] = {
            "gold_n": len(keys),
            "scored_n": n_scored,
            "abstention_rate": (abstained / len(keys)) if keys else None,
            "sensitivity": sensitivity,
            "specificity": specificity,
            "brier_score": brier,
            "expected_calibration_error": ece,
            "auroc": auroc,
            "confusion": {"tp": tp, "tn": tn, "fp": fp, "fn": fn},
            "decision": "scale" if meets_scale else "triage_only",
            "ppi": _ppi(field, gold_by_key, pred_by_key),
        }
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "fields": fields,
        "limitations": [
            "LLM labels are never used as ground truth; the decision is scale only when "
            "ECE <= 0.10 and sensitivity/specificity >= 0.90 on human gold labels.",
            "PPI here is the simple difference estimator (large-sample mean plus the "
            "gold-set bias correction), reported with an approximate normal interval.",
        ],
    }


def _numeric_prediction(row: dict[str, Any]) -> float | None:
    if row.get("abstain") is True:
        return None
    if row.get("probability") is not None:
        return float(row["probability"])
    if row.get("label") is not None:
        return 1.0 if _is_correct(row.get("label")) else 0.0
    return None


def _ppi(
    field: str,
    gold_by_key: dict[tuple[str, str], bool],
    pred_by_key: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    gold_keys = [key for key in gold_by_key if key[1] == field]
    large_values = [
        value
        for key, row in pred_by_key.items()
        if key[1] == field and (value := _numeric_prediction(row)) is not None
    ]
    gold_values = [1.0 if gold_by_key[key] else 0.0 for key in gold_keys]
    gold_pred_values = [
        value
        for key in gold_keys
        if key in pred_by_key and (value := _numeric_prediction(pred_by_key[key])) is not None
    ]
    paired = min(len(gold_values), len(gold_pred_values))
    if not large_values or paired == 0:
        return {
            "estimate": None,
            "ci_95": [None, None],
            "large_n": len(large_values),
            "gold_n": len(gold_values),
        }

    def _mean_var(values: list[float]) -> tuple[float, float]:
        mean = sum(values) / len(values)
        var = sum((v - mean) ** 2 for v in values) / len(values)
        return mean, var

    mean_large, var_large = _mean_var(large_values)
    # Bias correction uses paired gold/prediction rows in gold order.
    diffs: list[float] = []
    for key in gold_keys:
        pred = pred_by_key.get(key)
        value = _numeric_prediction(pred) if pred else None
        if value is not None:
            diffs.append((1.0 if gold_by_key[key] else 0.0) - value)
    mean_diff, var_diff = _mean_var(diffs)
    estimate = mean_large + mean_diff
    standard_error = math.sqrt(var_large / len(large_values) + var_diff / len(diffs))
    return {
        "estimate": estimate,
        "standard_error": standard_error,
        "ci_95": [
            max(0.0, estimate - Z_95 * standard_error),
            min(1.0, estimate + Z_95 * standard_error),
        ],
        "large_n": len(large_values),
        "gold_n": len(diffs),
    }


def curated_evidence_violations(root: Path = DEFAULT_CURATED_ROOT) -> list[dict[str, Any]]:
    """P10: every curated record carries evidence URL(s) and a reviewer role."""

    violations: list[dict[str, Any]] = []

    def _check_evidence(record: dict[str, Any], where: str) -> None:
        evidence = record.get("evidence")
        urls: list[str] = []
        if isinstance(evidence, list):
            urls = [str(item.get("url") or "") for item in evidence if isinstance(item, dict)]
        elif isinstance(evidence, dict):
            urls = [str(evidence.get("url") or "")]
        if not urls or not all(url.startswith("https://") for url in urls):
            violations.append({"where": where, "problem": "missing or non-https evidence url"})
        reviewer = str(record.get("reviewer") or "")
        if not reviewer.startswith("role:"):
            violations.append({"where": where, "problem": "missing reviewer role"})

    corrections = root / "corrections"
    if corrections.exists():
        for path in sorted(corrections.glob("*.jsonl")):
            for line_no, record in enumerate(_iter_jsonl(path), start=1):
                _check_evidence(record, f"{path}:{line_no}")
    identity = root / "identity"
    if identity.exists():
        for path in sorted(identity.glob("*.jsonl")):
            for line_no, record in enumerate(_iter_jsonl(path), start=1):
                _check_evidence(record, f"{path}:{line_no}")
    campuses = root / "campuses"
    if campuses.exists():
        for path in sorted(campuses.glob("*.json")):
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                violations.append({"where": str(path), "problem": f"unreadable manifest: {exc}"})
                continue
            official = record.get("official_list") or {}
            url = str(official.get("url") or "")
            if not url.startswith("https://"):
                violations.append(
                    {"where": str(path), "problem": "missing or non-https official_list url"}
                )
            reviewer = str(record.get("reviewer") or "")
            if not reviewer.startswith("role:"):
                violations.append({"where": str(path), "problem": "missing reviewer role"})
    return violations


def _iter_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _invariant(
    invariant_id: str,
    count: int,
    sample: list[Any],
    *,
    description: str,
) -> dict[str, Any]:
    return {
        "id": invariant_id,
        "description": description,
        "count": int(count),
        "sample": sample,
        "ok": int(count) == 0,
    }


def run_provenance_census(
    session: Session,
    *,
    curated_root: Path = DEFAULT_CURATED_ROOT,
    sample_limit: int = 20,
    manifest_hash: str | None = None,
) -> dict[str, Any]:
    """Run invariants P1-P10 as a census of the canonical database."""

    published = (Facility.publication_status == "public") & (Facility.record_status != "merged")
    has_link = select(FacilitySourceLink.id).where(FacilitySourceLink.facility_id == Facility.id)

    def _slugs(stmt, limit: int) -> list[str]:
        rows = session.execute(stmt.limit(limit)).scalars().all()
        return [str(row) for row in rows]

    invariants: list[dict[str, Any]] = []

    # P1: every published facility has at least one source link.
    stmt = select(Facility.slug).where(published, ~has_link.exists()).order_by(Facility.slug)
    count = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    invariants.append(
        _invariant(
            "P1",
            int(count),
            _slugs(stmt, sample_limit),
            description="Published facility without a source link",
        )
    )

    # P2: every source link points to a record in a release.
    orphan_link = (
        select(FacilitySourceLink.id)
        .outerjoin(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .outerjoin(Release, SourceRecord.release_id == Release.id)
        .where(SourceRecord.id.is_(None) | Release.id.is_(None))
    )
    count = session.scalar(select(func.count()).select_from(orphan_link.subquery())) or 0
    sample = (
        [str(r) for r in session.execute(orphan_link.limit(sample_limit)).scalars().all()]
        if count
        else []
    )
    invariants.append(
        _invariant(
            "P2",
            int(count),
            sample,
            description="Source link without a source record/release",
        )
    )

    # P3: current location of a published facility has a source record.
    stmt = (
        select(Facility.slug)
        .join(FacilityLocation, FacilityLocation.facility_id == Facility.id)
        .where(
            published,
            FacilityLocation.is_current.is_(True),
            FacilityLocation.source_record_id.is_(None),
        )
        .order_by(Facility.slug)
    )
    count = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    invariants.append(
        _invariant(
            "P3",
            int(count),
            _slugs(stmt, sample_limit),
            description="Published facility current location without a source record",
        )
    )

    # P4: published relationships carry a source record.
    rel_stmt = (
        select(FacilityRelationship.id)
        .join(Facility, FacilityRelationship.subject_facility_id == Facility.id)
        .where(
            Facility.publication_status == "public",
            FacilityRelationship.source_record_id.is_(None),
        )
    )
    count = session.scalar(select(func.count()).select_from(rel_stmt.subquery())) or 0
    sample = (
        [str(r) for r in session.execute(rel_stmt.limit(sample_limit)).scalars().all()]
        if count
        else []
    )
    invariants.append(
        _invariant(
            "P4",
            int(count),
            sample,
            description="Relationship between published facilities without a source record",
        )
    )

    # P5: every PARENT_OF edge has both endpoints published (and not tombstones).
    from sqlalchemy.orm import aliased

    subj = aliased(Facility)
    obj = aliased(Facility)
    p5_stmt = (
        select(FacilityRelationship.id)
        .join(subj, FacilityRelationship.subject_facility_id == subj.id)
        .join(obj, FacilityRelationship.object_facility_id == obj.id)
        .where(
            FacilityRelationship.relationship_type == "PARENT_OF",
            (subj.publication_status != "public")
            | (obj.publication_status != "public")
            | (subj.record_status == "merged")
            | (obj.record_status == "merged"),
        )
    )
    count = session.scalar(select(func.count()).select_from(p5_stmt.subquery())) or 0
    sample = (
        [str(r) for r in session.execute(p5_stmt.limit(sample_limit)).scalars().all()]
        if count
        else []
    )
    invariants.append(
        _invariant(
            "P5",
            int(count),
            sample,
            description="PARENT_OF edge with an unpublished or tombstone endpoint",
        )
    )

    # P6: no published facility is a merge tombstone.
    stmt = (
        select(Facility.slug)
        .where(
            Facility.publication_status == "public",
            Facility.record_status == "merged",
        )
        .order_by(Facility.slug)
    )
    count = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    invariants.append(
        _invariant(
            "P6",
            int(count),
            _slugs(stmt, sample_limit),
            description="Published facility that is a merge tombstone",
        )
    )

    # P7: a public facility must have at least one link to a rights-cleared,
    # published release (when it has links at all; linkless rows are P1).
    public_link = (
        select(FacilitySourceLink.id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .where(
            FacilitySourceLink.facility_id == Facility.id,
            public_dataset_release_condition(),
        )
    )
    stmt = (
        select(Facility.slug)
        .where(published, has_link.exists(), ~public_link.exists())
        .order_by(Facility.slug)
    )
    count = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    invariants.append(
        _invariant(
            "P7",
            int(count),
            _slugs(stmt, sample_limit),
            description="Published facility with no rights-cleared published source link",
        )
    )

    # P8: every assertion's facility links to the assertion's source record.
    from philfacilities_core.db.models import AttributeAssertion

    linked_assertion = select(FacilitySourceLink.id).where(
        FacilitySourceLink.facility_id == AttributeAssertion.facility_id,
        FacilitySourceLink.source_record_id == AttributeAssertion.source_record_id,
    )
    p8_stmt = select(AttributeAssertion.id).where(~linked_assertion.exists())
    count = session.scalar(select(func.count()).select_from(p8_stmt.subquery())) or 0
    sample = (
        [str(r) for r in session.execute(p8_stmt.limit(sample_limit)).scalars().all()]
        if count
        else []
    )
    invariants.append(
        _invariant(
            "P8",
            int(count),
            sample,
            description="Assertion whose facility has no link to the assertion source record",
        )
    )

    # P9: geom matches latitude/longitude on current locations (1e-5 deg tol).
    p9_row = session.execute(
        text(
            """
            WITH flagged AS (
                SELECT facility_id FROM core.facility_locations
                WHERE is_current AND latitude IS NOT NULL AND longitude IS NOT NULL
                  AND (
                    geom IS NULL
                    OR abs(ST_X(geom::geometry) - longitude::float8) > 1e-5
                    OR abs(ST_Y(geom::geometry) - latitude::float8) > 1e-5
                  )
            )
            SELECT (SELECT count(*) FROM flagged) AS violations,
                   coalesce(
                       (SELECT array_agg(facility_id::text)
                        FROM (
                            SELECT facility_id FROM flagged ORDER BY facility_id LIMIT 20
                        ) sample_rows),
                       '{}'
                   ) AS sample
            """
        )
    ).one()
    invariants.append(
        _invariant(
            "P9",
            int(p9_row[0] or 0),
            [str(v) for v in (p9_row[1] or [])],
            description="Current location geom disagrees with latitude/longitude",
        )
    )

    # P10: curated claims carry evidence URL and reviewer role (file census).
    violations = curated_evidence_violations(curated_root)
    invariants.append(
        _invariant(
            "P10",
            len(violations),
            violations[:sample_limit],
            description="Curated record without evidence URL or reviewer role",
        )
    )

    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "manifest_hash": manifest_hash,
        "invariants": invariants,
        "violations": sum(item["count"] for item in invariants),
        "ok": all(item["ok"] for item in invariants),
    }
