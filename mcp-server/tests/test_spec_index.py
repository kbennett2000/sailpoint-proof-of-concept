"""Index building over the synthetic fixture spec (ADR-0007)."""
from isc_spec_context.spec_index import normalize_path
from testsupport import fixture_index


def test_indexes_present_paths_and_skips_missing():
    idx = fixture_index()
    ids = {op.operation_id for op in idx.operations}
    # widgets(get+post), widget(get), widgets-bulk(post), gadgets(post beta) = 5
    assert ids == {"listWidgets", "createWidget", "getWidget", "createWidgetsBulk", "createGadget"}
    # /not-vendored -> missing.yaml is skipped, not an error


def test_version_prefix_from_root():
    idx = fixture_index()
    assert idx.get("createWidget").path == "/v3/widgets"
    assert idx.get("createGadget").path == "/beta/gadgets"
    assert idx.get("createGadget").api_version == "beta"


def test_scopes_any_of_dedup_and_union():
    idx = fixture_index()
    op = idx.get("listWidgets")
    # userAuth + appAuth carry identical scopes -> one AND-group, not two
    assert op.scopes_any_of == (("acme:widgets:manage", "acme:widgets:read"),)
    assert op.acceptable_scopes == ("acme:widgets:manage", "acme:widgets:read")


def test_user_levels_extracted():
    assert fixture_index().get("createWidget").user_levels == ("ORG_ADMIN",)


def test_ref_param_resolved():
    op = fixture_index().get("listWidgets")
    limit = [p for p in op.parameters if p.name == "limit"]
    assert limit and limit[0].location == "query" and limit[0].type == "integer"
    assert limit[0].resolved is True


def test_body_required_from_schema_ref():
    op = fixture_index().get("createWidget")
    assert set(op.body_required) == {"name", "kind"}
    assert op.body_resolved is True


def test_body_required_allof_merge():
    op = fixture_index().get("createWidgetsBulk")
    assert set(op.body_required) == {"name", "kind", "batchId"}
    assert op.body_resolved is True


def test_lookup_by_method_and_path_normalized():
    idx = fixture_index()
    assert idx.find("GET", "/v3/widgets/{anything}").operation_id == "getWidget"
    assert idx.find("get", "widgets/{id}").operation_id == "getWidget"  # version-agnostic


def test_normalize_path_matches_scorer_shape():
    assert normalize_path("/v3/widgets/{id}") == ("widgets", "{}")
    assert normalize_path("/beta/gadgets") == ("gadgets",)


def test_search_finds_by_intent():
    idx = fixture_index()
    hits = [op.operation_id for op, _ in idx.search("create a widget")]
    assert "createWidget" in hits
