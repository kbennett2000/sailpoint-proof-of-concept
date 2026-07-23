"""CLI for the pure core (ADR-0007) — no MCP SDK required.

Lets a developer (or a test) exercise the tools and reproduce the vendored spec without a client:

  python -m isc_spec_context fetch-spec                 # re-derive vendored-spec/ from the pinned SHA
  python -m isc_spec_context search "list identities"   # search_operations
  python -m isc_spec_context get startCampaign          # get_operation by id
  python -m isc_spec_context get --method GET --path /v3/accounts
  python -m isc_spec_context scopes createAccessRequest # get_scopes
  python -m isc_spec_context auth-guide                 # get_auth_guide
  python -m isc_spec_context serve                       # start the MCP stdio server (needs `mcp`)
"""
from __future__ import annotations

import argparse
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="isc_spec_context", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("fetch-spec", help="re-derive vendored-spec/ from the pinned SHA")
    p_search = sub.add_parser("search", help="search operations by keyword/intent")
    p_search.add_argument("query")
    p_search.add_argument("--limit", type=int, default=10)
    p_get = sub.add_parser("get", help="get one operation")
    p_get.add_argument("operation_id", nargs="?")
    p_get.add_argument("--method")
    p_get.add_argument("--path")
    p_scopes = sub.add_parser("scopes", help="get required scopes for an operation")
    p_scopes.add_argument("operation")
    sub.add_parser("auth-guide", help="print the end-to-end auth guide")
    sub.add_parser("serve", help="start the MCP stdio server (requires the mcp SDK)")

    args = parser.parse_args(argv)

    if args.cmd == "fetch-spec":
        from .fetch import fetch_and_vendor
        result = fetch_and_vendor()
        print(json.dumps(result, indent=2))
        return 0
    if args.cmd == "serve":
        from .server import main as serve_main
        serve_main()
        return 0

    from .tools import ToolContext
    ctx = ToolContext.load()
    if args.cmd == "search":
        out = ctx.search_operations(args.query, limit=args.limit)
    elif args.cmd == "get":
        out = ctx.get_operation(operation_id=args.operation_id, method=args.method, path=args.path)
    elif args.cmd == "scopes":
        out = ctx.get_scopes(args.operation)
    elif args.cmd == "auth-guide":
        out = ctx.get_auth_guide()
    else:  # pragma: no cover
        parser.error(f"unknown command {args.cmd}")
        return 2
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
