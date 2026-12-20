# Data inclusion and publication policy

> **Status**: binding product and engineering policy.
> **Applies to**: source discovery, acquisition, storage, transformation, canonical records, API, directory, map, statistics, exports, generated reports, and public claims.
> **Decision records**: [ADR 0004](decisions/0004-data-licensing-and-publication-gates.md), [ADR 0008](decisions/0008-publicly-available-data-inclusion.md).
> **Related**: [`DATA-LICENSES.md`](../DATA-LICENSES.md) · [Sources](sources.md) · [Data model](data-model.md)

## 1. What may be published

PhilFacilities publishes qualifying facility records, not every public web page. A dataset may be published when every applicable condition is met:

1. the exact release is **verified**: the file, API response, directory result set, or GIS layer was actually acquired or inspected;
2. it is **publicly available** through an open public route;
3. **no explicit prohibition** applies to the intended storage, transformation, and publication;
4. only non-personal, non-sensitive fields are published;
5. provenance, attribution, the rights basis, and a takedown route are recorded.

Absence of an explicit licence is **not by itself a prohibition**, nor proof of public domain. This policy is a documented product and engineering decision, **not legal advice**, and does not override a licence, terms of use, contract, FOI condition, data-use agreement, privacy law, or other explicit restriction. Explicit restrictions always control. Access-controlled, agreement-bound, personal, sensitive, security-relevant, or expressly non-redistributable data stays excluded or restricted even when some records can be viewed publicly.

## 2. Eligibility checklist

| # | Requirement | Evidence required |
|---|---|---|
| 1 | **Exact release verified** | The actual file/response/layer was acquired or inspected. Record URL, publisher, release label, reference period, retrieval time, checksum, schema, record count, parser version. A homepage or catalogue entry is not a verified release. |
| 2 | **Open public availability** | Available to the general public without authentication, payment, FOI, agreement, token, CAPTCHA, challenge, or access-control bypass. Blocked sources remain blocked. |
| 3 | **No explicit prohibition** | No licence, terms, copyright notice, contract, law, or dataset statement prohibits the intended storage/transformation/publication. A generic "all rights reserved" notice is recorded and assessed; expressive content is not copied, and takedown-on-notice applies. |
| 4 | **Field-level privacy and safety review** | Personal names, contacts, patient/student/beneficiary information, security-sensitive details, and sensitive attributes are excluded, minimized, or generalized. The review and excluded fields are recorded. |
| 5 | **Provenance and attribution** | Publisher, dataset, release, URL, retrieval date, reference period, source ID, attribution text, and rights basis retained and visible. |
| 6 | **Takedown and review** | A takedown route and review date are recorded; objections follow section 9. |
| 7 | **Publication gate** | Dataset redistribution state in `PUBLIC_RIGHTS` **and** publication gate `approved`/`published`. A public URL alone never changes the gate. |

## 3. Rights states

Canonical constants live in `packages/core/philfacilities_core/domain/rights.py`; the API and exports use them directly.

| State | Meaning | Public? |
|---|---|---|
| `publicly_available_verified` | Exact release publicly available and verified; no explicit licence or permission found; no explicit prohibition; reviewed fields only; provenance, attribution, takedown recorded | **Yes**, with approved/published gate |
| `approved_public_redistribution` | Explicit licence or terms permits the recorded scope | **Yes** |
| `approved_with_attribution` | Explicit licence, terms, government-work/public-interest basis, or other instrument permits publication with attribution/conditions | **Yes** |
| `unknown` | No rights review completed | No |
| `review_required` | Access, terms, or intended reuse unresolved | No |
| `restricted_non_redistributable` | Redistribution prohibited, agreement-bound, or unresolved | No |
| `denied` | Rights holder refused the intended use | No |
| `expired` | Previously recorded permission is no longer valid | No |

`unknown` and `review_required` are not permanent exclusions; a reviewer may change them only after completing the checklist and recording evidence.

## 4. What is a qualifying facility

PhilFacilities is one registry of qualifying facilities regardless of ownership: government facilities; private or non-government facilities providing a meaningful public service identified by authoritative records; and public-access civic/community/cultural/recreation/market/transport venues with an authoritative public function. It is **not** a registry of every building, parcel, company, store, restaurant, mall, factory, warehouse, home, or point of interest.

| Inclusion class | Meaning | Public? |
|---|---|---|
| `GOVERNMENT_FACILITY` | Owned, operated, maintained, or officially designated by a public body | Yes, when rights and safety permit |
| `PRIVATE_PUBLIC_SERVICE_PROVIDER` | Private, NGO, non-profit, cooperative, religious/non-profit, or mixed facility providing a qualifying public/essential/regulated service | Yes, when criteria and rights permit |
| `PUBLIC_ACCESS_VENUE` | Civic/community/cultural/recreation/market/transport venue with documented public function | Yes, when criteria and rights permit |
| `DISCOVERY_CANDIDATE` | Institution-level record whose owner or qualifying class is not established; published with an explicit unclassified label | Yes, when rights, privacy, and safety permit |

Publication is gated by rights, privacy, safety, and source verification, not by the presence of an ownership claim. These are filters in the same registry and API, not separate databases; government, private-provider, and public-access-venue counts must be reported separately. A combined total is "all qualifying PhilFacilities records", never "government facilities".

### Mandatory inclusion test

1. **Physical facility or service location**: a place, site, campus, compound, building, branch, counter, station, centre, venue, or locatable unit. An organization, company, agency, route, project, licence without a physical location, or statistical aggregate is not itself a facility.
2. **Qualifying public-interest function**: government/service, education, health, social welfare, emergency/DRRM, community/civic/sports/public space, library/museum/culture, market/food-safety, transport, utilities, environment/agriculture, justice/corrections, or another documented public service approved under the taxonomy.
3. **Authoritative facility-level evidence**: official inventory, public directory of individual facilities, licence/accreditation directory identifying a site, LGU inventory or designation, authoritative GIS layer, FOI-supplied facility dataset, institutional directory with site information, or documented data-sharing release. A company registration, generic map listing, user submission, or organization-only list is insufficient.
4. **Rights, privacy, and safety permit publication**: reviewed separately; explicit restrictions or missing decisions keep records internal or quarantined.

### Explicit exclusions

Exclude by default: ordinary shops, restaurants, hotels, malls, supermarkets, cinemas, entertainment businesses, offices, factories, warehouses, commercial premises, private residences; an organization without a physical facility record; places of worship solely because people can enter; roads, bridges, networks, and linear assets; planned projects without completion evidence; and records whose publication creates unacceptable privacy, safety, or security risk.

**Host-site rule:** a private mall, campus, or office building may contain a qualifying service unit. Represent the unit as the facility and link it to the host/site when evidence supports that relationship; do not add the whole host property automatically.

## 5. Ownership, operation, and access

Ownership is not inclusion class. Capture separately when known: inclusion class; ownership type and owner; operator type and operator; manager/maintainer; host/landlord/site owner; funder; regulator/licensor; accreditor/recognition authority; licence type/scope/status/validity; source-stated access conditions; and source evidence for each relationship.

Suggested ownership values: national government, local government, GOCC, public educational institution, other public body, private corporate, private individual/partnership, NGO/non-profit, cooperative, religious/faith-based, public-private joint, unknown.

Do not infer owner or operator from regulator, publisher, funder, accreditor, or host. If the source does not establish it, store `UNKNOWN`. A private facility listed by DOH, PhilHealth, DepEd, CHED, TESDA, DSWD, NMIS, PPA, or CAAP may be included as a private provider; it must never be counted as government-owned merely because an agency regulates or accredits it.

## 6. Excluded and restricted data

The following remain excluded unless a separate, explicit, documented basis permits the specific field and use: personal data (employee, school-head, librarian, patient, student, beneficiary, resident names or contacts); private mobile numbers, personal emails, home addresses; patient/student/beneficiary/personnel/security records; security-sensitive layouts, staffing, patrol, surveillance, access-control, or critical-infrastructure details; data obtained through authentication, payment, FOI, agreement, token, CAPTCHA, or bypass; data under an agreement or FOI condition that does not permit redistribution; explicit "do not redistribute"/"internal use only"/"no scraping" prohibitions; unverified records and uninspected schemas; expressive content, photographs, logos, or substantial copied text; raw source files where terms do not permit re-hosting (publish derived fields instead); and records creating unacceptable risk. A negative finding is retained; a blocked source is not deleted merely because it cannot be published.

## 7. Evidence record

For every dataset and release, record: source ID, slug, publisher, owner; exact URL, access method, retrieval time; release label, publication date, reference period; format, size, SHA-256, raw-object location; inspected schema, field names, row count, validation result; licence/terms/"none found" finding with URL and date; the specific basis for concluding no explicit prohibition applies; fields published and excluded plus privacy review; attribution; redistribution state and gate; reviewer, decision date, next review date, and takedown route.

Facility identity rules: one public facility per real-world facility with source rows retained as evidence; aggregation only on independent evidence (shared official ID, or precise location bridge plus consistent name/place); conflicting IDs or places block automatic merges and stay pending; a type mismatch becomes review-only (`cross_type: true`) and an operator-confirmed merge requires `--allow-facility-type-mismatch`; a retired duplicate is an internal `merged` tombstone with moved evidence and change events; survivor chosen deterministically (official source, most official IDs, most source links, oldest); most precise documented location becomes current with its precision preserved; every automatic merge is reversible and merged slugs remain aliases. Full rules are in [Data model](data-model.md) and [Ingestion](ingestion.md).

[`DATA-LICENSES.md`](../DATA-LICENSES.md) is the rights register; [Sources](sources.md) records acquisition evidence; the enforced code gate is authoritative for public exposure.

## 8. Attribution and provenance

Attribution is retained even when not legally required. Public dataset pages, profiles, exports, and API metadata state the original publisher and dataset/release, official URL and retrieval date, applicable licence or "publicly available; no explicit licence found" basis, required attribution or conditions, and known coverage/precision/status limitations. Do not imply endorsement, partnership, or official status, and do not present a source's factual record as a PhilFacilities assertion beyond what the source supports.

## 9. Takedown and correction

If a publisher, data subject, or authorized representative establishes that a release or field should not be public:

1. block new API responses, downloads, statistics, and map/search exposure for the affected scope;
2. remove or restrict affected public artifacts and caches within project control;
3. preserve only what law/licence/agreement permits for audit, or delete as required;
4. record the request, decision, scope, and date in the rights register;
5. publish a corrected release or notice where appropriate;
6. update the source register and generated reports.

Apply the narrowest scope that resolves the issue; a takedown does not require deleting unrelated records.

### User-submitted corrections

When correction intake is enabled, an anonymous user may report a wrong field value on an **existing** facility through the opt-in endpoint `POST /intake/corrections` (the website instead links reporters to the data-correction GitHub issue template). The scope is narrow: no new facilities, no merges, no closure reports, no names, coordinates, inclusion class, publication status, or operational/licence status. Only `facility_subtype`, `ownership`, `ownership_type`, `operator_type`, and `record_status` are accepted. No reporter identity or contact is collected; do not put personal data in a reason or evidence field.

- A submission is a **tip, not authoritative evidence**. It is stored as an internal `quality.correction_suggestions` row with `status = pending` and changes no public field.
- A maintainer reviews it with `corrections list`, `corrections accept`, `corrections reject`, and `corrections apply`. Acceptance requires an official `evidence_url` (optional at submit, **mandatory at accept**); the user's own report never qualifies as evidence.
- The source itself is **never overwritten**. If the source is wrong, record the discrepancy and follow the source/parser re-ingestion route in [Contributing](contributing.md) §8. Only a reviewed, source-linked assertion and `history.facility_change_events` entry change public data; the publication gate in sections 1–2 and 11 is unchanged.
- Reviewer name, review note, and evidence stay private, as with `quality.match_candidates`; the public change event uses the non-personal label `correction-review:<suggestion_id>`. The suggestion table is never exposed through a public endpoint.
- Intake is **disabled by default** and becomes available only when explicitly enabled through `PHILFACILITIES_CORRECTION_INTAKE_ENABLED` and the corresponding web build flag. See [Public API](api.md) §12, [Data model](data-model.md), and [ADR 0010](decisions/0010-correction-intake-and-safe-application.md).

### Curated corrections

Maintainer-reviewed corrections live in `data/curated/corrections/` and are applied with `philfacilities-ingest curated apply`. They are not anonymous intake: each record names an exact source reference, a reviewed old and new value, a reason, at least one evidence URL with a short quote and retrieval date, a role-based reviewer, and a review date.

- The curated dataset is an **internal review record** approved for public redistribution (`approved_public_redistribution`). Store evidence URLs and the minimum supporting quote only; do not copy a full page, restricted content, or personal data.
- Evidence must be the official or primary page that states the value, not another aggregator. A generic home page is not enough for a specific value.
- A second reviewer is required for an ownership or record-status change, a conflict with another source, a campus parent or child, or PDF/image-only evidence. A reviewer never approves their own correction as the second reviewer.
- The source value is never overwritten. The correction writes a confirmed assertion and a public change event, and `curated` authority ranks above `official` only for the reviewed field. It is not a general claim that the rest of the record is verified.
- A correction is reversed by a new record with `supersedes`, not by deleting the assertion or editing an applied file. The files are part of the build manifest, so a clean rebuild reapplies the reviewed decision.

Reviewed identity decisions live in `data/curated/identity/`. They are the only reviewed path that may choose a survivor for a duplicate pair. Each decision names one survivor and one or more duplicates by exact `(agency_code, source_entity_id)`, with the same evidence, role-based reviewer, and review date as a correction. A second reviewer is required when the decision merges a campus parent or child, changes the only source link for a published facility, or resolves a ref that another source treats as a different institution. The merge uses the audited path: source links and typed relationships move to the survivor, the duplicate becomes an internal tombstone, and undo restores the recorded state. Never delete a tombstone or rewrite the links by hand. The identity file is part of the build manifest, so a clean rebuild replays the same merge.

Reviewed campus manifests live in `data/curated/campuses/`. They are the only reviewed source of a campus hierarchy. Each manifest names the parent and every child by exact `(agency_code, source_entity_id)` refs and cites an official unit list; a unit that is not on that list is not linked. Children remain ordinary published facilities with their own slug, location, source links, and publication state. The hierarchy is one level: a child has at most one `PARENT_OF` parent in this program. A child may inherit the parent's PSGC as a location code when it has none of its own; it never inherits the parent's coordinates, licenses, or registry identifiers. A merged tombstone or internal record is not a valid manifest ref. The manifest is part of the build manifest, so a clean rebuild applies the same hierarchy.

## 10. Decision examples

| Situation | Decision | Basis |
|---|---|---|
| Public government directory, names and addresses, no licence found | Include reviewed institutional fields | `publicly_available_verified` |
| Public PDF with librarian names, mobile numbers, institutional addresses | Include institution-level fields; withhold personal contacts | `publicly_available_verified`; privacy review |
| Official directory with branch phone/email, no named staff | Publish institutional channels with provenance | Field-level privacy review |
| Named contact person or personal mobile/email | Withhold personal fields; publish institutional channel if separate | Personal-data minimization |
| "All rights reserved" but factual office locations | Publish factual locator fields, record notice, attribution, takedown-on-notice | Documented public-record decision, not public domain |
| Source says "do not copy or redistribute" | Exclude or keep internal | Explicit prohibition controls |
| Source available only through FOI or agreement | Publish only permitted fields/scope | Agreement controls |
| HTTP 403, CAPTCHA, or challenge | Record the block; do not bypass | Access-control rules |
| OpenStreetMap under ODbL 1.0 | Publish with ODbL attribution and share-alike | `approved_with_attribution` |
| DepEd EBEIS with school-head names | Publish institution-level fields only; withhold names | Recorded government-work basis |
| Private hospital in a PhilHealth directory | Include as `PRIVATE_PUBLIC_SERVICE_PROVIDER`; never government-owned | Accreditation is not ownership |
| Private mall hosting a PRC service centre | Include the service unit; link the private host | Host-site rule |
| Road, bridge, proposed project, or ordinary business | Exclude or model as a separate asset/project | Inclusion test fails |

## 11. Implementation and governance

- `packages/core/philfacilities_core/domain/rights.py` defines the vocabulary and `PUBLIC_RIGHTS`; `publicly_available_verified` is public-compatible.
- `dataset_is_publishable()` requires a public rights state **and** an approved/published gate; adding a state to `PUBLIC_RIGHTS` does not bypass the gate.
- API, downloads, statistics, detail source evidence, assertions, school/health observations, map, and search all use the same gate.
- Public membership follows the dataset's latest published release; a failed newer attempt does not displace the last good release.
- An internal-only release may store assertions against a public facility for audit but cannot rewrite canonical identity, location, profiles, or publication state.
- Manual `ingest-file` and `apply-publication-decisions` invocations that publish records must name a reviewer; the command may not infer a rights decision.
- Tests cover the vocabulary, public state, gate requirement, latest-release membership, internal-write protection, and reviewer-recorded decisions.
- No migration is needed for a new `redistribution_status` string; existing releases retain their state until reviewed re-ingestion or explicit update.

This document and [ADR 0008](decisions/0008-publicly-available-data-inclusion.md) amend the restrictive reading of [ADR 0004](decisions/0004-data-licensing-and-publication-gates.md) for verified, publicly available datasets with no explicit prohibition. The rest of ADR 0004 remains in force. Any expansion into a new private-sector facility class requires a documented public-interest rationale, authoritative source, facility-level identity evidence, facility/provider/site/host boundary, ownership and access semantics, privacy and safety risks, publication rights, and the effect on category counts and API clients; update this policy, the data model, the source catalog, and the rights register together.
