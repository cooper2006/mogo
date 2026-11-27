# Implementation Plan: 普通用户会话能力偏好（066）

**Feature**: `specs/066-session-capability-preferences` | **Spec**: [spec.md](./spec.md) | **Status**: Implemented（2026-11-26 后端与界面落地；2026-11-27 由 067 T-015 补齐 FR-027 客户端预填）
**Input**: spec.md（r2，FR-001~FR-033）+ 设计文档 `SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md` + 065 已交付的按需装载

## Summary

在 chat-api 侧新增**用户能力偏好**这一层：一份按 `(tenant_id, user_id)` 唯一的偏好文档（八段）+ 会话能力基线（会话级物化快照）+ 三层写入语义（本次 / 本会话 / 我的默认）。偏好只表达"用户想默认带什么"，合并时**只能收窄**：技能与插件复用既有 catalog 可见性，本体复用 `visible_ontology_ids` 的授权结果，工具只允许减法。插件段承接 065 FR-010：承载 `eager/deferred`，写入期做运行模式一致性校验（非按需写 `deferred` → 422），放置期把「偏好 eager ∪ 轮级显式选中」作为常驻集合。

## Technical Context

- **语言/框架**：Python 3.11 · FastAPI · Pydantic v2；数据访问统一走 `app.core.db.get_db()`（mongo / panweidb 双后端，`pg_compat` 门面）。
- **既有可复用件**：
  - `app/api/principal.py`：`require_end_user_principal` → `ApiPrincipal(tenant_id, user_id)`（身份只来自令牌，FR-030）。
  - `app/services/shortcuts.py`：单文档 per-user 配置的既有范式（collection + version + PUT 全量）。
  - `app/execution_isolation/runtime_policy.py`：`uses_on_demand_runtime()`（065 控制面观测，fail-closed）。
  - `app/dsh_runtime/profile/catalog.py:MongoModelCatalog`、`app/employees/session_binding.py:resolve_bindable_employee`、`app/services/ontology_permission.py:visible_ontology_ids`。
  - `app/dsh_runtime/profile/plugins.py:MongoPluginCatalog.list_enabled`（插件可见且已启用集合）。
- **存储**：新集合 `user_capability_preferences`（文档：`tenant_id, user_id, version, preferences, updated_at`）；会话基线内嵌进会话文档的 `capability_baseline` 字段（会话删除即无残留，满足 SC-007 的"无残留"）。
- **零回归（FR-033 / SC-004）**：所有合并点都以"偏好文档存在且对应段非空"为前置；无偏好时调用路径与上线前逐字段一致。

## Constitution Check

| 条款 | 结论 |
| --- | --- |
| I. Specification-First | 先有 spec（r2）+ 本 plan + tasks 才落代码 ✅ |
| II. Enterprise Production Readiness | 每一步可回退：偏好整文档可清空、无破坏性迁移（新集合）、失败 fail-closed（校验失败 422、运行期读取异常降级为空偏好） ✅ |
| III. Security | 身份只来自令牌；工具无加法路径；本体只做选择不做授权；偏好只读写自己 ✅ |
| IV. Test Discipline | 关键 FR 配单测（doc 规范化、409 乐观锁、422 各错误码、插件放置） |
| V. Observability & Simplicity | 不新建第二套权限/运行时；复用 catalog 与可见性判定；生效/剔除/拒绝产生结构化日志 |

## Project Structure

```
services/chat-api/app/capability_preferences/
├── __init__.py          # 导出 store/文档 API
├── document.py          # 偏好文档 schema（八段）+ 容错解析 + 空文档判定
├── store.py             # 持久化 + 版本乐观锁（409）
├── validation.py        # 写入校验（422 各错误码，FR-015/018/021/023/024）
└── placement.py         # 偏好 → 插件放置输入（eager / deferred 安装 id）
services/chat-api/app/api/endpoints/capability_preferences.py   # GET/PUT /me/capability-preferences
services/chat-api/app/dsh_runtime/profile/{compiler,service,synchronizer}.py  # 插件放置接入（FR-025）
services/chat-api/tests/capability_preferences/                 # 单测
```

**分层规则**：`document/ store/ validation/ placement` 不 import FastAPI；路由层只做装配与异常映射。运行期（编译器）只读偏好，**永不写**。

## Phases

1. **P1 文档与存储**：`document.py`（容错解析、`is_empty`）+ `store.py`（version 乐观锁 409）。→ US1/US2 的数据底座。
2. **P2 写入校验与端点**：`validation.py` + 路由 GET/PUT（含 `effective` / `invalid` / `runtimeMode` 三个只读投影，供界面标记失效项与"当前不生效"）。→ FR-015/018/021/023/024/030/032。
3. **P3 插件放置接入**：`placement.py` + `compiler.compile(preferred_plugin_ids=...)` + `synchronizer` 读取偏好（异常降级为空）。→ FR-025 / SC-010 / US7。
4. **P4 会话基线与创建期注入**（下一轮）：建会话时物化基线；默认模型 / 知识库与问答模式 / 默认员工 / 工具减法 的注入点。
5. **P5 界面**（下一轮）：user-web 偏好设置页 + 会话能力面板（三层写入入口、失效标记、"当前不生效"提示）。

## Risks & Mitigations

| 风险 | 处置 |
| --- | --- |
| 与 065 已交付放置行为冲突 | 仅当"偏好存在 eager 集合"时启用新分支；无偏好时保持 065 原样（选中→只常驻选中、无选中→全 defer），065 既有测试不动 |
| 运行模式单调缓存导致写入许可与放置不一致 | 两处共用 `uses_on_demand_runtime()`，不各自缓存（FR-024） |
| 偏好文档损坏 | 读取按段降级为空偏好，不抛 500（Edge Case） |
| 知识库 / 技能的权威可见性来源不在 chat-api | 本轮只做结构校验，权威校验列入 tasks 的 T-010/T-011（未完成项，不隐藏） |
