"""Single resolver for the sandbox environment variables.

The MOGO_ -> MOGO_ rename was applied to only half of the sandbox surface:
some modules kept reading ``MOGO_SANDBOX_*`` while others moved to
``MOGO_SANDBOX_*``. ``docker-compose.yml`` hid the split by injecting both
spellings into every sandbox container, but any operator who sets only one of
them silently changed the behaviour of half the sandbox code, and the two
spellings disagreed on their defaults (``MOGO_SANDBOX_COMPOSE_PROJECT`` used to
fall back to the retired ``mogo`` project name while ``MOGO_*`` fell back to
``movo``).

The prefix is now unified on ``MOGO_`` across the whole repository: the
``MOGO_*`` spellings are gone, ``docker-compose.yml`` injects only ``MOGO_*``,
and every reader goes through this resolver. Keeping the resolution in one
place means there is exactly one spelling left to change should the prefix
itself ever move again.
"""

from __future__ import annotations

import os

#: The single canonical prefix. Kept as a tuple so the call sites that join
#: prefixes into error messages keep working unchanged.
ENV_PREFIXES: tuple[str, ...] = ("MOGO_",)


def sandbox_env(name: str, default: str = "", *, required: bool = False) -> str:
    """Resolve ``MOGO_<name>``.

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
