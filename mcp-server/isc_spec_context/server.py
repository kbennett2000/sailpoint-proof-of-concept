"""FastMCP transport wrapper (ADR-0007) — the ONLY module that imports the MCP SDK.

Everything the tools do lives in the pure core (`tools.py` and friends), which needs only the stdlib
+ PyYAML. This file is a thin adapter: it loads one `ToolContext` and registers the four core
functions as MCP tools over stdio. If the `mcp` SDK is not installed, importing the core, warming the
cache, and the whole test suite still work; only `main()` fails, with a clear install message.

Run:  python -m isc_spec_context.server        (stdio; requires `pip install mcp`)
"""
from __future__ import annotations

from .tools import ToolContext


def build_mcp(context: ToolContext | None = None):
    """Construct the FastMCP server with the four tools registered. Imports the SDK lazily."""
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError as exc:  # pragma: no cover - exercised only where the SDK is absent
        raise SystemExit(
            "The MCP SDK is not installed. Install it with `pip install -r mcp-server/requirements.txt` "
            "(package `mcp`). The pure tools still run via `python -m isc_spec_context <command>`."
        ) from exc

    ctx = context or ToolContext.load()
    mcp = FastMCP("sailpoint-isc-spec-context")

    @mcp.tool()
    def search_operations(query: str, limit: int = 20) -> dict:
        """Find ISC API operations by keyword/intent. Returns spec-derived candidates (each with a
        spec_ref) plus curated_matches for gaps the spec omits (e.g. the /oauth/token grant)."""
        return ctx.search_operations(query, limit=limit)

    @mcp.tool()
    def get_operation(operation_id: str | None = None,
                      method: str | None = None, path: str | None = None) -> dict:
        """Full detail for one operation: method, path, canonical version + migration note, required
        parameters, scopes, and a spec_ref. Look up by operation_id, or by method + path."""
        return ctx.get_operation(operation_id=operation_id, method=method, path=path)

    @mcp.tool()
    def get_scopes(operation: str) -> dict:
        """The required OAuth scopes for an operation, as any-of alternatives, with a spec_ref.
        Accepts an operationId or a "METHOD /path" string."""
        return ctx.get_scopes(operation)

    @mcp.tool()
    def get_auth_guide() -> dict:
        """The end-to-end ISC auth flow: create a PAT, exchange client credentials at /oauth/token
        (body, never query string) for a bearer token, rate limits, PAT cap. Every claim is cited."""
        return ctx.get_auth_guide()

    return mcp


def main() -> None:
    build_mcp().run()


if __name__ == "__main__":
    main()
