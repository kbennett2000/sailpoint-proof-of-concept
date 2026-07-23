"""Canonical-version policy (ADR-0002), stated explicitly so the model never has to guess.

The eval's single worst *docs* regression was version: SailPoint's own docs steer a model to the
newer per-service scheme (`/search/v1`) while the pinned canonical surface is v3, and the model's
version accuracy cratered (−18). This module encodes the policy the server states on every
operation, turning "guess the era" into "the server told me which era is canon."

Policy (ADR-0002): **v3 is canonical for every GA-covered capability; beta is used only where beta
alone covers the capability** (event triggers; account-aggregation), and beta additionally requires
the `X-SailPoint-Experimental: true` header. v3/beta/yearly are all on SailPoint's deprecation path
toward per-service semantic versioning (`/<service>/v1/`), supported ~until Q2 2028 (EOL ~Q1 2029);
that migration is deferred future work, so v3/beta remain the pinned canonical surface here.
"""
from __future__ import annotations

EXPERIMENTAL_HEADER = "X-SailPoint-Experimental: true"

# Deprecation facts, per SailPoint's API Versioning Strategy (cited in the curated layer).
DEPRECATION = {
    "deprecated_versions": ["v3", "beta", "v2024", "v2025", "v2026"],
    "successor_scheme": "/<service>/v1/  (per-service semantic versioning)",
    "supported_until": "~Q2 2028",
    "eol": "~Q1 2029",
}

_MIGRATION_NOTE = (
    "v3 is the pinned canonical surface for this context layer. SailPoint is migrating to per-service "
    "semantic versioning (/<service>/v1/); v3/beta are deprecated-but-supported until ~Q2 2028. Do not "
    "emit the per-service path for this capability yet — the canonical answer here is the version below."
)


def canonical_block(api_version: str) -> dict:
    """The version guidance attached to every operation response.

    `api_version` is the era the operation lives in within the pinned spec ("v3" or "beta").
    """
    is_beta = api_version == "beta"
    return {
        "canonical": api_version,
        "policy": (
            "v3 is canonical for GA-covered capabilities; beta is used only where beta alone covers "
            "the capability and then requires the experimental header."
        ),
        "experimental_required": is_beta,
        "experimental_header": EXPERIMENTAL_HEADER if is_beta else None,
        "migration_note": _MIGRATION_NOTE,
        "deprecation": DEPRECATION,
    }
