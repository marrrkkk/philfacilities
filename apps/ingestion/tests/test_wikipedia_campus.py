"""Wikipedia campus adapter and acquisition tests without a database."""

from __future__ import annotations

import json
from datetime import date

from philfacilities_ingest.acquisition.acquisition import FetchResult
from philfacilities_ingest.contracts import ReleaseSpec
from philfacilities_ingest.sources.adapters.wikipedia_campus import (
    CAMPUS_SEEDS,
    WikipediaCampusAdapter,
    fetch_wikipedia_campus_pages,
)


def _spec(content: bytes) -> ReleaseSpec:
    return ReleaseSpec(
        agency_code="wikipedia",
        agency_name="Wikipedia",
        dataset_slug="wikipedia-philippine-campuses",
        dataset_name="Wikipedia Philippine campus articles (curated)",
        release_label="SYNTHETIC-WIKIPEDIA-CAMPUS",
        filename="wikipedia-campus.json",
        content=content,
        redistribution_status="approved_attribution",
        access_method="fixture",
        is_synthetic=True,
    )


def _artifact(*, child_crosswalk: dict[str, str] | None = None, campus_key: str = "ust") -> bytes:
    payload = {
        "api_url": "https://en.wikipedia.org/w/api.php",
        "retrieved_at": "2026-11-26T00:00:00+00:00",
        "license": "CC BY-SA 4.0",
        "campuses": [
            {
                "key": campus_key,
                "parent": {
                    "title": "Synthetic University",
                    "page_title": "Synthetic University",
                    "pageid": 100,
                    "status": "ok",
                    "url": "https://en.wikipedia.org/wiki/Synthetic_University",
                    "latitude": 14.16505,
                    "longitude": 121.24154167,
                    "crosswalk": {
                        "agency_code": "ched",
                        "source_entity_id": (
                            "CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0"
                        ),
                    },
                },
                "children": [
                    {
                        "title": "Synthetic College",
                        "page_title": "Synthetic College",
                        "pageid": 101,
                        "status": "ok",
                        "url": "https://en.wikipedia.org/wiki/Synthetic_College",
                        "latitude": 14.166,
                        "longitude": 121.242,
                        "crosswalk": child_crosswalk,
                    }
                ],
            }
        ],
    }
    return json.dumps(payload).encode("utf-8")


def test_wikipedia_campus_normalizes_parent_and_child_without_edges() -> None:
    adapter = WikipediaCampusAdapter(_spec(_artifact()))
    parsed = adapter.parse(_spec(_artifact()))

    assert len(parsed.rows) == 2
    assert adapter.validate(parsed).issues == []

    candidates = adapter.normalize(parsed)
    assert len(candidates) == 2
    parent, child = candidates

    assert parent.source_entity_id == "wikipedia:en:100"
    assert parent.enrichment_only is True
    assert parent.link_only is True
    assert parent.link_refs[0].agency_code == "ched"
    assert parent.location.precision == "map_geocoded"
    assert parent.location.method == "wikipedia_page_coordinate"

    assert child.source_entity_id == "wikipedia:en:101"
    assert child.facility_kind == "facility_unit"
    assert child.enrichment_only is True
    assert child.link_only is False
    assert child.parent is None, "the reviewed campus manifest owns every PARENT_OF edge"


def test_uplb_code_seed_stops_writing_parent_edges() -> None:
    adapter = WikipediaCampusAdapter(_spec(_artifact(campus_key="uplb")))
    parsed = adapter.parse(_spec(_artifact(campus_key="uplb")))
    assert adapter.validate(parsed).issues == []

    parent, child = adapter.normalize(parsed)
    assert parent.link_only is True
    assert parent.enrichment_only is True
    assert child.link_only is False
    assert child.parent is None, "the reviewed campus manifest owns UPLB's PARENT_OF edges"


def test_ust_code_seed_stops_writing_parent_edges() -> None:
    adapter = WikipediaCampusAdapter(_spec(_artifact(campus_key="ust")))
    parsed = adapter.parse(_spec(_artifact(campus_key="ust")))
    assert adapter.validate(parsed).issues == []

    parent, child = adapter.normalize(parsed)
    assert parent.link_only is True
    assert parent.enrichment_only is True
    assert child.parent is None, "the reviewed UST manifest owns its PARENT_OF edges"


def test_wikipedia_campus_crosswalked_child_never_creates_a_duplicate() -> None:
    crosswalk = {"agency_code": "osm", "source_entity_id": "osm:node/2545181890"}
    adapter = WikipediaCampusAdapter(_spec(_artifact(child_crosswalk=crosswalk)))
    parsed = adapter.parse(_spec(_artifact(child_crosswalk=crosswalk)))
    assert adapter.validate(parsed).issues == []

    child = adapter.normalize(parsed)[1]
    assert child.link_only is True
    assert child.link_refs[0].agency_code == "osm"
    assert child.link_refs[0].source_entity_id == "osm:node/2545181890"


def test_wikipedia_campus_validation_rejects_an_orphan_child() -> None:
    adapter = WikipediaCampusAdapter(_spec(_artifact()))
    parsed = adapter.parse(_spec(_artifact()))
    parsed.rows[1].normalized_payload["parent_key"] = "wikipedia:en:999"

    result = adapter.validate(parsed)
    assert [issue.code for issue in result.issues] == ["missing_parent_page"]
    assert result.rejected_rows == 1


def test_wikipedia_campus_validation_rejects_an_unmapped_new_child() -> None:
    payload = json.loads(_artifact())
    payload["campuses"][0]["children"][0]["latitude"] = None
    payload["campuses"][0]["children"][0]["longitude"] = None
    adapter = WikipediaCampusAdapter(_spec(json.dumps(payload).encode("utf-8")))
    parsed = adapter.parse(_spec(json.dumps(payload).encode("utf-8")))

    result = adapter.validate(parsed)
    assert [issue.code for issue in result.issues] == ["child_without_location"]
    assert result.rejected_rows == 1


class _FakeAcquirer:
    def __init__(self, pages: list[dict[str, object]]) -> None:
        self.pages = pages
        self.urls: list[str] = []

    def fetch(self, url: str, **_kwargs: object) -> FetchResult:
        self.urls.append(url)
        return FetchResult(
            url=url,
            final_url=url,
            status_code=200,
            content=json.dumps({"batchcomplete": True, "query": {"pages": self.pages}}).encode(
                "utf-8"
            ),
        )


def test_wikipedia_campus_acquisition_preserves_page_identity_and_revision() -> None:
    pages = []
    for index, seed in enumerate(CAMPUS_SEEDS, start=1):
        for offset, title in enumerate(
            (seed.parent_title, *(child.title for child in seed.children)), start=1
        ):
            pages.append(
                {
                    "pageid": index * 1000 + offset,
                    "title": title,
                    "extract": f"Intro for {title}",
                    "coordinates": [{"lat": 14.1, "lon": 121.2}],
                    "pageprops": {"wikibase_item": "Q1"},
                    "revisions": [{"revid": 12345, "timestamp": "2026-11-01T00:00:00Z"}],
                }
            )
    acquirer = _FakeAcquirer(pages)

    content, metadata = fetch_wikipedia_campus_pages(acquirer)  # type: ignore[arg-type]

    artifact = json.loads(content)
    assert metadata["campuses"] == len(CAMPUS_SEEDS)
    assert metadata["pages_found"] == len(pages)
    assert metadata["pages_missing"] == 0
    assert artifact["license"] == "CC BY-SA 4.0"
    assert artifact["campuses"][0]["parent"]["revision_id"] == 12345
    assert artifact["campuses"][0]["parent"]["pageid"] is not None
    assert len(acquirer.urls) == 3
    assert "University+of+the+Philippines+Los+Ba%C3%B1os" in acquirer.urls[0]


def test_wikipedia_campus_adapter_requires_a_release_date_free_fixture() -> None:
    # ReleaseSpec has no date requirement, but keeping this explicit documents
    # that the adapter is deterministic for a preserved artifact.
    adapter = WikipediaCampusAdapter(_spec(_artifact()))
    parsed = adapter.parse(_spec(_artifact()))
    assert parsed.parser_version == "wikipedia-campus-1.0.0"
    assert parsed.schema_version == "wikipedia-campus-json-v1"
    assert date(2026, 11, 26).isoformat() in json.loads(_artifact())["retrieved_at"]
