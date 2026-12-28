"""060 T009 / 061 A6 — scanner extension tests (G6, OQ6=A).

New patterns beyond 059's four:

* Pattern 5: ``except ...: pass`` — silently swallowing an exception in a
  governance decision path (fail-open by omission); 061 A6 adds the
  ``return None`` / ``continue`` swallow labels and narrows the exit criterion
  to top-level ``raise`` / truthy-constant ``return``.
* Pattern 6: variable-form allow — ``except: allowed = True; return allowed``
  (059 only recognised the literal ``return True``); A6 also handles
  attribute-form assignments (``self.allowed = True``).

Scoped to governance/approval/gatekeeper/... directories (OQ6=A): the same
code in ordinary infrastructure paths is NOT reported. ``# fail-open-exempt:``
still silences them.
"""

from __future__ import annotations

import importlib.util
import shutil
import tempfile
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_fail_open_patterns.py"


@pytest.fixture
def scan_tmp():
    """独立于 pytest 默认 tmp 根目录的临时目录（部分沙箱下该根目录不可创建）。"""
    path = Path(tempfile.mkdtemp(prefix="fo-scan-"))
    yield path
    shutil.rmtree(path, ignore_errors=True)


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

_ATTRIBUTE_ALLOW = """
def decide(ctx):
    try:
        return evaluate(ctx)
    except Exception:
        ctx.allowed = True
        return ctx.allowed
"""

_RETURN_NONE = """
def decide(row):
    try:
        return check(row)
    except LookupError:
        return None
"""

_CONTINUE = """
def scan(rows):
    for row in rows:
        try:
            yield check(row)
        except LookupError:
            continue
"""


def _patterns(result) -> set[str]:
    return {v["pattern"] for v in result}


def test_pattern5_except_pass_flagged_in_governance(scan_tmp) -> None:
    _write(scan_tmp / "app" / "governance" / "gate.py", _SWALLOW)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("Pattern 5" in p for p in _patterns(hits))


def test_pattern5_not_applied_outside_governance(scan_tmp) -> None:
    _write(scan_tmp / "app" / "cache" / "warm.py", _SWALLOW)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert not any("Pattern 5" in p for p in _patterns(hits))


def test_pattern6_variable_allow_flagged_in_approval_path(scan_tmp) -> None:
    _write(scan_tmp / "app" / "governance" / "layers" / "approval.py", _VARIABLE_ALLOW)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("Pattern 6" in p for p in _patterns(hits))


def test_exempt_comment_silences_new_patterns(scan_tmp) -> None:
    body = _SWALLOW.replace(
        "    except Exception:",
        "    except Exception:  # fail-open-exempt: reviewed degradation (060 G6)",
    )
    _write(scan_tmp / "app" / "governance" / "gate.py", body)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert not any("Pattern 5" in p for p in _patterns(hits))


def test_except_with_raise_or_log_not_flagged(scan_tmp) -> None:
    body = """
def is_allowed(row):
    try:
        return check(row)
    except Exception:
        logger.error("denying", exc_info=True)
        return False
"""
    _write(scan_tmp / "app" / "governance" / "ok.py", body)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert not any("Pattern 5" in p for p in _patterns(hits))


def test_pattern6_attribute_form_allow_flagged(scan_tmp) -> None:
    """A6：属性赋值型 allow（self./ctx.allowed）同样纳入 Pattern 6。"""
    _write(scan_tmp / "app" / "governance" / "attr.py", _ATTRIBUTE_ALLOW)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("Pattern 6" in p for p in _patterns(hits))


def test_pattern5_return_none_label_flagged(scan_tmp) -> None:
    """A6：except 中以 return None 静默收尾，视为无决策放行的新标签。"""
    _write(scan_tmp / "app" / "governance" / "none.py", _RETURN_NONE)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("return None" in p for p in _patterns(hits))


def test_pattern5_continue_label_flagged(scan_tmp) -> None:
    """A6：except 中以 continue 静默吞异常，视为无决策放行的新标签。"""
    _write(scan_tmp / "app" / "governance" / "loop.py", _CONTINUE)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("continue" in p for p in _patterns(hits))


def test_gatekeeper_directory_in_scan_scope(scan_tmp) -> None:
    """A6：门禁目录（gatekeeper）纳入 Pattern 5/6 的目录作用域。"""
    _write(scan_tmp / "app" / "gatekeeper" / "checks.py", _SWALLOW)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("Pattern 5" in p for p in _patterns(hits))

_PATTERN2_WRAPPED = """
def check(db):
    missing = db is None
    if missing:
        return True
    return False
"""

_PATTERN2_VAR_ALLOW = """
def check(row):
    if row is None:
        allowed = True
        return allowed
    return False
"""


def test_pattern2_wrapped_none_check_flagged(scan_tmp) -> None:
    """Pattern 2 also catches a cached `db is None` comparison."""
    _write(scan_tmp / "app" / "cache" / "probe.py", _PATTERN2_WRAPPED)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("Pattern 2" in p for p in _patterns(hits))


def test_pattern2_variable_allow_flagged(scan_tmp) -> None:
    """Pattern 2 also catches `if row is None: allowed = True; return allowed`."""
    _write(scan_tmp / "app" / "cache" / "probe.py", _PATTERN2_VAR_ALLOW)
    hits = _scanner().find_fail_open_patterns(str(scan_tmp))
    assert any("Pattern 2" in p for p in _patterns(hits))
