"""060 T008 — self-test for the bare-"default" tenant literal guard.

The scanner (``scripts/check_default_tenant_literals.py``) must flag tenant
lines that hard-code the ``"default"`` literal, and stay silent on converged
writeups, comments, inline exemptions and non-tenant lines.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_default_tenant_literals.py"


def _load(tmp_app: Path):
    spec = importlib.util.spec_from_file_location("guard", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.SCAN_ROOT = tmp_app
    return module


def test_flags_bare_default_on_tenant_lines(tmp_path) -> None:
    app = tmp_path / "app"
    (app / "x").mkdir(parents=True)
    (app / "x" / "a.py").write_text(
        'tenant_id = str(row.get("tenant_id") or "default")\n'
    )
    (app / "x" / "b.py").write_text(
        'def f(tenant_id: str = "default") -> None: ...\n'
    )
    hits = _load(app).scan()
    assert {h["file"].split("/")[-1] for h in hits} == {"a.py", "b.py"}


def test_converged_and_exempted_lines_pass(tmp_path) -> None:
    app = tmp_path / "app"
    app.mkdir()
    (app / "ok.py").write_text(
        "from app.core.tenant import DEFAULT_TENANT_ID, resolve_tenant_id\n"
        'def f(tenant_id: str = DEFAULT_TENANT_ID) -> None: ...\n'
        'x = resolve_tenant_id(row.get("tenant_id"))\n'
        '# a comment mentioning "default" tenant_id\n'
        'y = {"tenant_id": tenant_id, "scheme_key": "default"}  # default-tenant-exempt: not a tenant key\n'
        'z = {"project_id": "default"}  # no tenant hint on this line\n'
    )
    assert _load(app).scan() == []
