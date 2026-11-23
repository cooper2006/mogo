# Quickstart: 三流复审 P3 收口整改（060-threeflows-p3-remediation）

**Feature**: `specs/060-threeflows-p3-remediation/spec.md`

## 背景

`deliverables/DESIGN-REVIEW-2026-11-16-THREEFLOWS.md` 六组未收口缺口（G1–G6，P1×2 + 中×4）的正向 SDD 收口：purge 半途失败状态语义、审批内核影子对账与切换前置、turn 恢复回放正文判定分叉、裸 `"default"` 租户字面量残留、审批审计降级、fail-open 守卫盲区。OQ1–OQ6 已全部拍板（spec 决策表）。

## 变更摘要

| 组 | 条目 | 落地要点 |
|---|---|---|
| G1 | B3/D5（P1） | purge 三阶段非事务 → 半途失败进入不可 restore 的约定中间态（OQ1 拍板），`restore_tenant` 显式拒绝 |
| G2 | A3 + A4 后半 | 056 `approval_kernel` 影子镜像与开关语义对齐（与 061 衔接）；回执 `ticket_id` 字段贯通 |
| G3 | B1 | `turn_recovery` 补传 `assistant_kind`，恢复回放与实时落库正文判定同源 |
| G4 | B5 残留 | `im_gateway/bindings.py`、`model_router`、`memory/store`、`cache/manager` 等裸 `"default"` 字面量收敛（CI 守卫 `check_default_tenant_literals.py`） |
| G5 | D4 | chat-api 审批内核审计与 admin-api `get_audit_db` 口径对齐（审计不静默丢失） |
| G6 | A6 | `check_fail_open_patterns.py` 扩展 `except: pass` / 变量型 allow 模式 |

## 快速验证

```bash
# G4 裸租户字面量 CI 守卫
python3 scripts/check_default_tenant_literals.py

# G6 fail-open 守卫
python3 scripts/check_fail_open_patterns.py

# 相关单测（admin-api / chat-api）
cd services/admin-api && ./venv/bin/python -m pytest tests/ -k "purge or tenant" -q
cd services/chat-api && MONGODB_URI=mongodb://127.0.0.1:27018 ./.venv/bin/python -m pytest tests/ -k "turn_recovery or approval" -q
```

## 与 061 的衔接

审批内核**生产判权切换**与回执强制（本特性 SC-2 / A4 延后项）由 `specs/061-approval-kernel-cutover` 承接；翻开关运维手册见 `docs/runbooks/approval-kernel-cutover.md`。
