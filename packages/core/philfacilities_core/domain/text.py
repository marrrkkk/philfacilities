"""Portable accent folding shared by query parsing and the search migration.

PostgreSQL's ``unaccent`` extension is not available on every managed host. The
one-character translate map below folds the Latin diacritics that occur in
Philippine facility names (á, ñ, ë, …) without that extension. Ligatures such as
Æ decompose to two characters and are omitted: SQL ``translate()`` cannot expand
them, but Python's NFKD normalization folds them on the query side and trigram
matching covers the stored spelling.
"""

from __future__ import annotations

import unicodedata


def _accent_translation() -> tuple[str, str]:
    pairs: list[tuple[str, str]] = []
    codes = [*range(0x00C0, 0x0250), *range(0x1E00, 0x1F00)]
    for code in codes:
        char = chr(code)
        folded = "".join(
            part for part in unicodedata.normalize("NFKD", char) if not unicodedata.combining(part)
        )
        if len(folded) == 1 and folded != char:
            pairs.append((char, folded))
    source = "".join(pair[0] for pair in pairs)
    target = "".join(pair[1] for pair in pairs)
    assert len(source) == len(target)
    return source, target


ACCENT_FROM, ACCENT_TO = _accent_translation()
_TRANSLATION = str.maketrans(ACCENT_FROM, ACCENT_TO)


def fold_accents(value: str) -> str:
    return value.translate(_TRANSLATION)


def sql_literal(value: str) -> str:
    """Quote a string as a SQL literal, escaping embedded single quotes."""

    return "'" + value.replace("'", "''") + "'"


def sql_fold(expression: str) -> str:
    """SQL equivalent of :func:`fold_accents`, for generated columns and views."""

    return f"translate({expression}, {sql_literal(ACCENT_FROM)}, {sql_literal(ACCENT_TO)})"


def _fold_lowercase_literals() -> tuple[str, str]:
    from_chars = ACCENT_FROM + "".join(chr(code) for code in range(0x41, 0x5B))
    to_chars = "".join(char.lower() for char in ACCENT_TO) + "".join(
        chr(code) for code in range(0x61, 0x7B)
    )
    assert len(from_chars) == len(to_chars)
    assert len(set(from_chars)) == len(from_chars)
    return sql_literal(from_chars), sql_literal(to_chars)


# Built once at import: the map is an invariant of the accent table, not of the
# caller's expression. Rebuilding it per call cost ~250µs of set/join work.
_FOLD_LOWER_FROM_SQL, _FOLD_LOWER_TO_SQL = _fold_lowercase_literals()


def sql_fold_lowercase(expression: str) -> str:
    """Single-pass accent fold *and* lowercase, for bulk tokenisation.

    The search vocabulary used to call ``lower(sql_fold(col))``, which scanned
    every source record twice before the regex split. Extending the one-to-one
    ``translate`` map with ASCII upper-to-lower pairs (and lowercasing the
    accented replacements) keeps the same result in a single pass. ``translate``
    requires equal-length source and target strings with unique source chars;
    the accent map contains no ASCII letters, so appending A-Z is safe.
    """

    return f"translate({expression}, {_FOLD_LOWER_FROM_SQL}, {_FOLD_LOWER_TO_SQL})"
