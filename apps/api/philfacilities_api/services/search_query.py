"""Pure, database-free query understanding for facility search.

This module normalizes user input, builds a safe ``tsquery`` expression, and
detects high-confidence intent. It never imports SQLAlchemy or the database:
place lookup is injected by the caller so this file can be unit tested in
isolation. Every vocabulary value comes from :mod:`taxonomy`; the alias map is
a search-only spelling aid, never a second taxonomy.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from philfacilities_core.domain import taxonomy

SEARCH_CONFIG = "philfacilities"

_PLACE_PREFIXES = ("city of ", "municipality of ", "barangay ", "brgy ")
_PLACE_SUFFIXES = (" city", " municipality")


def normalize_place_name(name: str) -> str:
    """Strip administrative wrappers so "City of Manila" matches "manila"."""

    normalized = name.strip().lower()
    for prefix in _PLACE_PREFIXES:
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :]
            break
    for suffix in _PLACE_SUFFIXES:
        if normalized.endswith(suffix):
            normalized = normalized[: -len(suffix)]
            break
    return normalized.strip()


Confidence = Literal["applied", "suggested"]

# Tokenizer keeps Unicode letters/digits only. Quotes delimit phrases; every
# other punctuation character is a separator. Nothing here can emit a tsquery
# operator, so raw user input can never be interpreted as search syntax.
_TOKEN_RE = re.compile(r'"([^"]+)"|([^\W_]+)', re.UNICODE)
_SOURCE_ID_RE = re.compile(r"\b[a-z]{2,}(?:[-_][a-z0-9]{2,})+\b")

# Search-only spelling variants. Keys and values are normalized tokens; values
# must be words that occur in source data or taxonomy labels, never new types.
_TOKEN_ALIASES: dict[str, str] = {
    "brgy": "barangay",
    "bgy": "barangay",
    "brgys": "barangay",
    "mun": "municipality",
    "municipal": "municipality",
    "centre": "center",
    "palengke": "market",
    "elementary": "elementary",
    "hs": "high school",
    "rhus": "rural health unit",
    "bhss": "barangay health station",
}

# Multi-word phrases are matched before single words (longest first). Each
# value is a canonical taxonomy code.
_CATEGORY_PHRASES: dict[tuple[str, ...], tuple[str, str, str]] = {
    ("barangay", "health", "station"): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("rural", "health", "unit"): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("health", "center"): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("health", "facility"): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("barangay", "hall"): ("type", taxonomy.GOVERNMENT_OFFICE, "Government office"),
    ("city", "hall"): ("type", taxonomy.GOVERNMENT_OFFICE, "Government office"),
    ("municipality", "hall"): ("type", taxonomy.GOVERNMENT_OFFICE, "Government office"),
    ("post", "office"): ("type", taxonomy.GOVERNMENT_OFFICE, "Government office"),
    ("public", "market"): ("type", taxonomy.PUBLIC_MARKET, "Public market"),
    ("fire", "station"): ("type", taxonomy.EMERGENCY_FACILITY, "Emergency facility"),
    ("police", "station"): ("type", taxonomy.EMERGENCY_FACILITY, "Emergency facility"),
    ("evacuation", "center"): ("type", taxonomy.EMERGENCY_FACILITY, "Emergency facility"),
    ("covered", "court"): ("type", taxonomy.COMMUNITY_FACILITY, "Community facility"),
    ("multipurpose", "hall"): ("type", taxonomy.COMMUNITY_FACILITY, "Community facility"),
    ("elementary", "school"): ("type", taxonomy.SCHOOL, "School"),
    ("secondary", "school"): ("type", taxonomy.SCHOOL, "School"),
    ("high", "school"): ("type", taxonomy.SCHOOL, "School"),
    ("public", "library"): ("type", taxonomy.LIBRARY, "Library"),
    ("public", "space"): ("type", taxonomy.PUBLIC_SPACE, "Public space"),
    ("hospital",): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("clinic",): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("infirmary",): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("rhu",): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("bhs",): ("type", taxonomy.HEALTH_FACILITY, "Health facility"),
    ("school",): ("type", taxonomy.SCHOOL, "School"),
    ("university",): ("type", taxonomy.SCHOOL, "School"),
    ("college",): ("type", taxonomy.SCHOOL, "School"),
    ("library",): ("type", taxonomy.LIBRARY, "Library"),
    ("museum",): ("type", taxonomy.MUSEUM, "Museum"),
    ("market",): ("type", taxonomy.PUBLIC_MARKET, "Public market"),
    ("hall",): ("type", taxonomy.COMMUNITY_FACILITY, "Community hall"),
}

# Audited health capabilities (ADR 0017): words that unambiguously ask for a
# service a published source states. Field is "capability"; values and
# labels come from taxonomy, never invented here.
_CAPABILITY_PHRASES: dict[tuple[str, ...], tuple[str, str, str]] = {
    ("dialysis",): (
        "capability",
        taxonomy.DIALYSIS_CENTER_CAPABILITY,
        taxonomy.HEALTH_CAPABILITY_LABELS[taxonomy.DIALYSIS_CENTER_CAPABILITY],
    ),
    ("animal", "bite"): (
        "capability",
        taxonomy.ANIMAL_BITE_CENTER,
        taxonomy.HEALTH_CAPABILITY_LABELS[taxonomy.ANIMAL_BITE_CENTER],
    ),
    ("blood", "service"): (
        "capability",
        taxonomy.BLOOD_SERVICE,
        taxonomy.HEALTH_CAPABILITY_LABELS[taxonomy.BLOOD_SERVICE],
    ),
    ("birthing", "home"): (
        "capability",
        taxonomy.BIRTHING_HOME_CAPABILITY,
        taxonomy.HEALTH_CAPABILITY_LABELS[taxonomy.BIRTHING_HOME_CAPABILITY],
    ),
}


@dataclass(frozen=True)
class IntentFilter:
    """A detected filter, shown to the user as a chip.

    ``confidence='applied'`` means the API added it to the query;
    ``'suggested'`` means the UI may offer it but the API must not filter on it.
    """

    field: str
    value: str
    label: str
    confidence: Confidence = "applied"

    def as_dict(self) -> dict[str, str]:
        return {
            "field": self.field,
            "value": self.value,
            "label": self.label,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class PlaceMatch:
    """A geography candidate supplied by the caller's database lookup."""

    field: str  # region_code, province_code, municipality_code or barangay_code
    code: str
    name: str
    score: float = 0.0


@dataclass(frozen=True)
class ParsedQuery:
    raw: str
    normalized: str
    tokens: tuple[str, ...]
    # Tokens left after removing words already expressed as an applied filter
    # (or a preposition such as "in"). Empty with an applied intent means the
    # filters alone define the result set.
    match_tokens: tuple[str, ...]
    phrases: tuple[tuple[str, ...], ...]
    tsquery: str
    terms: tuple[str, ...]
    intent: tuple[IntentFilter, ...]
    source_id: str | None = None
    ignored_fields: frozenset[str] = frozenset()

    @property
    def active_intent(self) -> tuple[IntentFilter, ...]:
        return tuple(item for item in self.intent if item.field not in self.ignored_fields)

    @property
    def intent_only(self) -> bool:
        return not self.match_tokens and any(
            item.confidence == "applied" for item in self.active_intent
        )

    @property
    def applied_intent(self) -> tuple[IntentFilter, ...]:
        return tuple(item for item in self.intent if item.confidence == "applied")

    @property
    def suggested_intent(self) -> tuple[IntentFilter, ...]:
        return tuple(item for item in self.intent if item.confidence == "suggested")


def place_level_label(field: str) -> str:
    """Human-readable geography level from a ``*_code`` field name."""

    return field.replace("_code", "").replace("_", " ")


def normalize_query(value: str | None) -> str:
    """Casefold, NFKC-normalize and strip diacritics without dropping punctuation."""

    if not value:
        return ""
    text = unicodedata.normalize("NFKC", value).casefold()
    text = "".join(
        char for char in unicodedata.normalize("NFKD", text) if not unicodedata.combining(char)
    )
    return re.sub(r"\s+", " ", text).strip()


def expand_token(token: str) -> tuple[str, ...]:
    """Return the canonical spellings of one token (possibly a multi-word phrase)."""

    alias = _TOKEN_ALIASES.get(token)
    if alias is None or alias == token:
        return (token,)
    return tuple(normalize_query(alias).split())


def tokenize(value: str | None) -> tuple[tuple[str, ...], tuple[tuple[str, ...], ...]]:
    """Return (tokens, quoted_phrases) from raw user input."""

    text = normalize_query(value)
    tokens: list[str] = []
    phrases: list[tuple[str, ...]] = []
    for match in _TOKEN_RE.finditer(text):
        phrase = match.group(1)
        token = match.group(2)
        if phrase:
            words = tuple(
                inner.group(2)
                for inner in _TOKEN_RE.finditer(normalize_query(phrase))
                if inner.group(2)
            )
            if words:
                phrases.append(words)
                tokens.extend(words)
        elif token:
            tokens.append(token)
    return tuple(tokens), tuple(phrases)


def _ts_word(token: str) -> str:
    # Tokens are whitelisted word characters only; quote anyway for defence.
    quoted = token.replace("'", "''")
    if token.isdigit():
        # PostgreSQL's parser lexes "-1" in "A1-1" as one signed integer, so a
        # bare "1" would not find the place. Accept either spelling.
        return f"('{quoted}':* | '-{quoted}':*)"
    return f"'{quoted}':*"


def build_tsquery(tokens: tuple[str, ...], phrases: tuple[tuple[str, ...], ...]) -> str:
    """Build a safe ``to_tsquery`` expression with prefix and phrase operators."""

    parts: list[str] = []
    for phrase in phrases:
        if phrase:
            parts.append("(" + " <-> ".join(_ts_word(word) for word in phrase) + ")")
    for token in tokens:
        word = _ts_word(token)
        if word not in parts:
            parts.append(word)
    for token in tokens:
        for expanded in expand_token(token):
            word = _ts_word(expanded)
            if word not in parts:
                parts.append(word)
    return " & ".join(parts)


def _contains(tokens: tuple[str, ...], needle: tuple[str, ...]) -> bool:
    if not needle or len(needle) > len(tokens):
        return False
    width = len(needle)
    return any(tokens[index : index + width] == needle for index in range(len(tokens) - width + 1))


def minimum_similarity(token: str) -> float:
    """Similarity floor for treating a place-name token as a match."""

    return 0.8 if len(token) >= 5 else 0.65


def tokens_covered(tokens: tuple[str, ...], name_tokens: tuple[str, ...]) -> bool:
    """Every query token has a close token in the candidate place name."""

    if not name_tokens or not tokens:
        return False
    for token in tokens:
        best = max(SequenceMatcher(None, token, other).ratio() for other in name_tokens)
        if best < minimum_similarity(token):
            return False
    return True


def _fuzzy_covered(tokens: tuple[str, ...], name_tokens: tuple[str, ...]) -> bool:
    return tokens_covered(tokens, name_tokens)


def _expanded_tokens(tokens: tuple[str, ...]) -> tuple[str, ...]:
    result: list[str] = []
    for token in tokens:
        result.extend(expand_token(token))
    return tuple(result)


def detect_intent(
    tokens: tuple[str, ...],
    *,
    place_matches: tuple[PlaceMatch, ...] = (),
) -> tuple[IntentFilter, ...]:
    """Match category words and unambiguous place names to canonical filters."""

    expanded = _expanded_tokens(tokens)
    found: list[IntentFilter] = []
    consumed: set[int] = set()

    for phrase, (field, value, label) in sorted(
        {**_CATEGORY_PHRASES, **_CAPABILITY_PHRASES}.items(), key=lambda item: -len(item[0])
    ):
        width = len(phrase)
        for index in range(len(expanded) - width + 1):
            indexes = set(range(index, index + width))
            if indexes & consumed:
                continue
            if expanded[index : index + width] == phrase:
                found.append(IntentFilter(field=field, value=value, label=label))
                consumed.update(indexes)
                break

    consumed_tokens = tuple(expanded[index] for index in sorted(consumed))
    places: list[tuple[PlaceMatch, float, float]] = []
    for place in place_matches:
        cleaned = re.sub(r"\([^)]*\)", "", place.name).strip()
        full_tokens = _expanded_tokens(tokenize(cleaned.lower())[0])
        name = re.sub(r"\([^)]*\)", "", normalize_place_name(cleaned))
        name_tokens = _expanded_tokens(tokenize(name)[0])
        # Keep the administrative suffix when the user typed it: "quezon city"
        # must select Quezon City, not the province of Quezon. The stripped
        # name still wins for a bare "manila" against "City of Manila".
        if full_tokens and _contains(expanded, full_tokens):
            name_tokens = full_tokens
        if not name_tokens:
            continue
        # "Hospital" already selected the health-facility category; do not
        # also treat a barangay called "Ospital" as the user's location.
        if consumed_tokens and _fuzzy_covered(consumed_tokens, name_tokens):
            continue
        contiguous = _contains(expanded, name_tokens)
        # The place name must be expressible from the query tokens; extra query
        # words such as "hospital" or "in" are handled by category/connector
        # stripping and must not block a place match.
        covered = _fuzzy_covered(name_tokens, expanded)
        if contiguous or covered:
            # Two similarly named units ("City A1-1" and "City A2-1") can tie
            # on whole-name similarity. Compare their tokens with the full
            # query so the discriminating word decides which one is unique.
            quality = sum(
                max(SequenceMatcher(None, token, other).ratio() for other in name_tokens)
                for token in expanded
            ) / len(expanded)
            places.append((place, place.score + (0.2 if contiguous else 0.0), quality))
    places.sort(key=lambda item: (-item[1], -item[2]))
    if places:
        top_score = places[0][1]
        # Candidates within the score tie window are compared on query-token
        # coverage. "Quezon City" covers both words of "quezon city", while
        # the province "Quezon" covers one; the province's level boost must
        # not turn that into a false match.
        window = [item for item in places if top_score - item[1] < 0.08]
        best = max(window, key=lambda item: (item[2], item[1]))
        best_score, best_quality = best[1], best[2]
        rivals = [item for item in places if item is not best]
        runner_up = rivals[0] if rivals else None
        # Barangays are too narrow to filter on automatically: many share a
        # name with a common surname or landmark, and a false positive can
        # empty the result page. Keep them as removable suggestions.
        unambiguous = best[0].field != "barangay_code" and (
            runner_up is None
            or best_score - runner_up[1] >= 0.08
            or (abs(best_score - runner_up[1]) < 0.08 and best_quality - runner_up[2] >= 0.04)
        )
        level = place_level_label(best[0].field)
        label = f"{level}: {best[0].name}" if not unambiguous else best[0].name
        found.append(
            IntentFilter(
                field=best[0].field,
                value=best[0].code,
                label=label.strip(),
                confidence="applied" if unambiguous else "suggested",
            )
        )
        if not unambiguous:
            for other, _score, _quality in rivals[:2]:
                found.append(
                    IntentFilter(
                        field=other.field,
                        value=other.code,
                        label=other.name,
                        confidence="suggested",
                    )
                )
    return tuple(found)


def detect_source_id(raw: str, tokens: tuple[str, ...]) -> str | None:
    """Detect an agency identifier such as ``SYN-DEPED-0001``."""

    match = _SOURCE_ID_RE.search(normalize_query(raw))
    if match:
        return match.group(0)
    if (
        len(tokens) == 3
        and tokens[0].isalpha()
        and tokens[1].isalpha()
        and tokens[2].isdigit()
        and len(tokens[0]) >= 2
        and len(tokens[1]) >= 2
        and len(tokens[2]) >= 3
    ):
        return "-".join(tokens)
    return None


_CONNECTORS = frozenset({"in", "at", "near", "the", "of", "for", "and", "from", "with", "sa", "ng"})


def parse_query(
    raw: str | None,
    *,
    place_matches: tuple[PlaceMatch, ...] = (),
    strip_intent: bool = True,
    keep_intent_fields: set[str] | frozenset[str] = frozenset(),
) -> ParsedQuery:
    """Parse raw query text into a normalized, intent-aware search plan.

    ``strip_intent`` removes words already expressed as an applied filter. The
    legacy/default search path keeps all words so ``School 01`` stays precise.
    """

    tokens, phrases = tokenize(raw)
    intent = detect_intent(tokens, place_matches=place_matches)
    ignore: set[str] = set(_CONNECTORS) if strip_intent else set()
    for item in intent if strip_intent else ():
        if item.confidence != "applied" or item.field in keep_intent_fields:
            continue
        if item.field == "type":
            for phrase, (_, value, _) in _CATEGORY_PHRASES.items():
                if value == item.value:
                    ignore.update(phrase)
        else:
            ignore.update(tokenize(item.label)[0])
    expanded_ignore = {word for token in ignore for word in expand_token(token)}

    def _close(token: str, candidates: set[str]) -> bool:
        minimum = minimum_similarity(token)
        return any(
            SequenceMatcher(None, token, candidate).ratio() >= minimum for candidate in candidates
        )

    match_tokens = tuple(
        token
        for token in tokens
        if token not in ignore
        and not any(word in expanded_ignore for word in expand_token(token))
        and not _close(token, expanded_ignore)
    )
    match_phrases = tuple(
        phrase for phrase in phrases if all(word in match_tokens for word in phrase)
    )
    terms = tuple(
        dict.fromkeys([*match_tokens, *(word for phrase in match_phrases for word in phrase)])
    )
    return ParsedQuery(
        raw=raw or "",
        normalized=normalize_query(raw),
        tokens=tokens,
        match_tokens=match_tokens,
        phrases=match_phrases,
        tsquery=build_tsquery(match_tokens, match_phrases),
        terms=terms,
        intent=intent,
        source_id=detect_source_id(raw or "", tokens),
        ignored_fields=frozenset(keep_intent_fields),
    )
