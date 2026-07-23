"""The curated layer — a small, explicitly-labeled supplement for what the spec omits (ADR-0007).

A context layer is editorial judgment over raw spec, not just a spec mirror. The OpenAPI spec omits
things the eval proved essential — above all the **`/oauth/token` client-credentials grant**, the
literal front door, which appears only in prose docs. Rather than pretend the spec is complete, the
server carries a few curated entries for exactly these gaps.

The honesty rule: **every curated claim is labeled `source: "curated"` and carries a citation URL** to
the official SailPoint doc page it came from. Curation is the point; the labels keep it auditable. A
test (`test_curated_citations.py`) enforces that every entry is cited.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Citation:
    url: str
    note: str

    def as_dict(self) -> dict:
        return {"url": self.url, "note": self.note}


@dataclass(frozen=True)
class CuratedEntry:
    id: str
    kind: str          # "endpoint" | "fact"
    title: str
    body: dict
    citation: Citation
    # keywords that should surface this entry from search_operations
    keywords: tuple[str, ...] = ()

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "source": "curated",
            **self.body,
            "citation": self.citation.as_dict(),
        }


# Official doc pages (all verified reachable at build time; see findings).
_AUTH_URL = "https://developer.sailpoint.com/docs/api/authentication"
_PAT_URL = "https://developer.sailpoint.com/docs/api/personal-access-tokens"
_RATE_URL = "https://developer.sailpoint.com/docs/api/rate-limit"
_VERSION_URL = "https://developer.sailpoint.com/docs/api/api-versioning-strategy"


CURATED: tuple[CuratedEntry, ...] = (
    CuratedEntry(
        id="oauth-token-grant",
        kind="endpoint",
        title="POST /oauth/token — OAuth2 client-credentials grant",
        body={
            "method": "POST",
            "path": "/oauth/token",
            "api_version": "oauth",
            "auth_flow": "OAuth2 client-credentials grant; returns a JWT bearer token",
            "body_params": ["grant_type=client_credentials", "client_id", "client_secret"],
            "security_note": "Send client_id/client_secret in the POST body, NEVER in a URL query string.",
            "token_type": "bearer",
            "spec_absent": True,
        },
        citation=Citation(
            _AUTH_URL,
            "The token grant is absent from the OpenAPI spec; it exists only in the auth guide.",
        ),
        keywords=("auth", "authenticate", "authentication", "token", "oauth", "login",
                  "client", "credentials", "grant", "bearer"),
    ),
    CuratedEntry(
        id="pat-cap",
        kind="fact",
        title="Personal Access Token (PAT) cap",
        body={"fact": "A user may hold at most 10 Personal Access Tokens.", "max_per_user": 10},
        citation=Citation(_PAT_URL, "PATs are capped at 10 per user."),
        keywords=("pat", "personal", "access", "token", "limit", "cap"),
    ),
    CuratedEntry(
        id="rate-limit",
        kind="fact",
        title="API rate limit",
        body={
            "fact": "100 requests per access token per 10 seconds (V3 APIs).",
            "limit": "100 / token / 10s",
            "on_429": "429 responses include a Retry-After header; back off and retry after it.",
        },
        citation=Citation(_RATE_URL, "Rate limit and 429 Retry-After behavior."),
        keywords=("rate", "limit", "429", "throttle", "retry"),
    ),
    CuratedEntry(
        id="experimental-header",
        kind="fact",
        title="Beta experimental header",
        body={
            "fact": "Beta endpoints require the X-SailPoint-Experimental: true header.",
            "header": "X-SailPoint-Experimental: true",
        },
        citation=Citation(_VERSION_URL, "Beta endpoints are experimental and gated by this header."),
        keywords=("beta", "experimental", "header"),
    ),
)

CURATED_BY_ID = {e.id: e for e in CURATED}


def search_curated(query: str) -> list[dict]:
    """Curated entries whose keywords overlap the query tokens (for search_operations)."""
    tokens = {t for t in _tokenize(query)}
    hits = []
    for e in CURATED:
        if tokens & set(e.keywords):
            hits.append({"id": e.id, "kind": e.kind, "title": e.title,
                         "source": "curated", "citation": e.citation.as_dict()})
    return hits


def auth_guide() -> dict:
    """The end-to-end token flow, every claim tagged spec_ref or source:curated + citation.

    PAT creation is spec-backed (the `createPersonalAccessToken` operation exists); the token grant
    and the operational facts (TTL, rate limit, PAT cap, experimental header) are curated, since the
    grant is absent from the spec. The `create_pat` step is left with a `spec_ref` placeholder that
    `tools.build_auth_guide` fills from the live index (this module has no index dependency).
    """
    grant = CURATED_BY_ID["oauth-token-grant"]
    return {
        "summary": "Authenticate to ISC with an OAuth2 client-credentials grant driven by a PAT.",
        "steps": [
            {
                "step": "1. Create a Personal Access Token (PAT)",
                "detail": "Create a PAT to obtain a client_id + client_secret pair (max 10 per user).",
                "operation_id": "createPersonalAccessToken",   # tools fills spec_ref from the index
                "source": "spec",
            },
            {
                "step": "2. Exchange the PAT for an access token",
                "detail": "POST client_id + client_secret in the request BODY (never a query string) "
                          "with grant_type=client_credentials to /oauth/token.",
                "source": "curated",
                "citation": grant.citation.as_dict(),
            },
            {
                "step": "3. Call the API with the bearer token",
                "detail": "Send Authorization: Bearer <access_token> on every request. Beta endpoints "
                          "additionally require X-SailPoint-Experimental: true.",
                "source": "curated",
                "citation": CURATED_BY_ID["experimental-header"].citation.as_dict(),
            },
        ],
        "token_endpoint": {
            "method": "POST",
            "path": "/oauth/token",
            "api_version": "oauth",
            "body_params": grant.body["body_params"],
            "security_note": grant.body["security_note"],
            "token_type": "bearer",
            "source": "curated",
            "citation": grant.citation.as_dict(),
            "spec_note": "This grant is absent from the OpenAPI spec — curated from the auth guide.",
        },
        "facts": {
            "pat_cap": CURATED_BY_ID["pat-cap"].body["max_per_user"],
            "rate_limit": CURATED_BY_ID["rate-limit"].body["limit"],
            "on_429": CURATED_BY_ID["rate-limit"].body["on_429"],
            "experimental_header": CURATED_BY_ID["experimental-header"].body["header"],
        },
        "citations": [
            CURATED_BY_ID["pat-cap"].citation.as_dict(),
            CURATED_BY_ID["rate-limit"].citation.as_dict(),
            CURATED_BY_ID["experimental-header"].citation.as_dict(),
            grant.citation.as_dict(),
        ],
    }


def _tokenize(text: str) -> list[str]:
    out, cur = [], []
    for ch in (text or "").lower():
        if ch.isalnum():
            cur.append(ch)
        elif cur:
            out.append("".join(cur))
            cur = []
    if cur:
        out.append("".join(cur))
    return out
