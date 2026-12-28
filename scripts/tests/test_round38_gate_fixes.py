"""第38轮审计回归：CI 门禁脚本的敏感键、空基线与管道阶段大小写缺陷。"""
import io
import json
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import config_drift as cd
import verify_rollback_baseline as vrb
import check_pg_compat_pipeline_stages as pg


def test_config_drift_reports_sensitive_key_even_when_coderef_is_invalid(monkeypatch):
    manifest = {
        "services": {
            "admin-api": {
                "env_prefix": "ASKAI_ADMIN_",
                "settings": [
                    {
                        "key": "jwt_secret",
                        "env": "ASKAI_ADMIN_JWT_SECRET",
                        "required": True,
                        "codeRef": "services/admin-api/app/core/config.py:1",
                    }
                ],
            }
        }
    }
    monkeypatch.setattr(cd, "_load_yaml", lambda _path: manifest)
    monkeypatch.setattr(cd, "_example_keys", lambda _path: set())
    out = io.StringIO()
    with redirect_stdout(out):
        code = cd.main(["--strict", "--json"])
    assert code == 1
    failures = json.loads(out.getvalue())["failures"]
    assert any("无占位" in f for f in failures)
    assert any("codeRef" in f for f in failures)


def test_config_drift_reports_sensitive_key_with_valid_coderef(monkeypatch):
    cfg = ROOT / "services" / "admin-api" / "app" / "core" / "config.py"
    line = next(
        i for i, text in enumerate(cfg.read_text(encoding="utf-8").splitlines(), 1)
        if text.startswith("    jwt_secret:")
    )
    manifest = {
        "services": {
            "admin-api": {
                "env_prefix": "ASKAI_ADMIN_",
                "settings": [
                    {
                        "key": "jwt_secret",
                        "env": "ASKAI_ADMIN_JWT_SECRET",
                        "required": True,
                        "codeRef": f"services/admin-api/app/core/config.py:{line}",
                    }
                ],
            }
        }
    }
    monkeypatch.setattr(cd, "_load_yaml", lambda _path: manifest)
    monkeypatch.setattr(cd, "_example_keys", lambda _path: set())
    out = io.StringIO()
    with redirect_stdout(out):
        code = cd.main(["--strict", "--json"])
    assert code == 1
    failures = json.loads(out.getvalue())["failures"]
    assert len(failures) == 3 and all("无占位" in f for f in failures)


def test_verify_rollback_baseline_none_is_deterministic_failure():
    verdict = vrb.check({"error_rate": None}, {"error_rate": 0.02}, 10.0)
    assert verdict["ok"] is False
    assert verdict["metrics"]["error_rate"] == {"ok": False, "reason": "baseline unavailable"}


def test_verify_rollback_baseline_none_json_main_exits_cleanly(monkeypatch, capsys):
    monkeypatch.setattr(vrb, "_load_metrics", lambda path: {"error_rate": None} if path == "before.json" else {"error_rate": 0.02})
    monkeypatch.setattr(sys, "argv", ["verify_rollback_baseline.py", "--baseline-file", "before.json", "--post-file", "after.json", "--json"])
    code = vrb.main()
    assert code == 1
    verdict = json.loads(capsys.readouterr().out)
    assert verdict["metrics"]["error_rate"] == {"ok": False, "reason": "baseline unavailable"}


def test_verify_rollback_baseline_rejects_empty_and_non_numeric():
    assert vrb.check({}, {}, 10.0)["ok"] is False
    verdict = vrb.check({"error_rate": "0.01"}, {"error_rate": 0.02}, 10.0)
    assert verdict["ok"] is False
    assert verdict["metrics"]["error_rate"]["reason"] == "non-numeric baseline"
    verdict = vrb.check({"error_rate": 0.01}, {"error_rate": "0.02"}, 10.0)
    assert verdict["ok"] is False
    assert verdict["metrics"]["error_rate"]["reason"] == "non-numeric post"


def test_verify_rollback_baseline_url_requires_distinct_eval_timestamps(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(vrb, "_fetch_prom", lambda url, metric, window, eval_time=None: seen.append((window, eval_time)) or 0.5)
    monkeypatch.setattr(sys, "argv", ["verify_rollback_baseline.py", "--url", "http://prom", "--metric", "error_rate"])
    with pytest.raises(SystemExit) as exc:
        vrb.main()
    assert exc.value.code == 2
    seen.clear()
    monkeypatch.setattr(sys, "argv", [
        "verify_rollback_baseline.py", "--url", "http://prom", "--metric", "error_rate",
        "--before-at", "1000", "--after-at", "2000", "--json",
    ])
    assert vrb.main() == 0
    assert seen == [("5m", 1000), ("5m", 2000)]


def test_pg_compat_extracts_mixed_case_unsupported_stages():
    pipeline = '[{"$replaceRoot": {}}, {"$bulkWrite": []}]'
    assert any(s["stage"] == "replaceroot" for s in pg.extract_stages(pipeline))
    assert any(s["stage"] == "bulkwrite" for s in pg.extract_stages(pipeline))
    assert any(s["stage"] == "replaceroot" for s in pg.extract_stages_from_string(pipeline))
    assert any(s["stage"] == "bulkwrite" for s in pg.extract_stages_from_string(pipeline))


def test_pg_compat_flags_replace_root_in_source(tmp_path, capsys, monkeypatch):
    target = tmp_path / "bad_aggregate.py"
    target.write_text('collection.aggregate([{"$replaceRoot": {"newRoot": "$x"}}])\n', encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["check_pg_compat_pipeline_stages.py", str(tmp_path)])
    with pytest.raises(SystemExit) as exc:
        pg.main()
    assert exc.value.code == 1
    output = capsys.readouterr().out
    assert "bad_aggregate.py" in output and "replaceroot" in output
