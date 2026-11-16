"""Single resolver for the sandbox environment variables.

The MOGO_ -> MOVO_ rename was applied to only half of the sandbox surface:
some modules kept reading ``MOGO_SANDBOX_*`` while others moved to
``MOVO_SANDBOX_*``. ``docker-compose.yml`` hides the split by injecting both
spellings into every sandbox container, but any operator who sets only one of
them silently changes the behaviour of half the sandbox code, and the two
spellings disagree on their defaults (``MOGO_SANDBOX_COMPOSE_PROJECT`` used to
fall back to the retired ``mogo`` project name while ``MOVO_*`` fell back to
``movo``).

Reading both spellings here removes that trap: the canonical name wins, the
legacy spelling stays a fallback, and there is exactly one place left to change
when the legacy name is finally dropped.
"""

from __future__ import annotations

import os

#: Canonical prefix first, retired spelling second.
ENV_PREFIXES: tuple[str, ...] = ("MOVO_", "MOGO_")


def sandbox_env(name: str, default: str = "", *, required: bool = False) -> str:
    """Resolve ``MOVO_<name>`` and fall back to the legacy ``MOGO_<name>``.

    ``name`` is the bare variable name without a prefix, e.g.
    ``sandbox_env("SANDBOX_WORKSPACE_ROOT", "/workspaces")``.
    """
    for prefix in ENV_PREFIXES:
        value = os.environ.get(f"{prefix}{name}", "").strip()
        if value:
            return value
    if required:
        joined = " / ".join(f"{prefix}{name}" for prefix in ENV_PREFIXES)
        raise KeyError(f"environment variable {joined} is required but not set")
    return default
