# 2026-12-21 内置 Agent 角色中文名改名：全能力管理员 → 全能力 AI 助手

- 幂等键: agent-role-rename-full-access-assistant-2026-12-21
- 日期: 2026-12-21

## 背景

前一轮会话提出的问题「权限命名冲突是否需要改 agent 角色的中文名称（例如改为全能力 AI 助手而非全能力管理员）？」用户回复「需要」。本轮执行改名。

## 决策与口径

- 保留角色稳定标识不变：`FULL_ACCESS_ROLE_KEY = "full_access_admin"`、`system_key = full_access_admin`、英文名 `full access administrator` 语义仅作文案翻译。改名只动面向用户的中文显示名，避免影响权限判定与数据关联。
- 改名范围（4 处代码 + 1 处数据）：
  1. `services/admin-api/app/position_roles/constants.py`：`FULL_ACCESS_ROLE_NAME` 改为「全能力 AI 助手」。
  2. `services/admin-api/app/position_roles/service.py`：`update_role` / `set_status` 两条 409 错误消息同步改中文名。
  3. `services/admin-api/app/api/error_locale.py`：两条 i18n 中文键改名，英文改为 `full access AI assistant`（键必须与 detail 完全一致，否则翻译不命中）。
  4. `services/admin-api/app/position_roles/repository.py`：`ensure_full_access_role` 的 upsert 把 `name` 从 `$setOnInsert` 移入 `$set`。原来只在插入时写 name，存量租户改名后不会被刷新；移入 `$set` 后每次启动/调用都自愈刷新。注意 `$set`/`$setOnInsert` 不能含同一路径，故必须移动而非复制。
  5. 数据库 mogo_dev：`position_roles` 中 `system_key=full_access_admin` 的文档 `name` 由「全能力管理员」改「全能力 AI 助手」（matched=1 modified=1，bonc 租户）。

## 生效链路核查

- 用户端 `agentPolicy.roleNames` 由 chat-api `_profile_with_policy` 每次登录 `MongoEmployeePolicyResolver().resolve()` 实时读取 `position_roles.name`，无缓存 → 数据库改名后登录即生效，无需重启 chat-api。
- 运行中的 admin-api 为打包镜像 `localhost:5000/admin-api:900d8dcc`（非 bind mount），旧进程仍加载旧常量。但旧代码 `name` 仅在 `$setOnInsert`，不覆盖已存在文档，故数据库改名不会被旧进程回滚。新 `name` 入 `$set` 的逻辑需下次重建 admin-api 镜像后才生效（自愈能力）。

## 验证

- 单测：`services/admin-api` 下 `tests/test_position_role_service.py tests/test_error_locale.py`，`ASKAI_ADMIN_MONGODB_URI=mongodb://127.0.0.1:27017 venv/bin/python -m pytest ... -o addopts='' -q` → 12 passed。
- 数据库复核：查询 `system_key=full_access_admin` 仅 1 条，name 已为「全能力 AI 助手」。
- 全仓 `FULL_ACCESS_ROLE_NAME` 3 处引用、`全能力管理员` 字面量与 i18n 键均已无残留（`services/` 下）。

## 未做（留待确认）

- 未重建/部署 admin-api 容器：属影响运行中服务的部署动作，本轮只落代码 + 数据。错误消息新文案与 `name` 自愈逻辑需下次 rebuild admin-api 镜像才在运行环境生效；数据库改名本身已即时生效。

## 改动文件

- services/admin-api/app/position_roles/constants.py
- services/admin-api/app/position_roles/service.py
- services/admin-api/app/api/error_locale.py
- services/admin-api/app/position_roles/repository.py
- 本 session-log（新增独立文件，当日主 log 与他人未提交文件不碰）
