# Architecture decision records

Short records of decisions that shape the repository. Each record states the
context, the decision, and the consequences that later work must respect. Update a
record only by adding a new one that supersedes it.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-monorepo-service-boundaries.md) | Monorepo with independently deployable services | Accepted |
| [0002](0002-canonical-facility-identity.md) | Canonical facility identity and reviewed source links | Accepted |
| [0003](0003-temporal-model-and-history.md) | Append-only source releases and explicit change history | Accepted |
| [0004](0004-data-licensing-and-publication-gates.md) | Separate code and data rights with publication gates | Accepted; amended by 0008 |
| [0005](0005-coordinate-precision-and-matching.md) | Preserve coordinate precision; never auto-merge | Accepted |
| [0006](0006-basemap-provider.md) | MapLibre renderer with a configurable, licensed basemap | Proposed for production; demo in use |
| [0007](0007-api-versioning-and-bulk-exports.md) | Stable `/v1` contract and gated bulk exports | Accepted |
| [0008](0008-publicly-available-data-inclusion.md) | Include verified, publicly available data with no explicit prohibition | Accepted |
| [0009](0009-mcp-server-boundary.md) | MCP is a public-API-only read adapter | Accepted |
| [0010](0010-correction-intake-and-safe-application.md) | Anonymous correction intake with reviewed, source-backed application | Accepted |
| [0011](0011-smart-search.md) | Native full-text and trigram search with deterministic intent | Accepted |
| [0012](0012-repository-layout-and-shared-core.md) | Three apps, shared core, and app-local Rust | Accepted |
| [0013](0013-rust-for-measured-hot-paths.md) | Rust only for measured hot paths | Accepted |
| [0014](0014-api-read-performance-search.md) | Scoped trigram threshold, one-pass count, name-first suggest | Accepted |
| [0015](0015-api-read-projections.md) | Read projections, additive geospatial options, single-pass serialization | Accepted |
| [0016](0016-curated-inputs-and-campus-hierarchy.md) | Curated inputs as reviewed authority; exact-ref campus hierarchy and deterministic hash | Accepted |
| [0017](0017-health-capability-signals.md) | Health capability signals derived only from published `facility_type_detail`; Service Capability and licensure rejected as capability sources | Accepted |

This directory satisfies the ADR list in
[Architecture](../architecture.md#9-architecture-decisions).
