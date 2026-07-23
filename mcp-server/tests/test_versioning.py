"""Canonical-version policy encodes ADR-0002 (v3 canon; beta needs the experimental header)."""
from isc_spec_context.versioning import canonical_block


def test_v3_is_canonical_no_experimental_header():
    b = canonical_block("v3")
    assert b["canonical"] == "v3"
    assert b["experimental_required"] is False
    assert b["experimental_header"] is None
    assert "/<service>/v1/" in b["migration_note"]


def test_beta_requires_experimental_header():
    b = canonical_block("beta")
    assert b["experimental_required"] is True
    assert b["experimental_header"] == "X-SailPoint-Experimental: true"


def test_deprecation_facts_present():
    b = canonical_block("v3")
    assert "v3" in b["deprecation"]["deprecated_versions"]
    assert b["deprecation"]["successor_scheme"].startswith("/<service>/v1/")
