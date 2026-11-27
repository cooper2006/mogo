# 聚合表达式 `$let` 兼容层设计

> 状态：**已实现**（2026-11-27，方案 A；三副本已同步，8 项 `$let` 单测 + 1 条差分用例）
> 触发缺陷：`GET /askai-api/api/v1/token-usage` 500
> 影响代码：`services/chat-api/app/services/token_usage_service.py`（唯一调用点）
> 影响模块：`app/core/pg_compat.py`（兼容层，三副本）
> 关联文档：[mongo-to-panweidb-migration-plan.md](./mongo-to-panweidb-migration-plan.md) §5.4

---

## 1. 现象与定位

用户端「用量统计」页请求 `GET /api/v1/token-usage` 返回 500，异常原文：

```
聚合表达式 $let 尚未在 PanWeiDB 兼容层实现。参见 docs/mongo-to-panweidb-migration-plan.md
的「覆盖范围与缺口」；该调用点需在 R2 改写为 SQL 或扩展 app/core/pg_compat.py。
```

崩栈路径（全部落在兼容层内部）：

```
PgCollection.aggregate().to_list()
  → PgCollection._run_aggregate()      pg_compat.py:2075
  → _AggregationCompiler.compile()     pg_compat.py:1161
  → _stage_group()                     pg_compat.py:1241   # 两步 CTE，第一步编译 _id
  → _expr_json()                       pg_compat.py:1365
  → _op_json()                         pg_compat.py:1432   # 落到末尾 raise
```

### 1.1 调用点唯一，且只出现在 `$group._id`

`token_usage_service.py` 把「一次用户请求」的分组键抽成一个可复用表达式
（`_request_group_id_expr()`，356 行），在 `46` 与 `214` 行取到 `group_id`，用于两条
聚合管道（`49` 行列表聚合、`240` 行摘要聚合）。同一文件另有两条聚合（`242` 行近 24h、
`263` 行 top-models）不使用该表达式，因此不受本缺陷影响。表达式本体只有 13 行：

```python
{"$let": {
    "vars": {"userReq": {"$ifNull": ["$user_request_id", ""]}},
    "in": {"$cond": [
        {"$ne": ["$$userReq", ""]},
        "$$userReq",
        "$request_id",
    ]},
}}
```

语义：**优先按 `user_request_id` 分组，该字段为空时回退到 `request_id`**。
全仓 `$let` 调用点仅此 1 处（`.venv` / `node_modules` 副本除外），`$$` 变量引用全仓
也只有这 2 处。

### 1.2 一个更危险的事实：`$$` 现在是「静默出错」而不是报错

`_expr_json()` 对字符串的分支是（1372–1377 行）：

```python
if isinstance(node, str):
    if node.startswith("$"):          # 注意：也会命中 "$$..."
        field = node[1:]              # 于是 "$$userReq" → "$userReq"
        return f"(doc #> '{path_literal(field)}')"
```
（**简化摘录**，省略了 1375–1376 行的空字段名校验与 1378–1380 行的字面量分支；完整实现见 `pg_compat.py:1372`。）
`"$$userReq"` 满足 `startswith("$")` → `field = "$userReq"` → 生成
`(doc #> '{$userReq}')`。这个路径永远不存在，于是 **SQL 层面返回 NULL，不抛异常**。

也就是说：如果我们只实现 `$let` 的 `vars` 绑定而漏掉 `$$` 引用解析，接口会从
「500」变成「200 但分组键全 NULL、全表并成一行」——比现在更难发现。设计必须把
`$$` 的解析和 `$let` 的作用域视为同一件事。

---

## 2. 现状盘点（决定方案边界的既有约定）

| 事实 | 位置 | 对设计的影响 |
|---|---|---|
| 编译器每阶段 emit 一个 CTE，`_expr_json()` 返回**无状态的 SQL 文本片段**（`str`） | `pg_compat.py:1365`、`1124` | `$let` 只能做**语法内联展开**，不能引入新的 CTE / 中间列 |
| 占位符与参数靠全局顺序追加（`_p()` → `self.params.append()`） | `pg_compat.py:1117` | 任何「同一表达式在 SQL 文本里出现 N 次」都**必须构建 N 次**，否则占位符数与参数数不一致 |
| `_num()` 已按此原则实现（注释明确写「因此构建两次」） | `pg_compat.py:1141` | 内联展开有**现成先例**，不是新范式 |
| `$group` 用 `GROUP BY 1` 让 key 表达式只出现一次 | `pg_compat.py:1253`（说明）、`1263`（`_emit`） | `$let` 在 `$group._id` 内的多次 `$$` 引用发生在这**唯一一次**编译内部，安全 |
| `$sort` 只接受裸字段名，不接受表达式 | `_stage_sort` | `$let` 不需要支持 `$sort` 位置 |
| 三副本单一来源 = admin-api，`sync_pg_compat.py` 机械生成另两份 | `scripts/pg/sync_pg_compat.py` | 只改一份，另两份重新生成，`--check` 守卫 |
| 差分测试用同一管道在 Mongo 与 PanWeiDB 各跑一遍比对结果 | `scripts/pg/verify_mongo_pg_diff.py:45`（`PIPELINES` 列表 11 条） | 加 1 条 `$let` 用例即可纳入既有基建 |
| 纯逻辑单测现有 93 项，集中在表达式/占位符不变量 | `services/admin-api/tests/test_pg_compat.py`（R2 时点为 44 项） | 新用例放这里，无需真库 |
| R2 关键决策：把缺口补成**兼容层能力**，不改 25 处调用点 | 迁移文档 479 行 | 决定了本设计的取舍方向 |

**能力表遗漏**：迁移文档 §5.4 的「R1 明确未覆盖」表（365–371 行）与 R2 能力表
（466 行）**都没有列 `$let`**。这不是「明确决策不实现」，而是盘点时漏项 —— 因此
补上它属于补齐既定路线，不构成对 R2 决策的变更。

### 2.1 已核实：这条管道除 `$let` 外没有第二个缺口

实现 `$let` 后如果还缺别的算子，等于白改一次，因此逐项核对了
`_request_group_id_expr()` 用到的全部算子（`pg_compat.py:1432` 起）：

| 算子 | 支持情况 | 生成的 SQL 形态 |
|---|---|---|
| `$ifNull`（list 形式） | ✅ 已实现 | `COALESCE(NULLIF(expr, 'null'::jsonb), fallback)` |
| `$cond`（list 形式 `[if,then,else]`） | ✅ 已实现，且 list / `{if,then,else}` 两种写法都收 | `CASE WHEN cond THEN then ELSE otherwise END` |
| `$ne` | ✅ 在 `_COMPARE_OPS`（`1075` 行） | `(x <> y)` |

结论：**`$let` 是这条管道唯一的缺口**，补上即可通。

一个容易误判的细节：`$ifNull` 的实现用 `NULLIF(expr, 'null'::jsonb)`，只把 **JSON null**
视为空，**不把空字符串 `""` 当空** —— 这与 MongoDB `$ifNull` 语义一致。所以调用点
「先用 `$ifNull` 把缺失字段兜成 `""`，再用 `$ne [..., ""]` 判非空」的写法是对的，
不需要把 `$ifNull` 改成「空串也算空」。

按本设计实现后，该表达式的等价 SQL 大致为（实际由编译器生成，参数用 `%s`）：

```sql
CASE WHEN (COALESCE(NULLIF(doc #> '{user_request_id}', 'null'::jsonb), %s::jsonb) <> %s::jsonb)
     THEN COALESCE(NULLIF(doc #> '{user_request_id}', 'null'::jsonb), %s::jsonb)
     ELSE (doc #> '{request_id}') END
```

注意 `%s` 出现 **3** 次（`$ifNull` 被引用两次 → 各带一个空串字面量，`$ne` 的右操作数
一个），`compiler.params` 必须同样追加 3 个 —— 这正是 §4.3「每次引用就地重编译」
的直接后果，也是 §6.1 第 2 项要断言的不变量。

---

## 3. 方案对比

### 方案 A：兼容层实现 `$let`（推荐）

在 `_AggregationCompiler` 增加编译期作用域栈，`$let` 做内联展开。

- 改动面：`pg_compat.py` 1 处（约 60 行，含 docstring）+ 单测 + 差分用例 + 文档 2 处
- 调用点：**零改动**
- 与 R2 决策一致；后续任何服务再用 `$let` 自动支持
- 顺带把 `$$` 从「静默 NULL」改为「未定义即显式 raise」，符合 057「未实现必须 raise」的契约

### 方案 B：改写调用点，去掉 `$let`

把 `_request_group_id_expr()` 改成等价的嵌套 `$cond`（`$let` 的语义在只有单变量、
无跨表达式复用时可以直接内联）：

```python
{"$cond": [
    {"$ne": [{"$ifNull": ["$user_request_id", ""]}, ""]},
    {"$ifNull": ["$user_request_id", ""]},
    "$request_id",
]}
```

- 改动面：1 个业务文件、1 个函数
- 代价：`$ifNull` 在文本里求值两次（SQL 层重复计算，可忽略）；**违反 R2 的「零调用点修改」路线**；下一个人写 `$let` 时同样会撞 500；不修复 `$$` 静默 NULL 的隐患
- 优点：改动最小、无需重建两副本、可今天上线

### 方案 C：把 token-usage 三个聚合成整体改写成手写 SQL

- 改动面大（3 条管道、分组合并逻辑、`request_status` 后置过滤），且绕开了兼容层抽象
- 与 R2 决策直接冲突（那 25 处 `aggregate()` 之所以保留，就是因为兼容层能吸收）
- 收益仅是「这次能跑」，不推荐

| 维度 | A 兼容层实现 | B 调用点内联 | C 手写 SQL |
|---|---|---|---|
| 修复本次 500 | ✅ | ✅ | ✅ |
| 调用点改动 | 0 | 1 处 | 3 条管道 |
| 后续 `$let` 通用性 | ✅ | ❌ 每处重犯 | ❌ |
| 修掉 `$$` 静默 NULL | ✅ | ❌ | ❌ |
| 与 R2 决策一致性 | ✅ | ❌ | ❌ |
| 需重同步三副本 + 重建镜像 | ✅ | ❌ | ❌ |
| 预估工作量 | 0.5–1 天（含测试与端到端） | 1 小时 | 2–3 天 |

**结论：选 A。** B 的「今天就能上线」优势可以通过一个过渡动作吸收 —— 见 §7 的
分步实施：先落 A 的代码与单测，端到端验证后一次发布；若需要立即止血，可临时用 B
改调用点（一行改动、可随时回滚），A 合入后再改回 `$let` 形式验证一致性。

---

## 4. 方案 A 的实现设计

### 4.1 数据结构

在 `_AggregationCompiler.__init__()`（1107 行）新增：

```python
self._let_scopes: list[dict[str, Any]] = []   # 编译期变量作用域栈
self._let_depth = 0                            # 防自引用无限递归
```

栈而不是单个 dict：`$let` 可嵌套，内层变量遮蔽外层同名变量（与 MongoDB 一致）。

### 4.2 字符串分支：先判 `$$`，再判 `$`

`_expr_json()` 的字符串分支（1372 行）改为：

```python
if isinstance(node, str):
    if node.startswith("$$"):
        return self._var_sql(node[2:])
    if node.startswith("$"):
        ...原有字段路径逻辑不变...
```

**顺序不可颠倒**：`startswith("$")` 会吃掉 `$$` 前缀，这正是 §1.2 的静默 NULL 缺陷。

### 4.3 变量求值：每次引用就地重编译

```python
def _var_sql(self, name: str) -> str:
    if name == "ROOT":
        return "doc"
    if name == "NOW":
        return "to_jsonb(now())"
    for scope in reversed(self._let_scopes):
        if name in scope:
            return self._expr_json(scope[name])   # 关键：每次引用重新编译
    raise PgCompatUnsupported(f"未定义的聚合变量 {name!r}（$${name}）")
```

**为什么必须重编译而不是缓存 SQL 文本**：变量定义里可能含字面量（本例的 `""`），
编译时会产生 `_p()` 占位符。若缓存文本并在两个引用点复用，SQL 里出现 2 个 `%s`
而 `params` 只追加 1 个 → psycopg 报参数个数不符，或静默把值绑到别的占位符上
（`_stage_group` 的 docstring 第 2 条与 `_num()` 注释记录的都是这个坑）。

重编译的代价：变量表达式在 SQL 文本里重复出现，PG 会重复求值。本例是
`COALESCE(NULLIF(doc #> '{user_request_id}', 'null'::jsonb), '""'::jsonb)`，
纯表达式、无副作用，成本可忽略。

### 4.4 `$let` 算子本身

`_op_json()`（1432 行）在 `$cond` 分支附近新增：

```python
if op == "$let":
    if not isinstance(arg, Mapping) or "in" not in arg:
        raise PgCompatUnsupported("$let 需要 {vars, in}")
    variables = arg.get("vars") or {}
    if not isinstance(variables, Mapping):
        raise PgCompatUnsupported("$let 的 vars 需为映射")
    if any(str(key).startswith("$") for key in variables):
        raise PgCompatUnsupported("$let 的变量名不得以 $ 开头")
    if self._let_depth >= 20:
        raise PgCompatUnsupported("$let 嵌套/自引用过深")
    self._let_depth += 1
    self._let_scopes.append(dict(variables))
    try:
        return self._expr_json(arg["in"])
    finally:
        self._let_scopes.pop()          # 必须 pop：出错时不能污染后续表达式
        self._let_depth -= 1
```

要点：

- **变量定义在栈内才可见**：`_var_sql()` 在栈内调用 `_expr_json(定义)`，因此同一
  `$let` 内后定义的变量可以引用先定义的变量，与 Mongo 一致。
- **自引用**（`vars: {a: "$$a"}`）会无限递归 → 用 `_let_depth` 兜底 raise，而不是让
  Python 抛 `RecursionError`（后者消息对使用者无意义）。
- **`$let` 的位置无关**：因为 `_op_json()` 被所有表达式位置共用，`$group._id`、
  `$group` 累加器内部（`{"$sum": {"$let": ...}}`）、`$project` 都会自动支持，无需
  逐阶段处理。
- `$sort` 不经过 `_expr_json()`，天然不支持 `$let` —— 不需要额外处理。

### 4.5 明确不做的优化

不做「把 `$let` 的变量提升成 CTE 列」。理由：`_stage_group()` 的两步 CTE 已经把
key 表达式的位置固定（第一步 `GROUP BY 1`，第二步 `jsonb_set` 链），变量提升需要
把表达式从「文本片段」变成「列引用」，等于重写编译器的返回契约（`_expr_json()`
返回 `str`），影响面远超本次缺陷。

---

## 5. 改动清单

| # | 文件 | 改动 |
|---|---|---|
| 1 | `services/admin-api/app/core/pg_compat.py` | `__init__` 加作用域栈；`_expr_json()` 字符串分支先判 `$$`；新增 `_var_sql()`；`_op_json()` 新增 `$let` 分支 |
| 2 | `services/admin-api/tests/test_pg_compat.py` | 新增 7 项纯逻辑单测（见 §6.1） |
| 3 | `scripts/pg/verify_mongo_pg_diff.py` | `PIPELINES` 加 1 条 `$let` 用例（11 → 12） |
| 4 | `services/chat-api/app/core/pg_compat.py`、`services/document-parser/app/core/pg_compat.py` | **不手改**，`python3 scripts/pg/sync_pg_compat.py` 机械生成 |
| 5 | `docs/mongo-to-panweidb-migration-plan.md` | §5.4 未覆盖表删除/修正口径；R2 能力表（466 行）表达式列表补 `$let`；补一句「`$let` 曾是盘点遗漏项」 |
| 6 | `.specify/memory/session-log/YYYY-MM-DD.md` | 当日记录（按项目规约） |

**不做**：`$map` / `$filter` / `$reduce` / `$expr` / 窗口函数 / 修改任何业务调用点。

---

## 6. 验收口径

### 6.1 纯逻辑单测（`services/admin-api/tests/test_pg_compat.py`）

1. `test_aggregation_let_expands_inline` — 用 `_request_group_id_expr()` 原样管道编译：
   断言 SQL 含两处 `COALESCE`、`CASE WHEN`、`request_id` 回退分支。
2. `test_aggregation_let_placeholder_count_invariant` — 同上断言
   `sql.count("%s") == len(compiler.params)`（**本缺陷的核心不变量**）。
3. `test_aggregation_let_nested_scope_shadows` — 嵌套 `$let` 内层同名变量覆盖外层。
4. `test_aggregation_let_sibling_variables` — 同 `$let` 内 `b` 的定义引用 `$$a`。
5. `test_aggregation_let_undefined_variable_fails_loudly` — `$$missing` 抛
   `PgCompatUnsupported`（**防止退化回静默 NULL**）。
6. `test_aggregation_let_self_reference_fails_loudly` — 自引用抛错而非
   `RecursionError`。
7. `test_aggregation_let_inside_accumulator` — `{"$sum": {"$let": ...}}` 可编译。

跑法：`cd services/admin-api && venv/bin/python -m pytest tests/test_pg_compat.py -q -o addopts=''`

### 6.2 差分测试（真库）

`python3 scripts/pg/verify_mongo_pg_diff.py ...` → 12/12 一致（原 11 条不得回退）。
新增用例：

```python
("group-let-request-group-id", "token_usage_logs", [
    {"$match": {}},
    {"$group": {
        "_id": {"$let": {
            "vars": {"userReq": {"$ifNull": ["$user_request_id", ""]}},
            "in": {"$cond": [{"$ne": ["$$userReq", ""]}, "$$userReq", "$request_id"]},
        }},
        "calls": {"$sum": 1},
    }},
]),
```

注意：该用例只有在库中同时存在「`user_request_id` 非空」与「为空」两类文档时才
真正验证回退分支；否则只验证 SQL 可执行。造数据时按两类各至少 1 条。

### 6.3 三副本一致性

```bash
python3 scripts/pg/sync_pg_compat.py          # 生成
python3 scripts/pg/sync_pg_compat.py --check  # 必须 RC=0，输出两份「一致」
```

### 6.4 端到端

1. 单服务重建 chat-api（`docker compose build chat-api` + `up -d --no-deps --no-build chat-api`，见项目既有口径）。
2. `GET /askai-api/api/v1/token-usage?userId=…&tenantId=…` → **200**。
3. 数值核对：`summary.total_calls` 与库里按「`user_request_id` 非空取之、否则 `request_id`」分组后的组数一致；`items` 条数与 `total`、`has_more` 自洽。
4. 用户端「用量统计」页渲染出数据（UI 首屏需等约 3 秒再读 DOM）。

### 6.5 回归

- `services/admin-api` 的 `tests/test_pg_compat.py` 全绿（现有 93 项 + 本次 7 项）。
- `services/chat-api` 的 `tests/token_usage/` 与 `tests/scheduled_tasks/` 全绿。
- admin-api 的 `analytics/token-usage`（走另一条路径，当前正常）不得因本次改动出现变化 —— 它不经过 `$let`，属于「不该被影响」的对照项。

---

## 7. 实施顺序（建议）

1. **代码 + 单测**（admin-api 侧，本机可跑，不依赖真库）→ 6.1 全绿。
2. **同步三副本** → 6.3 通过。
3. **差分**（需 Mongo 与 PanWeiDB 都在的环境）→ 6.2 12/12。
4. **端到端**：本地 test 栈重建 chat-api → 6.4 四条全过。
5. **文档**：迁移文档 §5.4 + 能力表；当日 session-log。
6. 提交（逐路径 `git add`），按需发布。

每步都可独立回滚；第 1–2 步不触碰业务代码，风险最低。

若需要比第 4 步更早止血：临时采用方案 B 改调用点（一行），端到端先跑通，等第 1 步
合入后改回 `$let` 形式再验一次 —— 两种写法应给出完全一致的分组结果，这本身就是
一次额外的语义校验。

---

## 8. 风险与回滚

| 风险 | 缓解 |
|---|---|
| 占位符/参数错位（本项目历史上已踩两次） | 每次引用重编译；单测断言 `%s` 计数 == 参数数；差分兜底 |
| `$$` 从静默 NULL 变显式 raise，若有隐藏使用点会由「错」变「报错」 | 全仓 `$$` 仅 2 处且都在本次 `$let` 内；这是契约要求的正确行为（057：未实现必须 raise） |
| 三副本漂移 | 只改 admin-api，另两份用脚本生成，CI 的 `--check` 守卫 |
| 远端 `pg_compat` 早已漂移 | 本次改动会扩大漂移面；发布到离线远端时需用 `build-remote-offline.sh chat-api` 一并重建（属独立待定事项，不阻塞本地） |
| 变量表达式重复求值带来额外开销 | 表达式为 `COALESCE`/字段读取，无副作用；单次请求管道规模在 `token_usage_logs` 上可忽略 |

**回滚**：回退 `pg_compat.py`（+ 重新 sync）+ 回退文档，纯读接口恢复为 500，无数据
影响、无迁移需求。

---

## 9. 遗留（本设计不覆盖）

- `$map` / `$filter` / `$reduce`：当前调用点为 0，但一旦使用会以同样方式 500，且它们的
  `$$this` / `$$value` 隐含变量与本次作用域栈同源 —— 未来实现时可直接复用
  `_let_scopes`（把 `$$this`/`$$value` 压栈即可）。这是本次设计顺带留下的扩展点。
- `$group._id` 为 NULL（字段缺失且无 `$ifNull` 兜底）时，`jsonb_set(..., NULL, true)`
  与 Mongo 的 null 分组行为是否一致，属既有偏差，不在本次范围。

---

## 落地记录（2026-11-27）

按方案 A 实现在兼容层，调用点零改动：

- `_AggregationCompiler` 新增 `_let_scopes`（作用域栈，存**原始表达式**）与 `_let_depth`；
  `_op_json` 新增 `$let` 分支，`try/finally` 保证出栈，嵌套上限 `_LET_MAX_DEPTH = 20`。
- `_expr_json` 的字符串分支改为**先判 `$$` 再判 `$`** —— 顺序是此前 `$$x` 静默成
  `(doc #> '$x')` 的根因。新增 `_var_sql()`：`$$ROOT`/`$$CURRENT` → `doc`、
  `$$NOW` → `to_jsonb(now()::text)`、其余按作用域自内向外查，未定义即
  `PgCompatUnsupported`。
- 变量每次引用**就地重编译**，不缓存 SQL 文本；否则 `%s` 会多于 `params`。
  真实用例的产物是 3 个占位符 + 3 个 `""` 参数，与此前手推一致。

验证：

- `services/admin-api/tests/test_pg_compat.py` **101 passed**（新增 8 项：就地展开、
  内层可见外层、出栈后不可见、系统变量、未定义变量、参数畸形、嵌套上限、
  token-usage 占位符对齐）。
- `scripts/pg/sync_pg_compat.py` 同步 chat-api / document-parser 副本，`--check` 一致。
- `scripts/pg/verify_mongo_pg_diff.py` 新增 `group-let-var-and-cond`（11 → 12 条）。
- panweidb 实跑（临时表，零业务数据）：有值归并 2 条、空串回落、缺字段回落三种分支
  结果与 Mongo 语义一致。
- 端到端：重建 chat-api 后 `GET /askai-api/api/v1/token-usage` 由 500 → **200**。
