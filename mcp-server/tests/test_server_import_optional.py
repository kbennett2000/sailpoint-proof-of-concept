"""The core works without the MCP SDK; only the transport needs it (ADR-0007)."""
import builtins

import pytest


def test_core_imports_without_mcp():
    # importing the tools/CLI must not require `mcp`
    import isc_spec_context.tools  # noqa: F401
    import isc_spec_context.__main__  # noqa: F401
    import isc_spec_context.server  # importing the module is fine; only build_mcp() needs the SDK


def test_build_mcp_raises_clear_message_when_sdk_absent(monkeypatch):
    import isc_spec_context.server as server

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name.startswith("mcp"):
            raise ImportError("No module named 'mcp'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(SystemExit, match="MCP SDK is not installed"):
        server.build_mcp(context=object())
