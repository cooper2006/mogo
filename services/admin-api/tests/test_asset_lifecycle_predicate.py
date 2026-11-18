"""045/037 统一资产生命周期谓词契约测试（admin-api 侧）。

镜像用例表见 services/chat-api/tests/test_asset_lifecycle_predicate.py —— 两边
必须逐字一致（`is_published`/`_is_active_asset` 是同口径双实现）。改动任一侧
须同步另一侧。045 设计 §4.1：is_listable 只看资产面，不含 enabled（Q5 正交）。
"""
import pytest

from app.api.routes.portal_admin import _is_active_asset as predicate

# 契约用例表：(row, asset_type, expected)
# 覆盖 platform/package skill、capability_asset、employee、dag_definition、
# employee_template/sop_template（045 P3：053 模板单源化），
# 以及 Q5 关键：enabled=False 不影响上架判定。
CASES = [
    ({"authoring_mode": "platform", "publication_status": "published"}, "skill", True),
    ({"authoring_mode": "platform", "publication_status": "draft"}, "skill", False),
    ({"authoring_mode": "platform", "publication_status": "published", "enabled": False}, "skill", True),  # Q5
    ({"authoring_mode": "package", "publication_status": "published", "published_version": "1.0.0"}, "skill", True),  # Q3 安装即发布
    ({"authoring_mode": "package", "publication_status": "package"}, "skill", True),  # 历史 package 兼容
    ({"state": "active"}, "capability_asset", True),
    ({"state": "disabled"}, "capability_asset", False),
    ({"status": "active"}, "employee", True),
    ({"status": "active", "deleted_at": "2026-01-01"}, "employee", False),
    ({"status": "published"}, "dag_definition", True),
    ({"state": "published"}, "employee_template", True),  # 045 P3：053 模板单源化
    ({"state": "draft"}, "employee_template", False),
    ({"state": "published"}, "sop_template", True),  # 045 P3：053 模板单源化
    ({"state": "offline"}, "sop_template", False),
    ({}, "skill", False),
    (None, "skill", False),
]


@pytest.mark.parametrize("row,asset_type,expected", CASES)
def test_is_active_asset_contract(row, asset_type, expected):
    assert predicate(row, asset_type) is expected
