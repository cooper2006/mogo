"""060 T009 — scanner extension tests (A6 / G6, OQ6=A).

New patterns beyond 059's four:

* Pattern 5: ``except ...: pass`` — silently swallowing an exception in a
  governance decision path (fail-open by omission).
* Pattern 6: variable-form allow — ``except: allowed = True; return allowed``
  (059 only recognised the literal ``return True``).

Both are scoped to governance/approval directories (OQ6=A): the same code in
ordinary infrastructure paths is NOT reported, keeping the gate signal-to-noise
high. ``# fail-open-exempt:`` still silences them.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_fail_open_patterns.py"


def _scanner():
    import sys

    sys.path.insert(0, str(_SCRIPT.parent))
    spec = importlib.util.spec_from_file_location("fo_scan", _SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path: Path, body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


_SWALLOW = """
def is_allowed(row):
    try:
        return check(row)
    except Exception:
        pass
"""

_VARIABLE_ALLOW = """
def decide(ctx):
    try:
        return evaluate(ctx)
    except Exception:
        allowed = True
        return allowed
"""


def _patterns(result) -> set[str]:
    return {v["pattern"] for v in result}


def test_pattern5_except_pass_flagged_in_governance(tmp_path) -> None:
    _write(tmp_path / "app" / "governance" / "gate.py", _SWALLOW)
    hits = _scanner().find_fail_open_patterns(str(tmp_path))
    assert any("Pattern 5" in p for p in _patterns(hits))


def test_pattern5_not_applied_outside_governance(tmp_path) -> None:
    _write(tmp_path / "app" / "cache" / "warm.py", _SWALLOW)
    hits = _scanner().find_fail_open_patterns(str(tmp_path))
    assert not any("Pattern 5" in p for p in _patterns(hits))


def test_pattern6_variable_allow_flagged_in_approval_path(tmp_path) -> None:
    _write(tmp_path / "app" / "governance" / "layers" / "approval.py", _VARIABLE_ALLOW)
    hits = _scanner().find_fail_open_patterns(str(tmp_path))
    assert any("Pattern 6" in p for p in _patterns(hits))


def test_exempt_comment_silences_new_patterns(tmp_path) -> None:
    body = _SWALLOW.replace(
        "    except Exception:",
        "    except Exception:  # fail-open-exempt: reviewed degradation (060 G6)",
    )
    _write(tmp_path / "app" / "governance" / "gate.py", body)
    hits = _scanner().find_fail_open_patterns(str(tmp_path))
    assert not any("Pattern 5" in p for p in _patterns(hits))


def test_except_with_raise_or_log_not_flagged(tmp_path) -> None:
    body = """
def is_allowed(row):
    try:
        return check(row)
    except Exception:
        logger.error("denying", exc_info=True)
        return False
"""
    _write(tmp_path / "app" / "governance" / "ok.py", body)
    hits = _scanner().find_fail_open_patterns(str(tmp_path))
    assert not any("Pattern 5" in p for p in _patterns(hits))
