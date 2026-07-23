"""The four tools return compact, traceable structured dicts (ADR-0007)."""
from testsupport import fixture_context


def test_search_returns_spec_refs_and_curated_matches():
    ctx = fixture_context()
    out = ctx.search_operations("widget")
    assert out["count"] >= 1
    assert all("spec_ref" in r and r["spec_ref"]["url"].startswith("https://") for r in out["results"])
    # a keyword unrelated to curated gaps yields no curated matches
    assert out["curated_matches"] == []


def test_search_surfaces_curated_auth_gap():
    ctx = fixture_context()
    out = ctx.search_operations("how do I authenticate and get a token")
    ids = {c["id"] for c in out["curated_matches"]}
    assert "oauth-token-grant" in ids
    assert all(c["citation"]["url"].startswith("https://") for c in out["curated_matches"])


def test_get_operation_full_detail_and_spec_ref():
    op = fixture_context().get_operation("createWidget")
    assert op["method"] == "POST" and op["path"] == "/v3/widgets"
    assert op["canonical_version"]["canonical"] == "v3"
    assert op["experimental_header"] is None
    assert set(op["request_body"]["required_fields"]) == {"name", "kind"}
    assert op["spec_ref"]["file"] == "idn/v3/paths/widgets.yaml"
    assert op["spec_ref"]["sha"] == fixture_context().pin.spec_sha


def test_get_operation_beta_sets_experimental_header():
    op = fixture_context().get_operation("createGadget")
    assert op["api_version"] == "beta"
    assert op["experimental_header"] == "X-SailPoint-Experimental: true"
    assert op["canonical_version"]["experimental_required"] is True


def test_get_operation_by_method_path():
    op = fixture_context().get_operation(method="GET", path="/v3/widgets/{id}")
    assert op["operation_id"] == "getWidget"


def test_get_operation_not_found_is_structured():
    out = fixture_context().get_operation("noSuchOp")
    assert out["error"] == "not_found"
    assert "search_operations" in out["note"]


def test_oauth_token_is_curated_never_fabricated_spec_ref():
    out = fixture_context().get_operation(path="/oauth/token")
    assert out["source"] == "curated"
    assert "spec_ref" not in out
    assert out["citation"]["url"].startswith("https://")
    assert out["see"] == "get_auth_guide"


def test_get_scopes_any_of_and_entries():
    out = fixture_context().get_scopes("listWidgets")
    assert out["acceptable"] == ["acme:widgets:manage", "acme:widgets:read"]
    assert out["scopes"]["any_of"] == [["acme:widgets:manage", "acme:widgets:read"]]
    assert all(e["spec_ref"]["url"].startswith("https://") for e in out["entries"])


def test_get_scopes_accepts_method_path_string():
    out = fixture_context().get_scopes("GET /v3/widgets/{id}")
    assert out["operation_id"] == "getWidget"
    assert out["acceptable"] == ["acme:widgets:read"]


def test_get_auth_guide_blends_spec_and_curated():
    guide = fixture_context().get_auth_guide()
    # token grant is curated + cited
    assert guide["token_endpoint"]["source"] == "curated"
    assert "query string" in guide["token_endpoint"]["security_note"].lower()
    assert guide["facts"]["pat_cap"] == 10
    # every step is tagged spec or curated
    for step in guide["steps"]:
        assert step["source"] in {"spec", "curated"}
        if step["source"] == "curated":
            assert step["citation"]["url"].startswith("https://")
