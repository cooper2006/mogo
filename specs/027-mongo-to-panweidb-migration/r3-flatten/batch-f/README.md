# 批次 F：收敛「待定」档 + 修复 `organizations.name` 映射缺陷

前四批（A/B/C/D/E）取的是第三轮复查里 `grade` 以「档1/档2/档3」开头的
**候选池**（154 条，已全部落地）。本批处理复查队伍里剩下的两组 ——
「不建议」（192 条）、「待定」（195 条）、4 张 `bw_probe*` 测试残留表，
以及复查报告 §8.2 / §8.3 留下的**人工判定项**。

本批**只落地其中 23 列**：22 条来自「待定」档里通过客观判据的子集，
1 条是 `organizations.org_name`（人工补充项）。其余 364 条给出**不落地的
分类理由**，不是遗漏。

产物：

| 文件 | 内容 |
| --- | --- |
| `build_batch_f.py` | 生成器（判据 + 跳过原因 + 未落地统计，可复算） |
| `01_add_columns.sql` | 23 条 DO 块加列（openGauss A 模式无 `ADD COLUMN IF NOT EXISTS`） |
| `02_backfill.sql` | 23 条 doc→列回填（带形态正则，异形值跳过而非整条失败） |
| `03_fix_organizations_name.sql` | `organizations.name` 被别名占用后的值修复 |
| `batch_f_spec.json` | 清单 + 跳过项 + 改型 + 未落地统计 |
| `README.md` | 本文件 |

---

## 1. 落地清单（10 表 23 列，索引 0）

| 表 | 列（类型） | 来源 |
| --- | --- | --- |
| `admin_model_instances` | `max_context_tokens` INTEGER | 待定档 |
| `capability_assets` | `a2a_exposed` BOOLEAN、`display_name`、`endpoint`、`kind`、`method`、`name`、`state`、`status`、`version`（均 TEXT） | 待定档（9 条） |
| `document_jobs` | `main_id` TEXT（doc key 仍是 `mainId`） | 待定档 |
| `end_user_position_roles` | `is_primary` BOOLEAN | 待定档 |
| `end_users` | `org_name`、`source`、`space_type` TEXT | 待定档 |
| `kernel_event_projections` | `v` INTEGER | 待定档 |
| `knowledge_directories` | `_seed` TEXT | 待定档 |
| `memories` | `summary_refresh_days` INTEGER | 待定档 |
| `organizations` | `org_name` TEXT | **人工补充**（见 §3） |
| `runtime_profile_versions` | `provider_id`、`provider_name`、`provider_type`、`schema_version` TEXT | 待定档 |

回填合计 **1,884 个非空值**，23 列全部有值（无「加了列仍全空」的项）。
最大的三处：`kernel_event_projections.v` 1,248、`memories.summary_refresh_days` 313、
`capability_assets.*` 各 19。

**改型 1 处**：`capability_assets.version`，扫描推断 `INTEGER`（当前值都是单数字），
但 `COLUMN_TYPES["version"]` 已注册为 `TEXT`（`skills.package_version` 等沿用）。
按 r3 §8.1「按已注册类型落列」执行，不丢字段。

**camelCase 落列 1 处**：`document_jobs.mainId` → `main_id`（`snake()` 拆驼峰）。
`document_jobs` 已有 `document_id`、`job_id`，不含 `main_id`，无冲突。

---

## 2. 192「不建议」与 195「待定」的处置结论

两组都**不是**「本该扁平化但漏了」，判据本身就在说「不值得」。逐档给出可复算理由
（统计口径与 `build_batch_f.py` 的 `carried` 字段一致，可直接重跑核对）：

### 2.1 「不建议」192 条：全部保持 JSONB

| 子类 | 条数 | 为什么不落列 |
| --- | --- | --- |
| `shape == nested`（object / array） | 107 | 规划文档 §8.A 明确：嵌套结构保留 JSONB，不产出列。扁平化会让一对多关系退化成 JSON 字符串，反而更难查 |
| `shape == empty`（全 `null` 或全空串） | 73 | 落列后仍全空，无数据可迁。例如 `admin_model_instances.api_secret_encrypted`、`agent_kernel_bindings.device_id` |
| `不建议（大文本）` | 10 | 值域 1.4 KB – 2 MB：`memories.content`/`l2_raw`（2 MB）、`skill_packages.archive_base64`（577 KB）、`skills.skill_markdown`（39 KB）、`enterprise_action_receipts.result_json`（64 KB）、`token_usage_logs.prompt`（2 KB）等。这类是 JSON blob / 二进制归档 / 长文档，留在 doc 里按需读取；落 TEXT 列只增加行宽，换不来查询能力（openGauss 对 TEXT 的 `LIKE` 也不走 btree） |
| `shape == mixed` | 2 | `end_users.primary_org_id` 同一列混存两套 id 体系（数字组织码 `10000` 与 32 位 hex id），`memories.summary_generated_at` 恒为 `0`。扁平化会把「值域本身不一致」这个事实固化成列类型，以后更难发现 |

小计 107 + 73 + 10 + 2 = **192**，对上复查报告的 `grade_count["不建议"]`。

### 2.2 「待定」195 条：22 条落地，173 条保持 JSONB

落地判据（三条同时满足，写进 `build_batch_f.py::is_d1`）：

```
grade == '待定（低频/低基数）'
且 coverage == 1.0        # 每行都有 → 是稳定业务属性，不是可选扩展
且 total_rows >= 9        # 表规模（≤8 行的极小表在批次 E 已收过 P3）
且 shape not in (nested, mixed, empty)
```

| 去向 | 条数 | 理由 |
| --- | --- | --- |
| 落地 | 22 | 见 §1 清单 |
| 表 ≤ 8 行 | 133 | 表本身只有 1–8 行（典型 1 行配置表）。加列与留 doc 的查询代价相同，却要长期维护回填和映射 |
| 覆盖率 < 100% | 37 | 可选扩展字段，多数行没有该键。落列后大量 NULL，且说明写入方并未稳定使用它 |
| `bw_probe*` 表 | 3 | 见 §5 |

小计 22 + 133 + 37 + 3 = **195**，对上 `grade_count["待定（低频/低基数）"]`。

> 「表 ≤ 8 行」这条不是纯粹的行数审美：批次 E 已经收了 89 条 P3（全是 2–8 行表），
> 当时判据是「无 `doc #>` 索引证据 + 有信息量」。本批对更弱的「待定」档沿用同一尺度，
> 避免把 1 行配置表的每个开关都拆成列。

---

## 3. `organizations.name`：报告的判断不成立，这是**数据缺陷**而非「补映射」

复查报告 §8.3 写的是「库内已有 `name` 列、3/3 行有 doc 值，属补映射（无需加列）」。
落地前实测推翻了它：

```
COLUMN_MAP["organizations"]["org_name"] == "name"   # 语义别名
```

即 `org_name` 被别名到了 `name` 列。而 doc 里两个键**同时存在且值不同**：

| id（尾 6 位） | `doc.name` | `doc.org_name` | 修复前 `name` 列 |
| --- | --- | --- | --- |
| `…36fd3` | BONC 集团总部 | BONC | BONC |
| `…63506` | *(无)* | BOND | BOND |
| `…3d4c8` | *(无)* | 移动客户部 | 移动客户部 |
| `…80669` | 华南区域分公司 | BONC | BONC |
| `…95a4` | 海外业务事业部 | BONC | BONC |

`doc.name` 是机构全名，`doc.org_name` 是所属机构简称。因为读路径是「**列覆盖 doc**」
（`test_read_path_merges_columns_over_doc`），前端 `_public` 读 `doc.get("name")`
拿到的一直是简称 —— 3 行显示成 `BONC` 而不是「BONC 集团总部」。

若只按报告补一条 `"name": "name"` 映射，会得到**两个 doc key 指向同一列**，
整份替换时生成 `SET "name" = %s, "name" = %s`，PostgreSQL 直接报
`multiple assignments to same column`。所以正确修法是三步：

1. `01_add_columns.sql`：给 `organizations` 加独立 `org_name TEXT` 列；
2. `02_backfill.sql`：`org_name` 回填 5 行；
3. `03_fix_organizations_name.sql`：把 `name` 列修正为
   `COALESCE(doc->>'name', doc->>'org_name')`，并把映射改成
   `"name": "name"` / `"org_name": "org_name"`。

用 `COALESCE` 而不是直接 `doc.name` 的原因：`…63506`、`…3d4c8` 两行是早期数据，
只有 `org_name` 没有 `name`，回退后显示值与修复前一致，不制造新的空值。

修复后读路径合成（`_column_value_to_doc` + 列覆盖 doc）：

```
name=BONC 集团总部      org_name=BONC
name=BOND              org_name=BOND
name=移动客户部          org_name=移动客户部
name=华南区域分公司       org_name=BONC
name=海外业务事业部       org_name=BONC
```

`test_pg_compat.py::test_column_map_invariants` 里原本钉着
`COLUMN_MAP["organizations"]["org_name"] == "name"`（正是这条缺陷的化石），
已改为断言两个键各自独立并附注释。

---

## 4. 7 处「别名差」逐条判定：7 处全部保留新列

复查报告 §8.2 列出 7 处「doc key 与该表已有列疑似同义」，本批逐条查库比对
（`count(*) filter (where doc->>'k' = col::text)` vs 两侧都有值但不等的行数）：

| # | doc key | 疑似同义列 | 实测 | 判定 |
| --- | --- | --- | --- | --- |
| 1 | `admin_accounts.org_name` | `name` | `org_name` = BOND/平台控制台/移动客户部；`name` = 管理员/admin/庄斯涵；相同 **0/5** | 语义独立（所属组织 vs 账号显示名）→ 保留 |
| 2 | `admin_accounts.role_name` | `name` | 角色名 vs 账号名，相同 **0/6** | 独立 → 保留 |
| 3 | `skills.skill_type` | `type` | **7/7 完全相同**（`expert_package` / `ordinary`） | 同义双写，但**不能并映射**：两个 doc key 指向同列会让整份替换生成 `SET "col" = %s, "col" = %s` 报 `multiple assignments` → 保留两列 |
| 4 | `admin_model_instances.health_status` | `status` | `health_status` = healthy/unknown；`status` = active；相同 **0/14** | 独立（健康态 vs 启用态）→ 保留 |
| 5 | `external_search_configs.health_status` | `status` | `health_status` = failed/untested；`status` 列全空 | 独立（健康态 vs 配置态）→ 保留 |
| 6 | `tenants.admin_username` | `name` | admin/admin_bond vs BONC/客户服务部；相同 **0/3** | 独立（管理员账号 vs 租户名）→ 保留 |
| 7 | `agent_kernel_bindings.replaces_binding_id` | `binding_id` | 31 行有值，与自身 `binding_id` 相同 **0/31** | 独立（指向被替换的旧绑定 vs 自身 id）→ 保留 |

第 3 条值得单说：`skills` 7/7 同值是**巧合或双写**，不是别名证据 ——
同样两个键在 `user_skills` 上 4 行里只有 1 行同值、3 行不同（`skill_type` 与 `type`
在该表承载不同含义）。加上写路径的 `multiple assignments` 硬约束，
「判定为别名然后并映射」这条路在本仓库**走不通**，除非改 `pg_compat` 的写路径。

结论：**7 处一条都不用 DROP，无需改动**。这也是本批 `indexes`/`skipped` 里没有
别名调整项的原因。

---

## 5. `bw_probe*` 4 张测试残留表：已按授权 DROP

| 表 | 行数 | doc 键 | 处置 |
| --- | --- | --- | --- |
| `bw_probe2` | 2 | `_id`(基础键)、`v`(档3) | DROP |
| `bw_probe3` | 2 | `_id`、`v`(档3)、`replaced`(待定) | DROP |
| `bw_probe_dbg` | 2 | `_id`、`v`(档3)、`replaced`(待定) | DROP |
| `bw_probe_dbg2` | 2 | `_id`、`v`(档3)、`replaced`(待定) | DROP |

扫描里共 **11 条**记录（基础键 4 + 档3 的 `v` 4 + 待定档的 `replaced` 3）。
它们不是业务表，是历史调试留下的探针表；分级标 `X`，批次 A–F 一律跳过加列。

**处置记录（2026-12-02）**：AGENTS.md 禁止自行删除对象，本批先登记、再向用户确认；
获得明确授权后执行 DROP。表数 **176 → 172**，`information_schema` 里 `bw_probe%` 残留 0。

```
DROP TABLE IF EXISTS public."bw_probe2", public."bw_probe3",
                     public."bw_probe_dbg", public."bw_probe_dbg2";
```

删除前快照（四表结构一致：`id text, tenant_id text, doc jsonb, created_at timestamptz,
updated_at timestamptz`，各 2 行，内容为纯探针值，无业务数据）：

| 表 | 行 |
| --- | --- |
| `bw_probe2` | `{"v": 1, "_id": "a"}`、`{"v": 3, "_id": "b"}` |
| `bw_probe3` | `{"v": 99, "_id": "p-2", "replaced": true}`、`{"v": 9, "_id": "p-9"}` |
| `bw_probe_dbg` | `{"v": 99, "_id": "q-2", "replaced": true}`、`{"v": 9, "_id": "q-9"}` |
| `bw_probe_dbg2` | `{"v": 99, "_id": "r-2", "replaced": true}`、`{"v": 9, "_id": "r-9"}` |

如需恢复，重建上面 4 条 DDL 并按快照回填即可（这 4 表不含任何业务数据）。

---

## 6. 索引：批次 E 的 128 列 + 本批 23 列，一次都不建

两批共用同一条理由：**没有真实查询证据**。

- 批次 E 的判据本身就含「无 `doc #>` 表达式索引」+ 表规模 ≤ 251 行；
- 本批「待定」档的定义就是「低频」，`kernel_event_projections.v`（1,248 行、nd=1）
  虽然行数够，但它是每次投影写的版本号，没有按它过滤的查询。

r3 规划 §8.B 要求「按查询热度建索引，不要为建而建」。真出现慢查询时按下面模板补
（前缀 `bf_`，与 `ab_`/`bc_`/`bd_`/`be_` 区分）：

```sql
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_indexes
                 WHERE schemaname = 'public' AND indexname = 'bf_ca_status') THEN
    CREATE INDEX bf_ca_status ON public."capability_assets" ("status");
  END IF;
END $$;
```

`kernel_event_projections.v`、`memories.summary_refresh_days` 这类**数值型**列若将来
用于范围筛选，优先考虑 `btree`；`_seed`、`main_id` 这种内部标记不必建索引。

---

## 7. 验证结果（全部实跑）

| 检查 | 结果 |
| --- | --- |
| `01` + `02` + `03` 执行 | `ON_ERROR_STOP=1` 通过；`information_schema.columns` **1702 → 1725**（+23） |
| `verify_batch_c.py batch-f/batch_f_spec.json` | 列缺失 0 / 类型不符 0 / 索引缺失 0 / 唯一索引重复 0 / **回填残差 0** |
| 逐列读路径冒烟 | **23/23 一致**（`_column_value_to_doc` 转回 doc 形状后与 `doc->>'key'` 相等；BOOLEAN 按 `lower()` 比文本表示） |
| `organizations` 读路径合成 | 5/5 行 `name` 为机构全名、`org_name` 为所属机构 |
| `COLUMN_MAP` 一致性 | 三副本 **87 表 / 827 键 / 377 类型**，md5 `5dc5444e15391a3ac3b34627fb386198` |
| 同列双 key 全库扫描 | **0 处**（防止 `multiple assignments` 的守卫） |
| admin-api 全量单测 | **1897 passed**（27.14s） |
| `tests/test_pg_compat.py` | **106 passed** |
| chat-api 4 个 pg_compat 文件 | **21 passed** |
| `deploy/tests/test_pg_compat_parity.py` | **23 passed** |
| `sync_pg_compat.py --check` | chat-api / document-parser 两副本一致 |
| `scripts/check-secrets.sh` | ✓ 未发现疑似密钥 |

冒烟脚本第一次跑出 2 处「不一致」（`capability_assets.a2a_exposed`、
`end_user_position_roles.is_primary`），原因是 BOOLEAN 列读回 Python `False`/`True`，
而 `doc->>'key'` 给的是小写文本 `'false'`/`'true'` —— 是**比较口径**问题，不是数据问题。
批次 E 没有 BOOLEAN 列，所以这个分支第一次被触发。按 `lower()` 对齐后 23/23 通过。

---

## 8. 回滚

`01` 加的 23 列可整批撤（顺序无关）：

```sql
ALTER TABLE public."admin_model_instances"      DROP COLUMN IF EXISTS "max_context_tokens";
ALTER TABLE public."capability_assets"          DROP COLUMN IF EXISTS "a2a_exposed", DROP COLUMN IF EXISTS "display_name",
                                                DROP COLUMN IF EXISTS "endpoint", DROP COLUMN IF EXISTS "kind",
                                                DROP COLUMN IF EXISTS "method", DROP COLUMN IF EXISTS "name",
                                                DROP COLUMN IF EXISTS "state", DROP COLUMN IF EXISTS "status",
                                                DROP COLUMN IF EXISTS "version";
ALTER TABLE public."document_jobs"              DROP COLUMN IF EXISTS "main_id";
ALTER TABLE public."end_user_position_roles"    DROP COLUMN IF EXISTS "is_primary";
ALTER TABLE public."end_users"                  DROP COLUMN IF EXISTS "org_name", DROP COLUMN IF EXISTS "source",
                                                DROP COLUMN IF EXISTS "space_type";
ALTER TABLE public."kernel_event_projections"   DROP COLUMN IF EXISTS "v";
ALTER TABLE public."knowledge_directories"      DROP COLUMN IF EXISTS "_seed";
ALTER TABLE public."memories"                   DROP COLUMN IF EXISTS "summary_refresh_days";
ALTER TABLE public."organizations"              DROP COLUMN IF EXISTS "org_name";
ALTER TABLE public."runtime_profile_versions"   DROP COLUMN IF EXISTS "provider_id", DROP COLUMN IF EXISTS "provider_name",
                                                DROP COLUMN IF EXISTS "provider_type", DROP COLUMN IF EXISTS "schema_version";
```

回滚 `03`（`organizations.name` 的值）**不能靠反向 SQL**，必须重算：把
`COLUMN_MAP["organizations"]["org_name"]` 改回 `"name"` 后执行

```sql
UPDATE public."organizations" SET "name" = doc->>'org_name';
```

即恢复「name 存简称」的旧行为。若要连 `"name": "name"` 映射一起去掉，还需同步
`services/{admin-api,chat-api,document-parser}/app/core/column_map.py` 三份
（用 `batch-ab/apply_column_map.py` 改会把已存在键当幂等跳过，必须手改）。
注意 `end_users.org_name`、`admin_accounts.org_name` 等**不受影响** —— 它们本来就是独立列。

降级期间 `column_map.py` 与库结构必须同进同退：只 DROP 列不改映射，读路径
`SELECT "org_name"` 会直接报列不存在。

---

## 9. 批次之后仍留待处理

| 项 | 数量 | 状态 |
| --- | --- | --- |
| 「不建议」档保持 JSONB | 192 | 本批已给分类理由，**结案** |
| 「待定」档保持 JSONB | 173 | 同上，**结案** |
| `bw_probe*` 4 表 | 4 表 / 11 键 | 已获授权 DROP（表数 176 → 172），快照留档见 §5，**结案** |
| 7 处别名差 | 7 | 逐条实测判为独立字段，**结案** |
| 批次 E 128 列 + 本批 23 列索引 | 151 列 | 无真实查询证据，维持不建；模板见 §6 |
| `skills.skill_type` ↔ `type` 收敛 | 1 | 受写路径 `multiple assignments` 限制，需改 `pg_compat` 写路径才能并；本批不动 |
