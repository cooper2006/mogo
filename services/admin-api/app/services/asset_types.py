"""Canonical asset-type coordinates (045 unified lifecycle, design §4.2).

Single source shared by the portal catalog/listing routes and trust ratings so
the asset center, rating and listing surfaces cannot drift apart again. The six
storage-level types below match chat-api ``services/portal/listings.py``.
Display categories (mcp / tool / connector) subdivide ``capability_asset`` and
are NOT asset types.
"""

from __future__ import annotations

CATALOG_ASSET_TYPES: tuple[str, ...] = (
    "skill",
    "capability_asset",
    "employee",
    "dag_definition",
    "employee_template",
    "sop_template",
)

#: Pre-045 rating types kept accepted for existing ``trust_ratings`` rows only
#: (agent/workflow were superseded by employee/dag_definition). No new asset
#: carries these types; they must not appear in catalog/listing coordinates.
LEGACY_RATING_ASSET_TYPES: tuple[str, ...] = ("agent", "workflow")