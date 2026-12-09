"""Administrative (PSGC) resolution for facility aggregation.

Extracted from ``aggregation``: the ``_AdminIndex`` built from the latest
geographic release, city/barangay alias folding, and the city/barangay
resolvers used to attach PSGC codes to source rows. ``aggregation``
re-exports every name here so existing imports from that module keep
working unchanged.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from philfacilities_core.db.models import (
    AdministrativeUnit,
    GeographicRelease,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.identity import (
    normalize_name,
)


@dataclass
class _AdminIndex:
    city_alias_to_codes: dict[str, set[str]]
    city_names: dict[str, str]
    barangay_names: dict[str, str]
    administrative_tokens: frozenset[str]
    # Province/region-scoped city aliases resolve duplicate municipality names
    # (for example the several "San Isidro" municipalities).
    city_alias_to_parent_alias_codes: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    # Barangay names repeat across the country, so resolution is scoped by the
    # parent city/municipality code.
    barangay_alias_to_parent_codes: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    city_region_codes: dict[str, str] = field(default_factory=dict)
    region_names: dict[str, str] = field(default_factory=dict)
    region_alias_to_codes: dict[str, set[str]] = field(default_factory=dict)


_SAINT_ALIASES = {"sta": "santa", "sto": "santo", "st": "saint"}


# Established alternate spellings used by DepEd in its administrative fields.
# These name the same city; they do not merge two different administrative
# units.
_CITY_SPELLING_ALIASES = {
    "baliuag": "baliwag",
    "kalookan": "caloocan",
    "ozamis": "ozamiz",
}


_REGION_SHORT_ALIASES = {
    "ncr": "national capital region",
    "car": "cordillera administrative region",
    "barmm": "bangsamoro autonomous region in muslim mindanao",
}


def _city_aliases(name: str) -> set[str]:
    """Return comparable aliases for a city/municipality name.

    DepEd publishes forms such as ``SURIGAO CITY (Capital)``,
    ``CITY MALAYBALAY (Capital)`` and ``STA. RITA``. Parenthetical qualifiers
    are administrative notes (or former names), not part of the name, and saint
    abbreviations are expanded so they match the official PSGC spelling.
    """

    normalized = normalize_name(re.sub(r"\([^)]*\)", " ", name or ""))
    if not normalized:
        return set()
    tokens = [
        _CITY_SPELLING_ALIASES.get(token, _SAINT_ALIASES.get(token, token))
        for token in normalized.split()
        if token not in {"capital", "poblacion"}
    ]
    normalized = " ".join(tokens)
    aliases = {normalized}
    for prefix in ("city of ", "municipality of "):
        if normalized.startswith(prefix):
            base = normalized[len(prefix) :].strip()
            aliases.add(base)
            # Addresses usually write "Lucena City" even when the official
            # name is "City of Lucena".
            aliases.add(f"{base} city" if prefix == "city of " else f"{base} municipality")
    if normalized.startswith("city ") and not normalized.startswith("city of "):
        base = normalized[len("city ") :].strip()
        aliases.add(base)
        aliases.add(f"{base} city")
    for suffix in (" city", " municipality"):
        if normalized.endswith(suffix):
            aliases.add(normalized[: -len(suffix)].strip())
    return {alias for alias in aliases if alias}


def _load_admin_index(session: Session) -> _AdminIndex:
    latest_release_id = session.scalar(
        select(GeographicRelease.id).order_by(GeographicRelease.retrieved_at.desc()).limit(1)
    )
    if latest_release_id is None:
        return _AdminIndex({}, {}, {}, set())
    units = list(
        session.scalars(
            select(AdministrativeUnit).where(AdministrativeUnit.release_id == latest_release_id)
        ).all()
    )
    by_code = {unit.psgc_code: unit for unit in units}
    city_names: dict[str, str] = {}
    barangay_names: dict[str, str] = {}
    region_names: dict[str, str] = {}
    alias_codes: dict[str, set[str]] = defaultdict(set)
    parent_alias_codes: dict[tuple[str, str], set[str]] = defaultdict(set)
    barangay_alias_codes: dict[tuple[str, str], set[str]] = defaultdict(set)
    city_region_codes: dict[str, str] = {}
    region_alias_codes: dict[str, set[str]] = defaultdict(set)
    tokens: set[str] = set()
    for unit in units:
        name = normalize_name(unit.name)
        if not name:
            continue
        tokens.update(name.split())
        if unit.geographic_level == "region":
            region_names[unit.psgc_code] = unit.name
            for alias in _city_aliases(unit.name):
                region_alias_codes[alias].add(unit.psgc_code)
            for short, long_name in _REGION_SHORT_ALIASES.items():
                if long_name in normalize_name(unit.name):
                    region_alias_codes[short].add(unit.psgc_code)

    for unit in units:
        if unit.geographic_level == "municipality":
            city_names[unit.psgc_code] = unit.name
            aliases = _city_aliases(unit.name)
            parent = by_code.get(unit.parent_psgc_code)
            parent_aliases = _city_aliases(parent.name) if parent else set()
            region_code: str | None = None
            if parent is not None:
                if parent.geographic_level == "region":
                    region_code = parent.psgc_code
                elif parent.parent_psgc_code:
                    grandparent = by_code.get(parent.parent_psgc_code)
                    if grandparent is not None and grandparent.geographic_level == "region":
                        region_code = grandparent.psgc_code
            if region_code:
                city_region_codes[unit.psgc_code] = region_code
                parent_aliases |= _city_aliases(region_names.get(region_code, ""))
            for alias in aliases:
                alias_codes[alias].add(unit.psgc_code)
                tokens.update(alias.split())
                for parent_alias in parent_aliases:
                    parent_alias_codes[(alias, parent_alias)].add(unit.psgc_code)
        elif unit.geographic_level == "barangay":
            barangay_names[unit.psgc_code] = unit.name
            if unit.parent_psgc_code:
                for alias in _barangay_aliases(unit.name):
                    barangay_alias_codes[(alias, unit.parent_psgc_code)].add(unit.psgc_code)
                    tokens.update(alias.split())
    return _AdminIndex(
        city_alias_to_codes={alias: codes for alias, codes in alias_codes.items() if codes},
        city_names=city_names,
        barangay_names=barangay_names,
        administrative_tokens=frozenset(tokens),
        city_alias_to_parent_alias_codes={
            key: codes for key, codes in parent_alias_codes.items() if codes
        },
        barangay_alias_to_parent_codes={
            key: codes for key, codes in barangay_alias_codes.items() if codes
        },
        city_region_codes=city_region_codes,
        region_names=region_names,
        region_alias_to_codes={
            alias: codes for alias, codes in region_alias_codes.items() if codes
        },
    )


_SUB_CITY_PREFIXES = frozenset(
    {
        "barangay",
        "blk",
        "block",
        "bldg",
        "brgy",
        "building",
        "floor",
        "lot",
        "purok",
        "sitio",
        "unit",
        "zone",
    }
)


def _city_codes_in_text(text: str, admin: _AdminIndex) -> set[str]:
    """Resolve the longest city/municipality alias mentioned in ``text``."""

    tokens = normalize_name(text).split()
    for size in (4, 3, 2, 1):
        codes: set[str] = set()
        for index in range(len(tokens) - size + 1):
            codes.update(
                admin.city_alias_to_codes.get(" ".join(tokens[index : index + size]), set())
            )
        if codes:
            return codes
    return set()


def _city_from_address(address: str | None, admin: _AdminIndex) -> str | None:
    """Resolve a city/municipality from a free-text address.

    Philippine addresses often append the province after the city. A province
    can share its name with an unrelated city (``Lucena City, Quezon`` versus
    ``Quezon City``), so a whole-string token match is ambiguous. Prefer the
    address segment that explicitly says city/municipality, then the first
    segment that is not a barangay/street fragment, and never guess between
    genuinely ambiguous bare names.
    """

    if not address:
        return None
    segments = [segment for segment in re.split(r"[,;]", address) if normalize_name(segment)]
    for segment in segments:
        tokens = set(normalize_name(segment).split())
        if not tokens & {"city", "municipality"}:
            continue
        codes = _city_codes_in_text(segment, admin)
        if len(codes) == 1:
            return next(iter(codes))
        if len(codes) > 1:
            return None
    for segment in segments:
        tokens = normalize_name(segment).split()
        if tokens and tokens[0] in _SUB_CITY_PREFIXES:
            continue
        codes = _city_codes_in_text(segment, admin)
        if len(codes) == 1:
            return next(iter(codes))
        if len(codes) > 1:
            return None
    codes = _city_codes_in_text(address, admin)
    return next(iter(codes)) if len(codes) == 1 else None


_BARANGAY_TOKEN_ALIASES = {
    "bry": "bgy",
    "brgy": "bgy",
    "bgy": "bgy",
    "pob": "poblacion",
    "pobl": "poblacion",
}


def _barangay_aliases(name: str | None) -> set[str]:
    """Return comparable aliases for a barangay name.

    DepEd writes ``BRY. NO. 18, SAN QUIRINO (POB.)`` while PSGC writes
    ``Bgy. No. 18, San Quirino (Pob.)``. Abbreviations and saint spellings are
    folded, but the barangay-specific tokens (``Poblacion``) are preserved,
    unlike the city aliases where they are administrative noise.
    """

    normalized = normalize_name(name)
    if not normalized:
        return set()
    tokens = [
        _BARANGAY_TOKEN_ALIASES.get(token, _SAINT_ALIASES.get(token, token))
        for token in normalized.split()
    ]
    aliases = {" ".join(tokens)}
    if tokens and tokens[0] == "bgy":
        aliases.add(" ".join(tokens[1:]))
    return {alias for alias in aliases if alias}


def _resolve_city_code(
    admin: _AdminIndex,
    *,
    municipality: str | None,
    division: str | None = None,
    region: str | None = None,
) -> str | None:
    """Resolve a DepEd municipality name to one PSGC city/municipality code.

    The municipality text is matched against PSGC names, then scoped by the
    DepEd division and, as a last resort, the region. Only a unique result is
    returned; an ambiguous name is left unresolved rather than guessed.
    """

    aliases = _city_aliases(municipality or "")
    if not aliases:
        return None
    codes: set[str] = set()
    for alias in aliases:
        codes.update(admin.city_alias_to_codes.get(alias, set()))
    if len(codes) == 1:
        return next(iter(codes))
    hints = [division or ""]
    hints.extend(part.strip() for part in re.split(r"[,/]", division or "") if part.strip())
    for hint in hints:
        for alias in aliases:
            for parent_alias in _city_aliases(hint):
                scoped = admin.city_alias_to_parent_alias_codes.get((alias, parent_alias), set())
                if len(scoped) == 1:
                    return next(iter(scoped))
    # A source that writes "CITY" is describing a city, so a same-named
    # municipality is a different administrative unit. This resolves names
    # such as "BACOLOD CITY" when the city is administratively independent and
    # its province hint no longer matches a reorganised region.
    normalized_municipality = normalize_name(re.sub(r"\([^)]*\)", " ", municipality or ""))
    if " city" in f" {normalized_municipality}" or normalized_municipality.startswith("city "):
        city_codes = {
            code
            for code in codes
            if "city" in normalize_name(admin.city_names.get(code, "")).split()
            or normalize_name(admin.city_names.get(code, "")).startswith("city of ")
        }
        if len(city_codes) == 1:
            return next(iter(city_codes))
    if len(codes) > 1 and region:
        region_codes: set[str] = set()
        for alias in _city_aliases(region):
            region_codes.update(admin.region_alias_to_codes.get(alias, set()))
        regional = {code for code in codes if admin.city_region_codes.get(code) in region_codes}
        if len(regional) == 1:
            return next(iter(regional))
    return None


def _resolve_barangay_code(
    admin: _AdminIndex,
    barangay: str | None,
    city_code: str | None,
) -> str | None:
    """Resolve a barangay name inside one city/municipality to a PSGC code."""

    if not barangay or not city_code:
        return None
    codes: set[str] = set()
    for alias in _barangay_aliases(barangay):
        codes.update(admin.barangay_alias_to_parent_codes.get((alias, city_code), set()))
    return next(iter(codes)) if len(codes) == 1 else None


def _mentions_admin_name(address: str | None, name: str | None) -> bool:
    normalized_address = normalize_name(address)
    normalized_name = normalize_name(name)
    if not normalized_address or not normalized_name:
        return False
    return f" {normalized_name} " in f" {normalized_address} "
