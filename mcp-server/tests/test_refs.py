"""The $ref resolver is local, pointer-aware, and fail-soft (ADR-0007)."""
from isc_spec_context.refs import RefResolver
from testsupport import fixture_source


def test_resolves_relative_file_ref():
    r = RefResolver(fixture_source())
    node = r.resolve("../schemas/Widget.yaml", "idn/v3/paths/widgets.yaml")
    assert node is not None and node["required"] == ["name", "kind"]


def test_target_rel_normalizes():
    assert RefResolver.target_rel("../schemas/Widget.yaml", "idn/v3/paths/widgets.yaml") == \
        "idn/v3/schemas/Widget.yaml"


def test_unresolvable_ref_is_fail_soft():
    r = RefResolver(fixture_source())
    assert r.resolve("../schemas/DoesNotExist.yaml", "idn/v3/paths/widgets.yaml") is None
    assert r.resolve("http://example.com/x.yaml", "idn/v3/paths/widgets.yaml") is None


def test_json_pointer_fragment():
    r = RefResolver(fixture_source())
    # Widget.yaml#/properties/name -> {type: string}
    node = r.resolve("../schemas/Widget.yaml#/properties/name", "idn/v3/paths/widgets.yaml")
    assert node == {"type": "string"}
