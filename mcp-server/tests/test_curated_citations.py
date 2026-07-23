"""Every curated claim is labeled and cited (ADR-0007 honesty rule)."""
import re

from isc_spec_context import curated
from testsupport import fixture_context

_URL = re.compile(r"^https?://")


def test_every_registry_entry_has_citation():
    assert curated.CURATED
    for e in curated.CURATED:
        assert _URL.match(e.citation.url), f"{e.id} has no citation URL"
        assert e.citation.note.strip(), f"{e.id} has no citation note"


def test_auth_guide_curated_items_all_cited():
    guide = fixture_context().get_auth_guide()
    for step in guide["steps"]:
        if step.get("source") == "curated":
            assert _URL.match(step["citation"]["url"])
    assert _URL.match(guide["token_endpoint"]["citation"]["url"])
    assert guide["citations"] and all(_URL.match(c["url"]) for c in guide["citations"])


def test_curated_search_hits_are_cited():
    for hit in curated.search_curated("token rate limit beta experimental pat"):
        assert _URL.match(hit["citation"]["url"])
