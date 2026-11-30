# 027-R3 批次 A/B 扁平化产物

在 r3（2026-10-16 那批 44 表 / 452 键）之外，按 `docs/027-r3-relational-four-tables-plan.md`
的扁平化口径继续收敛的一批字段，已**在 ServBay PostgreSQL（`cooper` 库 `public` schema）实际执行**。

- 生成器：[`gen_batch_ab.py`](./gen_batch_ab.py)（SQL 三件套 + `batch_ab_spec.json`）
- 映射补丁器：[`apply_column_map.py`](./apply_column_map.py)（改 `app/core/column_map.py` 三副本）
- 表清单来源：`$PI_SCRATCH_DIR/p12.json`（第一轮扫描：P1 73 表/390 字段、P2 38 表/89 字段）与
  `types.json`（值形态抽样），选字段时优先「高频筛选/排序键 + 值形态单一 + 无写入二义」。

## 1. 规模

| 项 | 数量 |
| --- | --- |
| 表 | 19（批次 A 12 + 批次 B 7） |
| 扁平化列 | 101（其中 8 个列名在 r3 已存在且类型一致，仅补映射） |
| 新增索引 | 35（`ab_` 前缀，唯一 5 条 + 复合 30 条） |
| `COLUMN_MAP` 变化 | 44 → **60** 表（新增 16 表块 + 3 表补键），452 → **553** 键 |
| `COLUMN_TYPES` 变化 | 169 → **237** 列名 |

批次 A（只写审计/日志类，写入侧形态单一）：`admin_refresh_tokens`、`memories`、
`position_role_audit_logs`、`system_audit_logs`、`enterprise_tool_audit`、`gate_events`、
`kernel_event_inbox`、`kernel_event_projections`、`enterprise_action_receipts`、
`token_usage_logs`、`admin_login_challenges`、`end_user_sessions`。

批次 B（会话/调度/运行时，含时间列）：`admin_sessions`、`scheduled_jobs`、
`scheduled_job_runs`、`runtime_profile_versions`、`agent_kernel_bindings`、
`runtime_profile_audit`、`autonomy_matrix`。

## 2. 类型依据（按实测值形态定，不看字段名猜）

- `token_usage_logs.start_time` / `end_time` → **BIGINT**：实测 13 位 epoch 毫秒整数，
  不是 ISO 时间戳，落 `TIMESTAMPTZ` 会强转失败。
- `position_role_audit_logs.target_id` → **TEXT**：int 形态仅 74%，其余是 hex id。
- `memories.workspace_id` / `org_id` **跳过**：99.1% 是空字符串、`ndistinct=1`，无信息量。
- `admin_sessions.last_activity_at` **暂缓**（见 §4）。
- 其余 TEXT/BOOLEAN/INTEGER/TIMESTAMPTZ 按 `CAST_GUARD` 的形态正则判定，非法值跳过。

回填的 `TIMESTAMPTZ` 有两条语句：ISO 形态（`^\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}`）与
epoch 秒形态（`^\d{10}(\.\d+)?$`，`TIMESTAMPTZ '1970-01-01 00:00:00+00' + v * INTERVAL '1 second'`）。
`admin_sessions.expires_at` 有 5 行是 float epoch（如 `1794568658.39445`），靠第二条补齐。

## 3. 执行记录（2026-11-30，ServBay PostgreSQL 18.7 / `cooper@127.0.0.1:5432`）

```bash
python3 gen_batch_ab.py                       # columns: 101 tables: 19 indexes: 35
psql ... -v ON_ERROR_STOP=1 -1 -f 01_add_columns.sql   # exit=0
psql ... -v ON_ERROR_STOP=1 -1 -f 02_backfill.sql      # exit=0
psql ... -v ON_ERROR_STOP=1 -1 -f 03_indexes.sql       # exit=0
python3 $PI_SCRATCH_DIR/verify_sql.py
# 列缺失: 无 / 类型不符: 无 / 索引缺失: 无 / 回填残差: 0 / 列总数: 101 索引数: 35
python3 apply_column_map.py                   # 新增表 16、键 101、列名 68；三副本 md5 一致
```

三个 SQL 都是**可重跑**的：`ADD COLUMN` 用 DO 块查 `information_schema`、`CREATE INDEX`
用 DO 块查 `pg_indexes`（openGauss A 模式无 `IF NOT EXISTS`）；回填只填 `IS NULL` 且带形态正则。
重跑一次输出 `新增表 0、键 0、列名 0`、md5 不变（幂等已验证）。

`column_map.py` 三副本：（admin-api 为源，`sync_pg_compat.py` 不管这个文件，靠复制同步）

```
6041f3c80a7b4aa39da9ff94ea47ee5e  →  f7cc2ae9219f3bc4e67b34b07f9266d9   (60 表 / 237 类型)
```

冒烟（真实 `get_db()` + `PgCollection`，不是裸 psql）：

```
admin_refresh_tokens  行=335  按 token_id=4014afd2-…    命中=True 值一致=True
memories              行=350  按 memory_id=ee1bf3f9…     命中=True 值一致=True
system_audit_logs     行=407  module_label 过滤         命中=True
scheduled_jobs        行=2    schedule_kind='weekly'    命中=True 值一致=True
memories 读回键数=20（doc 兜底路径未被破坏）
EXPLAIN：Index Scan using ab_sal_module (tenant_id, module_label)
```

回填覆盖率：101 列合计 **20,797** 个非空值（19 表共 4,805 行）；`verify_sql.py` 复核
`列缺失: 无 / 类型不符: 无 / 索引缺失: 无 / 回填残差: 0 / 列总数: 101 索引数: 35`，
`pg_indexes` 里 `ab\_%` 索引 35 条与 spec 一致。

回归（本轮改动范围内）：

```bash
cd services/admin-api && ./venv/bin/python -m pytest tests/test_pg_compat.py -q -o addopts=''
# 106 passed —— 其中 test_column_map_invariants 断言 44 → 60 表；
# test_insert_one_without_mapping_keeps_original_sql 的"无映射表"样例由
# end_user_sessions 改为 audit_events（前者已进批次 A 映射）。
./venv/bin/python -m pytest tests/test_security_session_timeout.py tests/test_token_lifecycle.py -q -o addopts=''
# 47 passed —— 覆盖 admin_sessions 的 doc 读路径（last_activity_at 仍读 doc）。
```

## 4. 暂缓项

**`admin_sessions.last_activity_at` 暂不扁平化。** 写入侧存在两条互相冲突的路径：

- `services/admin-api/app/middleware/timeout.py:83` 写 epoch 整数；
- `services/admin-api/app/repositories/admin_session_repository.py:92` 写 `datetime.now()`。

无论该列定 `BIGINT` 还是 `TIMESTAMPTZ`，总有一条路径的 `%s::<type>` cast 会失败并 500。
读侧 `app/security/session_timeout.py:58` 的 `epoch_seconds()` 两种形态都兼容，故继续读 doc 安全。
处理顺序应是：先统一写入侧（建议一律写 epoch 秒），再纳入扁平化。

该列已随本轮建过又删除，删除命令已执行：

```sql
ALTER TABLE public."admin_sessions" DROP COLUMN IF EXISTS "last_activity_at";
```

（既有 `admin_sessions_last_activity_at_idx` 是 `(doc #> '{last_activity_at}')` 表达式索引，
不引用该列，不受影响，故保留。）

未做：批次 C（027 之后新增的 17 张表 / 94 字段），以及 P1/P2 中值形态多义或
`ndistinct=1` 的字段。旧 `doc #>` 表达式索引一律保留，新列索引与之并存。

## 5. 回滚

前置备份：`pg_dump -Fc` 全量快照 19 张表（8.1MB），落在**会话临时目录**
`$PI_SCRATCH_DIR/pre_batch_ab.dump`。该目录随会话结束删除，需长期保留请先另存。

回滚顺序（由 `batch_ab_spec.json` 逐条生成，倒序执行）：

```bash
# 1) 索引：每个 indexes[].name 一条
psql ... -c 'DROP INDEX IF EXISTS public."ab_sal_module";'   # … 共 35 条
# 2) 列：每个 tables[表] 里的 column 一条（DROP COLUMN 会连带删掉该列上的索引）
psql ... -c 'ALTER TABLE public."system_audit_logs" DROP COLUMN IF EXISTS "module_label";'
# 3) 代码：column_map.py 回退
git checkout services/{admin-api,chat-api,document-parser}/app/core/column_map.py
```

需要整库级恢复时用备份：

```bash
/Applications/ServBay/bin/pg_restore -h 127.0.0.1 -p 5432 -U cooper -d cooper \
  --data-only --table=<表名> pre_batch_ab.dump
```

一轮生成回滚清单：

```bash
python3 - <<'PY'
import json
s = json.load(open("batch_ab_spec.json"))
for i in s["indexes"]:
    print('DROP INDEX IF EXISTS public."%s";' % i["name"])
for t, rows in s["tables"].items():
    for r in rows:
        print('ALTER TABLE public."%s" DROP COLUMN IF EXISTS "%s";' % (t, r["column"]))
PY
```

## 6. 已知基线（不是本轮引入）

`python3 scripts/pg/sync_pg_compat.py --check` 报 chat-api / document-parser 的
`app/core/pg_compat.py` 漂移（admin-api 有 2026-11-30 的 `numeric(38,10)` 修复未同步，
75 行 diff）。这两个文件本轮**未改动**（`git diff` 为空），属并行会话的在途工作，
按 AGENTS.md 的会话纪律不动；本轮的 `column_map.py` 三副本由 `apply_column_map.py` 自行同步并校验。

## 7. 下一轮候选（复查结论）

批次 A/B 落地后按 r3 口径重新扫了一遍全库，产物在：

- [`scan_next_round.py`](./scan_next_round.py)：扫描器（解析方案 §3 决策 + 逐 key 统计值形态）
- [`next-round-report.md`](./next-round-report.md)：分档表格（自动生成，勿手改）
- [`next-round-scan.json`](./next-round-scan.json)：机器可读明细（1136 个 (表,key) 记录）
`next-round-scan.json` 的 `samples` 字段已脱敏（原始样本含真实员工邮箱/工号，2652 个值全部替换为
`<redacted>`，保留数组长度供形态判断）；统计量、`shape`、`suggested_type`、`decision` 均未改动，
需要原始样本时本地重跑 `scan_next_round.py` 即可。
结论：还剩 **249 个字段 / 65 张表**可继续扁平化（档1 73 有 doc 表达式索引证据、
档2 103 高频、档3 73 中频），另有 185 个不建议（嵌套 104 / 空值 69 / 大文本 10 / 形态混杂 2）、
183 个待定（低频或低基数）。其中 135 个属"高价值"（`nd>=3` 且覆盖 ≥80%），涉及 45 张表。
`admin_sessions.last_activity_at` 在档1 里但属 §4 的暂缓项，不随后续批次立刻处理。

## 8. 后续：批次 C 已落地

批次 C 吃掉了这批结论里的第一刀——档1 全部 + 档2/档3 的时间与数值字段，
共 **103 列 / 48 表 / 55 索引**（唯一 9），同日建列、回填、建索引并打 `COLUMN_MAP` 补丁
（60 → 78 表）。产物与执行记录见 [`../batch-c/README.md`](../batch-c/README.md)，
清单见 [`../batch-c/batch_c_spec.json`](../batch-c/batch_c_spec.json)。

剩余 146 个可落地字段几乎全是 `TEXT`（档1 的字符串键 + 档2/3 高频字符串），留作批次 D。
`admin_sessions.last_activity_at` 仍是暂缓项（§4），本轮两批判入都没碰它。
