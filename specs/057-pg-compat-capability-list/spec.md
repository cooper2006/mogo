# Feature Specification: pg_compat 能力清单与 CI 静态扫描（057-pg-compat-capability-list）

**Feature Branch**: `057-pg-compat-capability-list`

**Created**: 2026-11-12

**Status**: Implemented

**Input**: 通用设计复审报告 §整改路线第 4 项前半："给 pg_compat 建可枚举能力清单 + CI 静态扫描 aggregate 管道阶段，禁止调用点逐个绕开继续扩散"；以及 P1-10「兼容层能力缺口靠调用点逐个绕开、无清单无静态守卫」的问题描述。

> **来源说明**：本特性不引入新业务功能，是对既有 `services/admin-api/app/core/pg_compat.py` 的治理能力补齐。027 已落 `PgCompatUnsupported` 异常类型，本特性在此基础上建立可机检的能力矩阵。
>
> **归属澄清（2026-11-13）**：本特性**不包含**「四处 fail-open 漏洞修复」——那是 **059**（`specs/059-fail-closed-cross-service/spec.md` 的修复表：`risk.py` / `topic_admission/service.py` / `ontology_permission/service.py` / `im_gateway/bindings.py`）。曾有交付清单把该批改动挂在 057 名下并在 059 重复计一次，属归类错位 + 重复计数。057 的范围仅为能力清单常量、静态扫描脚本/门禁、Admin 端点与运行时 warning；本 spec 与 `tasks.md` 中 `fail-open` 相关内容为零（`plan.md:91` 那句仅说明扫描器不把 `dynamic_pipeline` 计入 exit 1，不属修复任务）。

## 背景与问题

### 现状

`pg_compat.py:1129` 用 `_stage_match/sort/limit/skip/count/group/project` 共 7 个处理器分派聚合阶段。其余阶段（`$unwind` / `$facet` / `$lookup` / `$replaceRoot` 等）**运行期抛 `PgCompatUnsupported`**。

全仓仍有 30+ 处 `aggregate` 调用点。头部注释（`:30`）把已实现的 `bulk_write` 也列为未覆盖，唯一「清单」在 `tests/test_pg_compat.py:284`——是代码而非文档，且随实现同步更新。

**已有生产事故先例**（见 `.workbuddy-ai/memory/2026-11-12.md`）：
- 2026-11-12 上午 `topic_admission/rules.py` 的 `$unwind + $facet` 管道在 PanWeiDB 后端触发 500
- 修法是改调用点为 `find_one` + Python 侧展开，而非补齐兼容层
- 此类「调用点逐个绕开」模式将导致 Mongo ↔ PanWeiDB 行为分叉持续放大

### 影响面

| 维度 | 现状 | 期望 |
|---|---|---|
| 开发体验 | 在 Mongo 下正常，上线后 PanWeiDB 才 500 | CI 阶段提前拦截 |
| 维护成本 | 每个不支持的阶段需在所有调用点手动绕开 | 一次声明，全局生效 |
| 可观测性 | 无计数、无告警阈值 | 缺省拒绝 + 指标暴露 |

## 用户故事

### User Story 1 — 开发者写入 aggregate 管道时，CI 实时提示是否含未支持阶段（Priority: P1）🎯 MVP

开发者在本地写代码时使用了 `$unwind` 或 `$lookup`，pre-commit hook 或 CI lint 步骤立即报错，提示该阶段不在支持清单中，并给出替代方案建议（如改用 `find_one` + Python 展开）。

**Why this priority**: 这是阻断后续同类事故的第一道防线，直接针对 P1-10「无静态守卫」的核心痛点。

**Independent Test**: 往仓库里加一个临时分支，创建一个含 `$unwind` 的 aggregate 调用并提交，断言 pre-commit hook 拒绝提交并在 stderr 输出支持阶段清单与替代方案。

**Acceptance Scenarios**:

1. **Given** 开发者在代码中使用 `$unwind` 阶段，**When** 执行 `git commit`（触发的 pre-commit hook），**Then** hook 以非零退出码拒绝，stderr 输出形如 `"unsupported stage: $unwind (supported: match, sort, limit, skip, count, group, project, bulkWrite)"` 并附替代方案链接。
2. **Given** 开发者使用已全部支持的阶段组合，**When** 执行 `git commit`，**Then** hook 通过，exit code 0。
3. **Given** CI pipeline 执行 `scripts/check_pg_compat_pipeline_stages.py`，**When** 扫描全部 `aggregate(` 调用点的管道 AST，**Then** 未发现未支持阶段的仓库 exit 0；发现未支持阶段的仓库 exit 1 并列出违规文件清单。

---

### User Story 2 — 运营/运维通过监控面板查看当前 aggregate 管道对兼容层的覆盖率（Priority: P2）

管理员在 ops dashboard 看到一张表：MongoDB 端 vs PanWeiDB 端的 aggregate 调用分布，标注每一处的阶段支持状态（已支持 / 未支持 / 绕开实现），便于排优先级补全。

**Why this priority**: 让兼容性状态从「隐藏的运行期错误」变为「可见的治理指标」，驱动后续补全决策。

**Independent Test**: 部署后访问 `/api/v1/admin/compatibility/pipeline-support`，断言返回 JSON 包含各集合的 aggregate 调用统计，每项有 `stage`、`supported`、`call_site` 字段。

**Acceptance Scenarios**:

1. **Given** 仓库中存在 30+ 处 aggregate 调用点，**When** 调用 `GET /api/v1/admin/compatibility/pipeline-support`，**Then** 响应中包含每个调用点的完整信息：文件路径、行号、使用的阶段列表、每阶段的支持状态。
2. **Given** 某阶段被标记为 unsupported，**When** 查看详情，**Then** 显示该阶段的技术原因（如 "PanWeiDB SQL 语义无法表达双向关联"）与推荐的替代写法。

---

### User Story 3 — 新增聚合阶段时，兼容层自动注册并更新能力清单文档（Priority: P2）

当开发者向 `pg_compat.py` 添加一个新的 `_stage_xxx()` 处理器时，配套的清单常量、测试用例、文档自动更新，无需人工维护多处一致性。

**Why this priority**: 消除「实现与清单不同步」这一历史债务的来源。

**Independent Test**: 新增一个模拟的 `_stage_foo()` 处理器后重新生成清单，断言新阶段出现在支持列表中，`tests/test_pg_compat.py` 的 fixture 数据相应增加。

**Acceptance Scenarios**:

1. **Given** 实现者向 `pg_compat.py` 添加 `_stage_foo(self, stage, doc)` 方法，**When** 运行 `scripts regen_pg_compat_manifest.py`，**Then** 能力清单常量 `SUPPORTED_AGGREGATION_STAGES` 自动包含 `"foo"`，旧条目保持不变。
2. **Given** 清单已生成，**When** 运行 CI 中的静态扫描，**Then** 本次新增阶段不被误报为 unsupported。

## 需求规格

### R-1 可枚举能力清单常量

在 `services/admin-api/app/core/pg_compat.py` 顶部（`:1-30` 头部注释区附近）新增：

```python
SUPPORTED_AGGREGATION_STAGES: frozenset[str] = frozenset({
    "match", "sort", "limit", "skip", "count", "group", "project",
})

UNSUPPORTED_STAGE_EXPLANATIONS: dict[str, str] = {
    "unwind": "PanWeiDB SQL 语义无法表达数组展开；请改用 find_one + Python list comprehension",
    "facet": "PanWeiDB 暂不支持多路聚合；请拆分为多次独立查询后在应用层合并",
    "lookup": "PanWeiDB 无 JOIN 语义；请改用两次 find + 内存 merge",
    "replaceRoot": "PanWeiDB 无此阶段；请改用 project 重命名字段",
    # ... 按需补充
}
```

**约束**：
- 此常量为清单的唯一事实来源，任何阶段处理器的增减必须同步更新它
- 禁止在代码各处硬编码阶段名（grep 验证）

### R-2 CI 静态扫描脚本

新建 `scripts/check_pg_compat_pipeline_stages.py`：

```python
"""扫描仓库内所有 aggregate( 调用点的管道阶段，报告 unsupported。"""
```

行为：
- 遍历所有 `.py` 文件（排除 `tests/`、`__pycache__`、`.venv`）
- 用正则/A找 `aggregate([...])` 或 `aggregate([{'$xxx': ...}])` 语法
- 提取管道中的每个阶段 key（`$match` → `match`，`$unwind` → `unwind`）
- 若阶段不在 `SUPPORTED_AGGREGATION_STAGES` 中，记录违规行
- 输出：JSON 格式违规清单 + 人类可读摘要
- Exit code：0 = 全绿，1 = 有违规

**集成点**：
- `.githooks/pre-commit` 中增加调用（仅扫描 staged diff 范围）
- `.github/workflows/quality-gate.yml` 的 `backend-quality` 作业中增加 job

### R-3 运行时守卫增强

`pg_compat.py` 的分派逻辑（`:1129` 附近）在抛出 `PgCompatUnsupported` 之前，额外输出结构化日志：

```python
logger.warning(
    "aggregation stage not supported in pg_compat",
    extra={
        "stage": name,
        "collection": collection_name,
        "allowed_alternative": UNSUPPORTED_STAGE_EXPLANATIONS.get(name, ""),
        "source_file": _caller_filename(),  # 反射调用栈获取
    },
)
raise PgCompatUnsupported(...)
```

**约束**：日志不可被 suppress（强制写入 audit log stream，受 Constitution III 守护）。

### R-4 admin API 暴露能力清单

新增端点：
```
GET /api/v1/admin/compatibility/pipeline-support
```
响应：
```json
{
  "supported_stages": ["match", "sort", "limit", "skip", "count", "group", "project"],
  "call_sites": [
    {
      "file": "services/admin-api/app/topic_admission/rules.py",
      "line": 42,
      "stages": ["match", "unwind"],
      "status": "unsupported_stage",
      "recommended_fix": "改用 find_one + Python unwind"
    }
  ],
  "summary": {
    "total_calls": 34,
    "fully_supported": 28,
    "has_unsupported_stage": 6
  }
}
```

**约束**：端点需 admin RBAC（`admin:compatibility:read`），不在公开 API 中暴露。

### R-5 存量调用点清理计划

本次特性**不要求**一次性修复所有 30+ 个绕过点；但要求：
- 扫描结果作为基线登记到 `pg-compat-capability-baseline.md`
- 按调用频次排序，高频率的 unsupported 调用纳入下个迭代的 TODO
- 新增调用点若使用 unsupported 阶段，CI 直接阻断（R-2 门禁）

## Clarify Decisions

| # | 决策点 | 建议默认值 | 阻塞 implement？ |
|---|---|---|---|
| D1 | 扫描范围是否包含 `tests/` 目录 | 不包含（测试中的 aggregate 用于验证 fake，非生产行为） | 否 |
| D2 | 是否对现有存量违规做硬性阻断（force-fix before merge） | 不阻断存量，仅阻断新增（grace period 30 天后再强杀） | 否 |
| D3 | `_caller_filename()` 的实现方式 | 用 `inspect.stack()[2].filename`（轻量，无第三方依赖） | 否 |

## 验收标准

> **2026-11-13 机检复核口径**：以下逐条按磁盘与命令实测结果处置。凡未取得实证的保持 `[ ]` 并写明原因，不因「文件存在」或 tasks 勾选而代勾。

- [x] `scripts/check_pg_compat_pipeline_stages.py` 可正常运行：`--full` exit 0（输出「✅ All aggregate stages are supported or no aggregate calls found.」）；对含 `$unwind` 的临时文件实测 **exit 1** 并输出违规 JSON。注：脚本为纯位置参数扫描器，**未实现 `--help`**，原验收项「输出帮助信息」的表述不准，已按实际行为改写。
- [x] pre-commit hook 在遇到 unsupported 阶段时 exit non-zero：`.githooks/pre-commit` 含 057 `--staged` 门禁且以 `|| exit 1` 串联，三个门禁（057/058/059）齐全；`--staged` 空暂存实测 exit 0，违规文件实测脚本 exit 1。**启用**：已于 2026-11-13 `git config core.hooksPath .githooks` 一次性启用（`git config --get core.hooksPath` → `.githooks`），干净暂存实测钩子 exit 0；`.git/hooks/pre-commit` 无需另建。
- [x] `GET /api/v1/admin/compatibility/pipeline-support` 返回正确 JSON、call_sites 与实际扫描一致：端点已落地（`compatibility.py:49-95`，`response_model=PipelineSupportResponse`），`tests/test_compatibility_router_registration.py` **2 项全绿**验证路由注册与路径。本轮新增 `tests/test_compatibility_pipeline_support.py` **2 项全绿**：用 mini FastAPI app 挂载 `compatibility.api_router`、override admin 依赖，monkeypatch `app.core.pg_compat_scan.find_aggregate_calls` 指向**本地临时目录**（含违规 `$unwind` 文件 + 合规 `$match` 文件 + 无关文件），实测断言响应 `call_sites` 的 file/line/stages/status 与真实扫描逐项一致、`summary` 统计正确、`supported_stages` 与常量一致；无 admin 依赖时被 401/403 拒绝（RBAC 守卫生效）。端点内部硬编码 `/app`（容器路径），本地以临时目录对照同一条扫描函数，等效验证。
- [x] `tests/test_pg_compat.py` 新增针对新清单常量的单测（覆盖 SUPPORTED/UNSUPPORTED 两组）：**已补齐上一轮判定的假勾选缺口**——本轮新建 `tests/test_pg_compat_manifest.py`（10 项）与 `tests/test_pg_compat_runtime_guard.py`（2 项），断言 `SUPPORTED_AGGREGATION_STAGES` 为 frozenset、恰为 7 个 `_stage_*` 处理器对应阶段名、与处理器数量一致、`UNSUPPORTED_STAGE_EXPLANATIONS` 每阶段有非空 explanation、两集合不相交、unsupported 阶段经 `compile()` 均抛 `PgCompatUnsupported`、`$unwind` 管道 warning 含推荐替代方案。**顺带修复 T014 缺陷**：`compile()` 的 `allowed_alternative` 用 `UNSUPPORTED_STAGE_EXPLANATIONS.get(name, "")`，而 `name` 带 `$` 前缀（`$unwind`），字典 key 不带 → 恒为空串，已改 `name.lstrip("$")`，由 runtime_guard 测试固化。
- [x] `pg-compat-capability-baseline.md` 记录了当前全仓 aggregate 调用基线（166 行，含常量出处、阶段清单、调用点扫描结果与验收进度）。
- [ ] CI quality-gate workflow 在包含 `$unwind` 的 mock PR 上 fail：`.github/workflows/quality-gate.yml:273` 的 `pg_compat pipeline stages (057 T014)` job 已落地并调用 `check_pg_compat_pipeline_stages.py services`，脚本违规 exit 1 已实测；但**未构造 mock PR 实跑 CI**，端到端 fail 链条无实证 → 如实保留 `[ ]`。

## 风险与回滚

- **Backward compatibility**：R-3 运行时日志升级（warning 级别）不影响现有行为；R-2 静态扫描为新增门禁，不会对已在库代码造成破坏
- **False positive 风险**：正则匹配可能误判动态拼接的管道（如 `pipeline = build_pipeline(); db.coll.aggregate(pipeline)`）。此类 case 记录为 `dynamic_pipeline` 状态，不阻断但提示人工审查
- **影响范围**：仅新增脚本 + 清单常量 + 一处 admin API 端点；不动任何业务逻辑

## 落地更正：能力清单需覆盖 cursor API 维度——`PgCursor` 缺 `hint()` 致会话列表 500（2026-11-20，`df23510b`）

> 本 spec 原范围只覆盖 **aggregation 管道阶段**。2026-11-20 的线上故障暴露了第二类能力缺口：**cursor API 表面**。按「代码先行、反向回填」口径补记，不修改原 FR 正文。

### 事实

- chat-api 会话列表 owner 路径调用 `cursor.hint([("user_id", 1), ("updated_at", -1), ("_id", -1)])` 以钉住索引。
- PanWeiDB 后端返回的是兼容层 `PgCursor`，**没有 `hint()` 方法** → `AttributeError: 'PgCursor' object has no attribute 'hint'` → 接口 500（实测 12 个请求 500、日志 44 条 error）。
- 修复（`df23510b`）：`PgCursor` 补 `hint()` 为 **no-op** —— MongoDB 的 `hint()` 只影响执行计划、不改变结果集；PG 内核无等价提示机制，吞掉即为语义安全。

### FR 增量（能力清单维度扩展）

1. **可枚举能力 MUST 覆盖 cursor/collection 的方法表面**，不止 aggregation stages：至少包含 `hint` / `explain` / `to_list` 的 `length` 参数 / `sort` 的方向元组形式等，每项登记「兼容层是否实现 / 语义是否等价 / 降级行为」。
2. **静态扫描 MUST 同时扫描方法调用**（`\.hint(` / `\.explain(` 等），未登记即 exit 1；与现有 aggregation 阶段扫描共用基线豁免机制。
3. **兼容层新增方法 MUST 为「显式 no-op 或显式 raise」二选一**，禁止「未实现即 AttributeError」——后者在运行期才暴露，且堆栈指向调用方而非兼容层，误导排查方向。

### 验证

- 修复后会话列表接口恢复 200；chat-api 全量单测通过。
- **已落地（2026-11-20 本轮补完）**：
  - 能力清单常量 `SUPPORTED_CURSOR_METHODS` / `CURSOR_METHOD_NOOP` / `UNSUPPORTED_CURSOR_METHODS`
    落在三份 `app/core/pg_compat.py`（由 `scripts/pg/sync_pg_compat.py` 生成同步副本，parity 20 passed）；
  - `PgCursor` 对未支持方法补**显式 raise**（`explain` / `collation` → `PgCompatUnsupported`），
    不再以 `AttributeError` 形式暴露；
  - 静态扫描 `scripts/check_pg_compat_cursor_methods.py`：能力清单从 `pg_compat.py` **AST 读取**
    （不维护第二份常量），支持 `--staged`、行内豁免 `# pg-compat-exempt: <理由>`，全仓扫描当前 exit 0；
  - 接线：`.githooks/pre-commit`（暂存文件）+ `make check-pg-compat`（全量）；
  - 回归：`services/chat-api/tests/core/test_pg_compat_cursor_manifest.py`（10 项，含幽灵条目/遗漏条目/
    no-op 语义/显式 raise）与 `deploy/tests/test_pg_compat_cursor_scan.py`（7 项，含检出与豁免行为）。

## 落地更正：能力清单两族语义扩展（2026-11-27 ~ 12-03，已实现）

**性质**：原 FR 覆盖 cursor / collection 方法表面与 aggregation 阶段名。真库实测后又暴露两族**语义级**能力要求，已实现并按本节口径登记；清单来源仍是 `pg_compat.py`，不新增独立常量文件。

- **聚合表达式族**：`$let` / `$$` 变量（`660a4322`）。未实现时该形态落「非法阶段」分支而非「未知阶段」，降级路径不覆盖，因此 MUST 显式登记并实现。
- **标量取值与时间绑定族**：`jsonb #>> '{}'` 恒 NULL → `$sum` / `$avg` / `$toLower` 改走 `::text` 取值（`f03cdfc1` `ab233560`）；`TIMESTAMPTZ` 列绑定 epoch 秒会被按 `YYYYMMDD` 解析，须归一化或兜底（`7788651c` `169b089a` `26eda3c9`）。
- **三副本一致性**：admin-api / chat-api / document-parser 的 `pg_compat.py` MUST 由 `scripts/pg/sync_pg_compat.py` 生成，`--check` 校验 parity（`26edfed6`）；手工改单副本视为缺陷。
- **扫描口径不变**：`scripts/check_pg_compat_cursor_methods.py` 仍以 AST 读取能力清单，pre-commit `--staged` 与 `make check-pg-compat` 双入口维持原设计。
