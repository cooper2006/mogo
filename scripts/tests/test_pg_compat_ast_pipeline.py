"""第51轮审计回归：pg_compat 管道门禁的变量解析、分支区分与 fail-closed。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import check_pg_compat_pipeline_stages as pg


def _scan(tmp_path, source):
    (tmp_path / "pipeline_case.py").write_text(source, encoding="utf-8")
    return pg.find_aggregate_calls(str(tmp_path))


def test_variable_pipeline_with_unsupported_stage_is_flagged(tmp_path):
    violations = _scan(tmp_path, (
        "pipeline = [{\"$match\": {}}, {\"$lookup\": {}}, {\"$facet\": {}}]\n"
        "collection.aggregate(pipeline)\n"
    ))
    assert {v["stage"] for v in violations} == {"lookup", "facet"}


def test_branch_specific_variable_pipelines_are_distinguished(tmp_path):
    violations = _scan(tmp_path, (
        "if flag:\n"
        "    pipeline = [{\"$match\": {}}]\n"
        "    coll.aggregate(pipeline)\n"
        "else:\n"
        "    pipeline = [{\"$match\": {}}, {\"$unwind\": \"$x\"}]\n"
        "    async for row in coll.aggregate(pipeline):\n"
        "        pass\n"
    ))
    assert len(violations) == 1
    assert violations[0]["stage"] == "unwind"


def test_dynamic_pipeline_fails_closed(tmp_path):
    violations = _scan(tmp_path, "coll.aggregate(build_pipeline())\n")
    assert len(violations) == 1 and violations[0]["stage"] == "unknown"


def test_exempt_marker_suppresses_dynamic_pipeline(tmp_path):
    violations = _scan(tmp_path, (
        "coll.aggregate(build_pipeline())  # pg-compat-exempt: reviewed\n"
    ))
    assert violations == []


def test_supported_stages_come_from_pg_compat_single_source():
    chat_pgcompat = ROOT / "services" / "chat-api" / "app" / "core" / "pg_compat.py"
    assert pg.SUPPORTED_AGGREGATION_STAGES == pg.load_supported_stages(ROOT)
    assert "match" in pg.SUPPORTED_AGGREGATION_STAGES
    assert "lookup" not in pg.SUPPORTED_AGGREGATION_STAGES
    assert chat_pgcompat.is_file()