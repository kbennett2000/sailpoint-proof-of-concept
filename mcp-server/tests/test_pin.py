"""The pin loads from eval/specs.yaml and builds remote blob URLs (ADR-0007)."""
from isc_spec_context.pin import load_pin


def test_pin_loads_from_specs_yaml():
    pin = load_pin()
    assert pin.spec_repo == "sailpoint-oss/api-specs"
    assert pin.spec_sha == "545c4ade45715883f345d4f1021d3f28ada9ba64"
    assert pin.base_url.rstrip("/").endswith(pin.spec_sha)


def test_blob_url_is_remote_by_sha():
    pin = load_pin()
    url = pin.blob_url("idn/v3/paths/accounts.yaml")
    assert url == (
        "https://github.com/sailpoint-oss/api-specs/blob/"
        "545c4ade45715883f345d4f1021d3f28ada9ba64/idn/v3/paths/accounts.yaml"
    )
