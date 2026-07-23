"""Re-vendoring from the pin: closure + write + marker, network mocked (ADR-0007)."""
import io
import tarfile

from isc_spec_context import fetch
from isc_spec_context.pin import Pin

PIN = Pin("acme/api-specs", "cafef00d", "https://x/blob/cafef00d/")

# A tiny synthetic file set: one seed path file that $refs a schema, plus an unrelated file.
FILES = {
    "idn/sailpoint-api.v3.yaml": b"paths:\n  /accounts:\n    $ref: './v3/paths/accounts.yaml'\n",
    "idn/sailpoint-api.beta.yaml": b"paths: {}\n",
    "idn/v3/paths/accounts.yaml": b"get:\n  operationId: listAccounts\n  requestBody:\n    "
                                  b"content:\n      application/json:\n        schema:\n          "
                                  b"$ref: '../schemas/Account.yaml'\n",
    "idn/v3/schemas/Account.yaml": b"type: object\nrequired: [id]\n",
    "idn/v3/paths/unrelated.yaml": b"get:\n  operationId: nope\n",
    "LICENSE": b"MIT License\n",
}


def test_closure_follows_refs_from_seed(monkeypatch):
    monkeypatch.setattr(fetch, "SEED_PATH_FILES", ["idn/v3/paths/accounts.yaml"])
    closure = fetch._closure(FILES, list(fetch.SEED_PATH_FILES))
    assert "idn/v3/paths/accounts.yaml" in closure
    assert "idn/v3/schemas/Account.yaml" in closure     # followed the $ref
    assert "idn/sailpoint-api.v3.yaml" in closure         # roots always included
    assert "idn/v3/paths/unrelated.yaml" not in closure   # not reachable from the seed


def test_fetch_and_vendor_writes_tree_license_and_marker(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "SEED_PATH_FILES", ["idn/v3/paths/accounts.yaml"])
    result = fetch.fetch_and_vendor(pin=PIN, dest=tmp_path, files=FILES)
    assert (tmp_path / "idn/v3/paths/accounts.yaml").is_file()
    assert (tmp_path / "idn/v3/schemas/Account.yaml").is_file()
    assert (tmp_path / "LICENSE").read_bytes() == b"MIT License\n"
    assert (tmp_path / ".spec-sha").read_text().strip() == "cafef00d"
    assert result["files_written"] >= 3


def test_download_parses_tarball(monkeypatch):
    # build a minimal gzipped tar and mock urlopen to return it
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = b"hello: world\n"
        info = tarfile.TarInfo(name="api-specs-cafef00d/idn/v3/paths/x.yaml")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    raw = buf.getvalue()

    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return raw

    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda req, timeout=0: FakeResp())
    files = fetch._download(PIN, timeout=1)
    assert files["idn/v3/paths/x.yaml"] == b"hello: world\n"
