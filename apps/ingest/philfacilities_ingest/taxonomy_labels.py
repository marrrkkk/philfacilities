"""Shared label folding for controlled facility-subtype vocabularies."""

from __future__ import annotations


def fold_label(value: str | None) -> str:
    """Fold a raw source label for lookup in a controlled-subtype alias map."""

    return " ".join(
        (value or "").replace("_", " ").replace("-", " ").replace("/", " ").split()
    ).lower()
