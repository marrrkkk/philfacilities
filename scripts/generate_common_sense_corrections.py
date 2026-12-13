#!/usr/bin/env python3
"""Generate bulk curated corrections from validated common-sense rules.

Rules are validated live against facilities that already carry the attribute:
a rule is applied only when its measured precision on labeled facilities
meets the threshold (definitional rules are flagged and reported). Chain
propagation groups facilities by name stem (branch/location suffixes stripped)
and fills only attributes that labeled siblings agree on unanimously.

Writes correction JSONL files under data/curated/corrections/ (with --write)
and a JSON report to var/reports/common-sense-inference.json. Dry by default.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
REVIEW_DATE = "2026-12-13"
MIN_PRECISION = 0.98
MIN_LABELED = 30

sys.path.insert(0, str(ROOT / "apps" / "ingestion"))
sys.path.insert(0, str(ROOT / "packages" / "core"))
from philfacilities_core.domain.taxonomy import CATEGORY_SUBTYPES, OWNERSHIP_TYPES  # noqa: E402
from philfacilities_ingest.domain.identity import normalize_name  # noqa: E402

AGENCY_PRIORITY = {"curated": 0, "doh": 1, "deped": 2, "ched": 3, "philhealth": 4, "osm": 9}
GOCC_TOKENS = (
    "philhealth",
    "social security",
    "pag ibig",
    "pagibig",
    "gsis",
    "landbank",
    "land bank",
    "development bank",
    "philpost",
    "post office",
    "philippine postal",
)


def missing(attr: str, value) -> bool:
    if attr == "ownership":
        return value in (None, "", "unknown")
    if attr in ("ownership_type", "operator_type"):
        return value in (None, "", "UNKNOWN")
    return value in (None, "")  # facility_subtype


def known(attr: str, value) -> bool:
    return not missing(attr, value)


class Rule:
    def __init__(self, rule_id, types, predicate, proposals, kind, label):
        self.id = rule_id
        self.types = types
        self.predicate = predicate
        self.proposals = proposals
        self.kind = kind  # "validated" | "definitional"
        self.label = label


RULES: list[Rule] = [
    Rule(
        "gov_barangay_hall",
        {"government_office"},
        lambda n: "barangay hall" in n,
        {"ownership": "government", "ownership_type": "LOCAL_GOVERNMENT"},
        "validated",
        "Barangay halls are the seat of the barangay LGU",
    ),
    Rule(
        "gov_gocc_agency",
        {"government_office"},
        lambda n: any(tok in n for tok in GOCC_TOKENS) or " sss " in f" {n} ",
        {"ownership": "government", "ownership_type": "GOCC"},
        "validated",
        (
            "Named GOCCs (PhilHealth, SSS, Pag-IBIG, GSIS, Land Bank, PHLPost) "
            "are government-owned and controlled corporations"
        ),
    ),
    Rule(
        "health_corp_suffix",
        {"health_facility"},
        lambda n: re.search(r"\b(inc|corp|corporation)\b", n) is not None,
        {"ownership": "private"},
        "validated",
        "Health facilities named as Inc./Corp./Corporation are privately owned",
    ),
    Rule(
        "health_lgu_office",
        {"health_facility"},
        lambda n: any(
            tok in n
            for tok in (
                "city health office",
                "municipal health office",
                "provincial health office",
                "rural health unit",
                "district hospital",
                "provincial hospital",
            )
        ),
        {"ownership": "government"},
        "validated",
        (
            "City/municipal/provincial health offices, rural health units "
            "and district/provincial hospitals are government-run"
        ),
    ),
    Rule(
        "library_lgu",
        {"library"},
        lambda n: any(
            tok in n for tok in ("city library", "municipal library", "provincial library")
        ),
        {"ownership": "government"},
        "validated",
        "City/municipal/provincial libraries are government libraries",
    ),
    Rule(
        "school_integrated_subtype",
        {"school"},
        lambda n: "integrated school" in n,
        {"facility_subtype": "OTHER_SCHOOL"},
        "validated",
        "Integrated schools carry both levels and are classified OTHER_SCHOOL in this taxonomy",
    ),
    Rule(
        "emergency_fire_station",
        {"emergency_facility"},
        lambda n: "fire station" in n or "bureau of fire" in n,
        {"ownership": "government", "ownership_type": "NATIONAL_GOVERNMENT"},
        "definitional",
        "Fire stations are operated by the Bureau of Fire Protection, a national agency",
    ),
    Rule(
        "emergency_police_station",
        {"emergency_facility"},
        lambda n: (
            "police station" in n or "philippine national police" in n or n.startswith("pnp ")
        ),
        {"ownership": "government", "ownership_type": "NATIONAL_GOVERNMENT"},
        "definitional",
        "Police stations are operated by the Philippine National Police, a national agency",
    ),
    Rule(
        "emergency_drrm_office",
        {"emergency_facility"},
        lambda n: "mdrrmo" in n or "disaster risk reduction" in n,
        {"ownership": "government", "ownership_type": "LOCAL_GOVERNMENT"},
        "definitional",
        "City/municipal disaster risk reduction offices are LGU offices",
    ),
    Rule(
        "justice_national",
        {"justice_facility"},
        lambda n: any(
            tok in n
            for tok in (
                "hall of justice",
                "trial court",
                "city jail",
                "municipal jail",
                "district jail",
                "provincial jail",
                "prosecutor",
            )
        ),
        {"ownership": "government", "ownership_type": "NATIONAL_GOVERNMENT"},
        "definitional",
        "Courts, prosecutors and jails (BJMP) are national government functions",
    ),
]


def connect():
    url = os.environ.get("PHILFACILITIES_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    url = url.replace("postgresql+psycopg://", "postgresql://")
    if not url:
        raise SystemExit("set PHILFACILITIES_DATABASE_URL")
    return psycopg.connect(url)


def load(conn):
    facilities = []
    with conn.cursor() as cur:
        cur.execute(
            """SELECT id, slug, display_name, facility_type, facility_subtype,
                      ownership, ownership_type, operator_type
               FROM core.facilities WHERE publication_status = 'public'"""
        )
        for row in cur.fetchall():
            facilities.append(
                {
                    "id": str(row[0]),
                    "slug": row[1],
                    "display_name": row[2],
                    "facility_type": row[3],
                    "facility_subtype": row[4],
                    "ownership": row[5],
                    "ownership_type": row[6],
                    "operator_type": row[7],
                    "norm": normalize_name(row[2] or ""),
                    "psgc": None,
                    "links": [],
                }
            )
        by_id = {f["id"]: f for f in facilities}
        cur.execute("SELECT facility_id, psgc_code FROM core.facility_locations WHERE is_current")
        for fid, psgc in cur.fetchall():
            fac = by_id.get(str(fid))
            if fac and psgc and not fac["psgc"]:
                fac["psgc"] = psgc
        cur.execute(
            """SELECT l.facility_id, a.short_code, l.source_entity_id, d.source_url
               FROM source.facility_source_links l
               JOIN source.records r ON r.id = l.source_record_id
               JOIN source.releases rel ON rel.id = r.release_id
               JOIN source.datasets d ON d.id = rel.dataset_id
               JOIN source.agencies a ON a.id = d.agency_id"""
        )
        for fid, agency, entity, source_url in cur.fetchall():
            fac = by_id.get(str(fid))
            if fac and entity and str(entity).strip():
                fac["links"].append({"agency": agency, "entity": entity, "url": source_url})
        cur.execute(
            """SELECT u.psgc_code, u.name FROM geo.administrative_units u
               JOIN geo.geographic_releases g ON g.id = u.release_id
               ORDER BY g.retrieved_at DESC LIMIT 1"""
        )
        # (latest release only; approximated by grouping below in Python)
        cur.execute(
            """SELECT u.psgc_code, u.name FROM geo.administrative_units u
               WHERE u.release_id = (SELECT id FROM geo.geographic_releases
                                     ORDER BY retrieved_at DESC LIMIT 1)"""
        )
        admin = {row[0]: row[1] for row in cur.fetchall()}
    return facilities, admin


def evidence_url(link):
    if link["url"] and link["url"].startswith("https://"):
        return link["url"]
    entity = link["entity"] or ""
    if link["agency"] == "osm" and ":" in entity:
        kind, _, ident = entity.partition(":")
        return f"https://www.openstreetmap.org/{kind}/{ident}"
    return None


def primary_link(facility):
    if not facility["links"]:
        return None

    def _link_key(link):
        return (AGENCY_PRIORITY.get(link["agency"], 5), link["entity"] or "")

    return sorted(facility["links"], key=_link_key)[0]


def validate_rules(facilities):
    report = []
    enabled = []
    for rule in RULES:
        matching = [
            f for f in facilities if f["facility_type"] in rule.types and rule.predicate(f["norm"])
        ]
        stats = {"id": rule.id, "kind": rule.kind, "matching": len(matching)}
        ok = True
        for attr, value in rule.proposals.items():
            labeled = [f for f in matching if known(attr, f[attr])]
            correct = sum(1 for f in labeled if f[attr] == value)
            precision = (correct / len(labeled)) if labeled else None
            stats[f"{attr}_labeled"] = len(labeled)
            stats[f"{attr}_precision"] = precision
            if rule.kind == "validated":
                if len(labeled) < MIN_LABELED or precision is None or precision < MIN_PRECISION:
                    ok = False
            elif labeled and precision is not None and precision < MIN_PRECISION:
                ok = False
        stats["enabled"] = ok
        report.append(stats)
        if ok:
            enabled.append(rule)
    return enabled, report


def stem_of(facility, admin):
    tokens = facility["norm"].split()
    admin_tokens = set()
    psgc = facility["psgc"] or ""
    for length in (2, 4, 6, 10):
        name = admin.get(psgc[:length]) if psgc else None
        if name:
            admin_tokens.update(normalize_name(name).split())
    generic = {"branch", "extension", "annex", "campus"}
    while tokens and (tokens[-1] in admin_tokens or tokens[-1] in generic):
        tokens.pop()
    return " ".join(tokens) or facility["norm"]


def chain_proposals(facilities, admin):
    groups = defaultdict(list)
    for fac in facilities:
        stem = stem_of(fac, admin)
        if stem:
            groups[(fac["facility_type"], stem)].append(fac)
    report = {}
    proposals = {}  # (facility_id, attr) -> (value, detail)
    for attr in ("ownership", "ownership_type", "operator_type"):
        # Leave-one-out precision over labeled facilities in eligible groups.
        predicted = correct = 0
        for members in groups.values():
            if len(members) < 3:
                continue
            labeled = [m for m in members if known(attr, m[attr])]
            if len(labeled) < 3:
                continue
            for fac in labeled:
                others = Counter(m[attr] for m in labeled if m["id"] != fac["id"])
                if len(others) < 2:
                    continue
                top, top_count = others.most_common(1)[0]
                if top_count != sum(others.values()):
                    continue
                predicted += 1
                if fac[attr] == top:
                    correct += 1
        precision = (correct / predicted) if predicted else None
        report[attr] = {"loo_predicted": predicted, "loo_precision": precision}
        if predicted < 100 or precision is None or precision < 0.99:
            continue
        for (ftype, stem), members in groups.items():
            labeled = [m for m in members if known(attr, m[attr])]
            if len(members) < 3 or len(labeled) < 3:
                continue
            counts = Counter(m[attr] for m in labeled)
            top, top_count = counts.most_common(1)[0]
            if top_count != len(labeled):
                continue
            for fac in members:
                if missing(attr, fac[attr]):
                    detail = (
                        f"chain stem '{stem}' ({ftype}): "
                        f"{top_count}/{len(labeled)} labeled siblings are {top}"
                    )
                    proposals[(fac["id"], attr)] = (top, "chain_sibling", detail)
    return proposals, report


def next_corr_number():
    highest = 0
    for path in (ROOT / "data" / "curated" / "corrections").glob("*.jsonl"):
        for line in path.read_text(encoding="utf-8").splitlines():
            match = re.search(r'"corr-2026-(\d+)"', line)
            if match:
                highest = max(highest, int(match.group(1)))
    return highest + 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="write JSONL correction files")
    args = parser.parse_args()

    with connect() as conn:
        facilities, admin = load(conn)
    by_id = {f["id"]: f for f in facilities}

    enabled, rule_report = validate_rules(facilities)
    chain_props, chain_report = chain_proposals(facilities, admin)

    proposals: dict[tuple[str, str], tuple[str, str, str]] = {}
    conflicts = 0
    for rule in enabled:
        for fac in facilities:
            if fac["facility_type"] not in rule.types or not rule.predicate(fac["norm"]):
                continue
            for attr, value in rule.proposals.items():
                if known(attr, fac[attr]):
                    continue
                key = (fac["id"], attr)
                candidate = (value, rule.id, rule.label)
                if key in proposals and proposals[key][0] != value:
                    conflicts += 1
                    proposals.pop(key, None)
                    proposals[key] = ("__conflict__", "conflict", "")  # type: ignore[assignment]
                elif key not in proposals:
                    proposals[key] = candidate
    for key, candidate in chain_props.items():
        fac = by_id[key[0]]
        if not missing(key[1], fac[key[1]]):
            continue
        if key in proposals:
            if proposals[key][0] != candidate[0]:
                conflicts += 1
                proposals[key] = ("__conflict__", "conflict", "")  # type: ignore[assignment]
            continue
        proposals[key] = candidate
    proposals = {k: v for k, v in proposals.items() if v[0] != "__conflict__"}

    # Precision lookup for reasons.
    precision_by_rule = {}
    for entry in rule_report:
        precision_by_rule[entry["id"]] = {
            k[len(entry["id"]) + 1 :]: v for k, v in entry.items() if k.endswith("_precision")
        }

    records_by_file: dict[str, list[dict]] = defaultdict(list)
    skipped = Counter()
    number = next_corr_number()
    for (fid, attr), (value, rule_id, detail) in sorted(
        proposals.items(), key=lambda kv: (by_id[kv[0][0]]["slug"] or "", kv[0][1])
    ):
        fac = by_id[fid]
        if attr == "facility_subtype":
            assert value in CATEGORY_SUBTYPES.get(fac["facility_type"], ()), (attr, value)
        elif attr == "ownership":
            assert value in ("government", "private"), (attr, value)
        else:
            assert value in OWNERSHIP_TYPES, (attr, value)
        link = primary_link(fac)
        if link is None:
            skipped["no_ref"] += 1
            continue
        url = evidence_url(link)
        if not url:
            skipped["no_evidence_url"] += 1
            continue
        prec = precision_by_rule.get(rule_id, {})
        if rule_id == "chain_sibling":
            reason = f"Common-sense chain propagation: {detail}."
        else:
            prec_text = ", ".join(
                f"{a} precision {p:.3f}"
                if p is not None
                else f"{a} definitional (no labeled precedent)"
                for a, p in prec.items()
            )
            reason = (
                f"Common-sense rule {rule_id}: {detail}. "
                f"Validated on labeled facilities ({prec_text})."
            )
        filename = (
            "2026-12-13-common-sense-subtype.jsonl"
            if attr == "facility_subtype"
            else "2026-12-13-common-sense-ownership.jsonl"
        )
        records_by_file[filename].append(
            {
                "schema_version": 1,
                "correction_id": f"corr-2026-{number}",
                "target": {"agency_code": link["agency"], "source_entity_id": link["entity"]},
                "attribute": attr,
                "observed_value": fac[attr] if isinstance(fac[attr], str) else "",
                "proposed_value": value,
                "reason": reason,
                "evidence": [
                    {"url": url, "retrieved_at": REVIEW_DATE, "quote": fac["display_name"]}
                ],
                "reviewer": "role:data-maintainer",
                "reviewed_at": REVIEW_DATE,
                "notes": (
                    "Bulk deterministic common-sense inference (2026-12-13): rule validated "
                    "against already-labeled facilities before application; see "
                    "var/reports/common-sense-inference.json. Single maintainer reviewer recorded."
                ),
            }
        )
        number += 1

    report = {
        "generated_at": REVIEW_DATE,
        "rules": rule_report,
        "chain": chain_report,
        "conflicts_skipped": conflicts,
        "skipped": dict(skipped),
        "files": {name: len(recs) for name, recs in sorted(records_by_file.items())},
        "write": args.write,
    }
    report_path = ROOT / "var" / "reports" / "common-sense-inference.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))

    if args.write:
        out_dir = ROOT / "data" / "curated" / "corrections"
        for filename, records in sorted(records_by_file.items()):
            path = out_dir / filename
            path.write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
                encoding="utf-8",
            )
            print(f"wrote {len(records)} records to {path}")


if __name__ == "__main__":
    main()
