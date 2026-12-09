"""Property-based invariants for the shared accent-folding text helpers.

``fold_accents`` is a one-character ``translate`` map shared with the SQL
search migration, so its length/idempotence behaviour is a contract: folding
twice must not change the text again, and ASCII query text must pass through
untouched. See ``docs/invariants.md``.
"""

from __future__ import annotations

import string

from hypothesis import given, seed, settings
from hypothesis import strategies as st
from philfacilities_core.domain.text import ACCENT_FROM, ACCENT_TO, fold_accents, sql_literal

SEED = 20261210
prop = settings(max_examples=200, deadline=None)


@seed(SEED)
@prop
@given(st.text(max_size=80))
def test_fold_accents_preserves_length(value: str) -> None:
    assert len(fold_accents(value)) == len(value)


@seed(SEED)
@prop
@given(st.text(max_size=80))
def test_fold_accents_is_idempotent(value: str) -> None:
    assert fold_accents(fold_accents(value)) == fold_accents(value)


@seed(SEED)
@prop
@given(st.text(alphabet=string.printable, max_size=80))
def test_fold_accents_leaves_ascii_unchanged(value: str) -> None:
    assert fold_accents(value) == value


@seed(SEED)
@prop
@given(st.integers(min_value=0, max_value=len(ACCENT_FROM) - 1))
def test_fold_accents_maps_each_source_char_to_paired_target(index: int) -> None:
    folded = fold_accents(ACCENT_FROM[index])
    assert folded == ACCENT_TO[index]
    assert len(folded) == 1


@seed(SEED)
@prop
@given(st.text(max_size=60))
def test_sql_literal_roundtrips(value: str) -> None:
    literal = sql_literal(value)
    assert literal.startswith("'")
    assert literal.endswith("'")
    assert literal[1:-1].replace("''", "'") == value
