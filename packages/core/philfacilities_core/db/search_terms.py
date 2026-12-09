"""Single source of truth for the public search-vocabulary view definition.

The view feeds did-you-mean suggestions, so it must apply the same rights gate
as every other public read. Source keys are included only when their release and
dataset are publication-cleared (or explicitly synthetic). Generated vectors use
the same portable accent folding as query parsing.
"""

from __future__ import annotations

from ..domain.rights import PUBLIC_GATE_STATUSES, PUBLIC_RIGHTS
from ..domain.text import sql_fold_lowercase, sql_literal

MV_NAME = "stats.search_terms"


def _sql_list(values: frozenset[str] | set[str]) -> str:
    return ", ".join(sql_literal(value) for value in sorted(values))


def search_terms_view_sql() -> str:
    public_record = (
        "(datasets.is_synthetic IS TRUE OR ("
        f"datasets.redistribution_status IN ({_sql_list(PUBLIC_RIGHTS)}) AND "
        f"datasets.publication_status IN ({_sql_list(PUBLIC_GATE_STATUSES)}) AND "
        f"releases.publication_status IN ({_sql_list(PUBLIC_GATE_STATUSES)})"
        "))"
    )
    tokens = (
        ("core.facilities", "display_name", "publication_status = 'public'"),
        ("core.facilities", "official_name", "publication_status = 'public'"),
        ("records", "source_record_key", None),
        ("geo.administrative_units", "name", None),
    )
    branches: list[str] = []
    for table, column, extra_filter in tokens:
        select_from = table
        filters: list[str] = []
        if column == "source_record_key":
            select_from = (
                "source.records\n"
                "    JOIN source.facility_source_links "
                "ON facility_source_links.source_record_id = records.id\n"
                "    JOIN core.facilities "
                "ON facilities.id = facility_source_links.facility_id\n"
                "    JOIN source.releases ON releases.id = records.release_id\n"
                "    JOIN source.datasets ON datasets.id = releases.dataset_id"
            )
            filters.extend([f"facilities.{extra_filter}" if extra_filter else "", public_record])
        elif table == "core.facilities":
            filters.append(extra_filter or "")
        qualified = f"{table}.{column}" if table != "records" else f"records.{column}"
        # One translate pass folds diacritics and case; the old lower(sql_fold(…))
        # form scanned each of the 628k source records twice.
        folded = sql_fold_lowercase(f"coalesce({qualified}, '')")
        where = " AND ".join(part for part in filters if part)
        branches.append(
            "    SELECT regexp_split_to_table(\n"
            f"        {folded}, '[^[:alnum:]]+') AS token\n"
            f"    FROM {select_from}" + (f"\n    WHERE {where}" if where else "")
        )
    return (
        f"CREATE MATERIALIZED VIEW {MV_NAME} AS\n"
        "SELECT token, now() AS refreshed_at\n"
        "FROM (\n" + "\n    UNION ALL\n".join(branches) + "\n) AS search_tokens\n"
        "WHERE length(token) >= 3\n"
        "GROUP BY token"
    )


def create_index_statements() -> tuple[str, str]:
    return (
        f"CREATE UNIQUE INDEX ux_search_terms_token ON {MV_NAME} (token)",
        f"CREATE INDEX ix_search_terms_token_trgm ON {MV_NAME} USING gin (token gin_trgm_ops)",
    )
