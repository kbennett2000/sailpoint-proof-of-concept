# ISC spec-context MCP server

A **read-only** MCP server that serves SailPoint Identity Security Cloud (ISC) API knowledge —
operations, scopes, the canonical API version, and the auth flow — as compact structured context for
AI coding tools. It is the "fix" the eval measures: where a cold model guesses scopes, invents
endpoints, and picks the wrong API version, this server *tells* it, from SailPoint's own spec.

> **What this deliberately is NOT:** it does **not** touch a tenant, hold credentials, or make any
> live API call. It serves knowledge *about* the API, never actions *against* it. For an
> identity-security audience that advisory-by-design posture is the point — the context layer can
> never take an action or leak a secret. Design rationale: [ADR-0007](../docs/adr/adr-0007-mcp-server-design.md).

## Layout

```
mcp-server/
  isc_spec_context/       # the package
    pin.py                # the spec pin (reads eval/specs.yaml — the shared SHA)
    spec_source.py        # reads the vendored tree; enforces the pin
    refs.py               # light, fail-soft local $ref resolver
    spec_index.py         # parse roots + path files -> in-memory Operation index
    versioning.py         # canonical-version policy (ADR-0002)
    curated.py            # the labeled curated layer (the /oauth/token grant, etc.) — every entry cited
    tools.py              # the four tools (pure; no MCP dependency)
    server.py             # FastMCP stdio wrapper — the ONLY file importing the SDK
    __main__.py           # CLI: fetch-spec | search | get | scopes | auth-guide | serve
  vendored-spec/          # SailPoint's MIT-licensed spec, byte-for-byte at the pinned SHA
    LICENSE  PROVENANCE.md  .spec-sha
  tests/                  # unit + ground-truth consistency + independence guard
```

## Run it

No build step. The tools need only the standard library + `PyYAML`:

```bash
python -m isc_spec_context search "activate a certification campaign"
python -m isc_spec_context get startCampaign
python -m isc_spec_context scopes searchPost
python -m isc_spec_context auth-guide
```

Run the actual MCP stdio server (this step needs the `mcp` SDK). The portable way — no committed
venv, `uv` resolves the deps per spawn:

```bash
uv run --with mcp --with PyYAML --directory mcp-server python -m isc_spec_context.server
```

Wire it into a client (Claude Code, Claude Desktop, any MCP client) as a stdio server. The repo ships
a ready **`.mcp.json`** at the root that does exactly this — the server is named `sailpoint`, so its
tools appear as `mcp__sailpoint__<tool>`:

```json
{
  "mcpServers": {
    "sailpoint": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "--with", "mcp", "--with", "PyYAML",
               "--directory", "mcp-server", "python", "-m", "isc_spec_context.server"]
    }
  }
}
```

> **⚠️ Working-directory requirement.** The `--directory mcp-server` above is **relative**, so the
> client must be launched **from the repo root** — otherwise the path points nowhere and the server
> **fails to start silently** (it shows as `status: failed` in the CLI's init event and no tools load,
> which looks identical to a model that just chose not to consult). If you launch your client from
> anywhere else, use an **absolute** `--directory` (e.g. `/path/to/repo/mcp-server`). The eval's
> cycle-7 sterile runs generate exactly such an absolute-path config for this reason (ADR-0009).

For Claude Code specifically:

```bash
claude mcp add sailpoint -- uv run --with mcp --with PyYAML --directory mcp-server python -m isc_spec_context.server
# or point at the committed config:  claude --mcp-config .mcp.json --strict-mcp-config ...
```

This is verified working end-to-end: in cycle 6 the eval harness drove `claude -p` with
`--mcp-config .mcp.json --strict-mcp-config --allowedTools "mcp__sailpoint__*"` and the model called
the tools live (ADR-0008).

## The four tools

| tool | returns |
|------|---------|
| `search_operations(query)` | candidate operations (method, path, version, summary, `spec_ref`) + curated matches |
| `get_operation(id \| method+path)` | full detail: canonical version + migration note, params, body fields, scopes, `spec_ref` |
| `get_scopes(operation)` | required scopes as **any-of** alternatives + a flat `acceptable` union, each cited |
| `get_auth_guide()` | end-to-end token flow (PAT → client-credentials POST **body, not query** → bearer); every claim cited |

## Traceability guarantee

Every response is traceable. A spec-derived fact carries a **`spec_ref`** — `file` + `operationId` +
the **remote GitHub blob URL at the pinned SHA** (`sailpoint-oss/api-specs` @ `545c4ade…`). A curated
fact carries **`source: "curated"`** + a citation URL to the official doc page. No payload is untagged.
The evidence a skeptic follows is always the remote spec at the pinned commit — the local
`vendored-spec/` copy is just a runtime-read convenience.

## Curated-layer policy

The OpenAPI spec omits things every developer needs — above all the `/oauth/token` client-credentials
grant, which exists only in prose docs. The server carries a small **explicitly-labeled** supplement
for exactly these gaps (the token grant, the 10-PAT cap, the rate limit, the experimental header).
Every curated entry is flagged and cited, and a test fails if any entry lacks a citation URL. Curation
is editorial judgment over raw spec; the labels keep it auditable.

## Spec provenance & the pin

`vendored-spec/` is SailPoint's own spec, **byte-for-byte at the pinned SHA**, redistributed under its
**MIT License** (committed alongside, with `PROVENANCE.md`). The server refuses to load if the vendored
SHA doesn't match `eval/specs.yaml`. Reproduce the tree from the pin and diff to confirm it's unmodified:

```bash
python -m isc_spec_context fetch-spec     # re-derives vendored-spec/ from the pinned SHA (network)
```

The server indexes exactly the path files present in `vendored-spec/`, so the same code scales to the
full ISC surface by vendoring (or fetching) more path files — no code change.

## Tests

```bash
python -m pytest mcp-server/
```

Runs offline (no network, no SDK). Includes a **ground-truth consistency test**: for each of the 11
eval tasks it drives the server the way a model would (search → get_operation → get_scopes) and asserts
the answers agree with `eval/tasks/` ground truth, using the eval scorer's own normalization. The
implementation never reads `eval/tasks/` (a guard test enforces that); only the test does. See
[ADR-0007](../docs/adr/adr-0007-mcp-server-design.md).
