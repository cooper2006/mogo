# MOVO 通用设计复审报告（业务流 / 数据流 / 审批流）· 2026-11-19（再次复审）

- **复审对象**：现有代码与设计，业务流 / 数据流 / 审批流三条通用设计主线（与上轮 `DESIGN-REVIEW-2026-11-16-THREEFLOWS.md` 对照）
- **基准**：HEAD `7e72aca3`（上轮基准 `2408c710` 之后 108 个提交：045 全量落地、032/053 修复、审批内核 cutover、租户清除修复等）
- **方法**：三个只读子代理并行深挖三流 + 主审对全部 P1 与关键矛盾点逐行复核源码；**未修改任何产品代码**
- **对照口径**：`已闭合` = 上轮缺口已修复且有代码/测试证据；`部分闭合` = 主体已修、残留边角；`未变` = 上轮缺口仍在；`新增` = 本轮变更引入
- **注意**：本轮工作区存在其他会话在途改动（docker-compose.yml / dsh runtime 等 9 项），本复审未触碰

---

## 0. 一句话结论

- [x] 上轮 17 项问题中 **11 项已闭合、5 项部分闭合、0 项未变**（其余为判定口径调整）——三流主干设计显著改善：purge 互斥/顺序、A2A 身份隔离、定时任务状态机、未登记风险默认档、禁自批、回执 ticket_id、扫描器漏报等均已落地。
- [ ] 但出现 **1 项 P1 新增风险**（L1 过滤异常时 fail-open）与 **3 项 P1 残留风险**（purge 失败路径仍可产出空数据租户、员工快照 version 竞态、capability_assets 租户坐标不对齐）；另有 6 项中等级发现。
- [ ] 最需要决策的一条：**045 P3 新接线的 L1 过滤在异常时清空隐藏集 → L1 技能全部可见**，与 admin 侧谓词和 036 fail-closed 承诺冲突（`skills.py:2038`），且这是本轮"修复性落地"自身引入的。

---

## 1. 上轮问题状态复核（17 项）

### 1.1 业务流（B1–B6）

| 编号 | 状态 | 当前证据 | 说明 |
|---|---|---|---|
| B1 恢复路径 assistant_kind | **已闭合** | `turn_recovery.py:78,85` | 改用 `classified_turn_events` 透传，与在线同分类器 |
| B2 purge 与 restore 互斥 | **已闭合** | `tenant_purge.py:697-718,783`、`tenant_lifecycle.py:145-175` | purge_lock CAS + restore 拒锁 + 条件墓碑 + 租约超时 |
| B3 purge 三阶段事务 | **部分闭合** | `tenant_purge.py:731-756,763-771` | 顺序已反转 vectors→files→mongo；但上游失败仍执行 mongo 全删（见新 B-1） |
| B4 A2A 身份 / 租户隔离 | **已闭合** | `a2a.py:108-109,146-167`、`a2a/protocol.py:103-158` | principal 绑定 + `(tenant_id, taskId)` 复合键 |
| B5 tenant_id 入口口径 | **部分闭合** | `a2a/agent_card.py:73,104`、`api_key_auth.py:49` | 裸 `default` 已收敛为 resolver + CI 守卫；员工 Key 仍独立取 tenant |
| B6 定时任务 running 断点 | **已闭合** | `scheduler.py:31`、`scheduled_tasks/repository.py:149-187` | stale running→queued，delete_job 级联 |

### 1.2 数据流（D1–D5）

| 编号 | 状态 | 当前证据 | 说明 |
|---|---|---|---|
| D1 audit_events 哈希链被 purge | **部分闭合** | `tenant_purge.py:56-64`、`test_tenant_purge.py:597-618` | purge 已不删全局链并加测试；但 `audit_events.py:436-448` 按租户验子集仍按全局 prev_hash 校验会误报（无生产调用） |
| D2 清除清单逃逸 | **已闭合** | `tenant_purge.py:84,253`、`test_tenant_purge.py:430-431` | 两集合入清单、守卫正则扩展、显式断言 |
| D3 skill_rollouts 级联键 | **已闭合** | `tenant_purge.py:542-565` | 改用 `target_tenants` 匹配 |
| D4 审批审计降级业务库 | **部分闭合** | `approval_kernel.py:261-271,312-359` | 仍无 chat-api `get_audit_db`，但已加 outbox + 后台重放 |
| D5 跨存储顺序 | **已闭合** | `tenant_purge.py:722-756` | vectors→files→mongo，失败保留 archived（与 B3 残留同源） |

### 1.3 审批流（A1–A8）

| 编号 | 状态 | 当前证据 | 说明 |
|---|---|---|---|
| A1 未登记工具默认 R0 allow | **已闭合** | `risk.py:39`（`DEFAULT_RISK_LEVEL="R2"`）、`gatekeeper_internal.py:152-161` | 主审逐行确认默认档已改 R2 |
| A2 /decide 无鉴权可自批 | **部分闭合** | `gatekeeper_internal.py:232,306-313` | 禁自批（actor==requester→403）已落地；actor 仍是审计字符串、无 principal 绑定 |
| A3 056 内核仅影子 | **部分闭合** | `approval_mirror.py:12-19`、`approval_todos.py:72` | 061 已接生产判权路径，但开关 `APPROVAL_KERNEL_ENABLED` 默认 False，生产仍走旧状态机 |
| A4 回执无 ticket_id | **已闭合** | `action_receipt.py:29`、`turn_admission.py:280-297` | 回执带 ticket_id，kernel 路由缺票即拒 |
| A5 fail_closed 守卫死代码 | **部分闭合** | `fail_open_guard.py:19-49` | `_canon` 已接守卫，但矩阵全满时分支不可达 |
| A6 扫描器漏报 | **已闭合** | `check_fail_open_patterns.py:83-118` | Pattern5/6 补齐 |
| A7 人工接管失败续跑 | **已闭合** | `browser_run_recovery.py:208-230` | 改 fail-closed 中止 |
| A8 内核副本语义漂移 | **已闭合** | 5 份副本 MD5 4 份一致 | 规范源仅 ID 生成差异，非审批语义漂移 |

---

## 2. 本轮新发现（主审已逐条复核源码）

### 2.1 P1（需决策 / 优先修）

- **[新A-1] L1 过滤异常时 fail-open（P1，本轮 045 P3 引入）**
  - 证据：`services/chat-api/app/api/endpoints/skills.py:2026-2040`——`except` 中 `hidden_l1_keys = set()`，查询失败即**隐藏集清空 → 全部 L1 技能对非 owner 可见**；对比 admin `skill_visibility.py:38-65` 无吞异常路径。
  - 影响：036 FR-014「L1 owner-only」在 chat-api 消费面可被一次 DB 抖动击穿；违反 045 §7.2 执行面 fail-closed 红线。
  - 建议：异常时禁用整个 selectable 列表（或 fail-closed 隐藏所有带 rating 记录项）；抽取与 admin 同一谓词函数跨服务契约测试。

- **[新B-1] purge 上游阶段失败仍执行 mongo 全删（P1，上轮 B3 残留）**
  - 证据：`services/admin-api/app/services/tenant_purge.py:731-771,813-816`——vectors/files 失败仅 `errors.append` 继续下一阶段，mongo 仍全删；注释（`:728`）自称「上游失败保留 rows」与实现矛盾；失败后 `finish_persisted` 释放锁、restore 可翻 active。
  - 影响：可产出「活跃但空数据」租户，与 B2 互斥修复形成新的竞态入口。
  - 建议：任一上游阶段失败即 `abort` mongo 阶段并保留锁，直到人工/重试收敛。

- **[新D-1] employee_releases version 并发竞态（P1，本轮 045 P3 引入）**
  - 证据：`services/admin-api/app/employees/repository.py:85-105` 读后写 `version = previous.version+1`；索引 `:71-74` 非唯一。
  - 影响：并发 create/update 产生重复 version、快照序列错乱，破坏「版本可回看」验收承诺。
  - 建议：`(tenant_id, employee_id, version)` 唯一索引 + 冲突重试，或改用原子 `$inc` 计数器。

- **[新D-3] capability_assets 写侧硬编码 default 与读侧租户过滤不对齐（P1，本轮 045 P3 引入）**
  - 证据：写侧 `capability_assets/registry.py:231-234` 按 `asset_id` upsert 写死 `tenant_id:"default"`；读侧 `capability_assets.py:209-220`、`portal_admin.py:133-144`、`chat-api/listings.py:246-255` 对非 default 租户严格过滤。
  - 影响：非 default 租户注册的能力资产不可见、不可上架，与 018/045 多租户目标冲突；主审确认注释自承「已知局限」。
  - 建议：注册 API 显式携带 tenant_id，读侧保留历史兼容；补跨租户测试。

### 2.2 中等级

- **[新B-2] 模板撤回发布与门户上架态脱节（中）** — `templates/publish.py:144-164`、`portal_admin.py:460`、`listings.py:400`：99456a11 后发布/上架职责分离（正确方向），但撤回发布不动 portal_listings——管理端列表虽已补 `is_active_asset` 标记（主审确认 `portal_admin.py:440`），`listed` 态仍为真而用户端已过滤，重上架 409 `asset_not_active` 成悬挂。建议撤回即联动下架，或前台显式提示「已撤回发布」。
- **[新B-3] 数字员工认领开通无命中校验（中）** — `portal_admin.py:315-322,688-691`：`$addToSet` 未查 `matched_count`，跨租户/软删时命中 0 仍记「已开通」，US3 链路末步再断。建议 0 命中即回滚审批。
- **[新A-2] chat-api 门户审批副本未写员工成员（中）** — `portal/requests.py:584-739` vs `portal_admin.py:688-691`：副本只写 `asset:use`，无 `member_user_ids`；当前仅测试调用、未接线，属定时炸弹。建议删副本或对齐。
- **[新A-3] 模板上架只校验 `state=published` 不复核门禁（中，需进一步验证）** — `portal_admin.py:445-462`、`templates/model.py:118-129`：须确认是否存在绕过 `publish_template` 直接 `add_version()` 置 published 的写路径，若有则无测试集 SOP 模板可上架。
- **[新D-2] 员工快照双服务写分叉 + 状态变更漏写（中）** — `admin-api/employees/repository.py:174-175,213-215` 写快照，`set_status`/`soft_delete`（`:218-241`）不写；`chat-api/employees/repository.py:63-151` 全无快照，与文件头「口径完全一致」声明矛盾。
- **[新A-4] 内核关闭态长期多来源审批分裂（中）** — `approval_mirror.py:12-19`：开关默认 False，影子票据 `shadow=True` 不可消费；SOP/portal 仍走旧状态机，056 治理承诺未完全兑现（与上轮 A3 合并跟踪）。

### 2.3 低优先级 / 设计口径

- **[新D-4] 按租户验全局审计链误报（低）** — `audit_events.py:436-448`：子集 prev_hash 指向他租户必然 BROKEN；当前无生产调用，建议禁用该参数或改验单租户子链。
- **[新B-4] A2A agent card 入口身份未绑定（低，需进一步验证）** — `a2a.py:39,53,57`：card 端点 tenant 取 query、能力资产按 `a2a_exposed` 全库枚举；若 card 为协议公开端点可接受，否则应绑 principal 并按租户过滤。
- **[新A-5] 组织资源三端点跨租户返回空列表而非 404（低）** — `organization_resources.py:153-178,204-229`：tenant 从 session 解析（隔离正确、无授权写入），列表语义下空列表可接受，与 045 设计稿字面「跨租户 404」有出入，建议明确契约口径。

---

## 3. 设计演进正面确认

- [x] 053 模板「发布 vs 上架」职责分离（`99456a11`）已正确落地：发布只过门禁+快照，上架统一走 037/045 资产上架菜单读 `portal_listings` 单源——消除了本轮曾做的双写与幽灵上架风险。
- [x] 资产类型六类坐标统一（`6a5485a1`/`f89ef6ff`）后，前后端与契约测试无别名残留。
- [x] `replace_one(upsert)` 注入 `_id` 的 code 66 修复（`fafc9e20`）在门面两侧一致，无同类残留。
- [x] P2 组织资源视图仅返回元数据、会话租户隔离、无授权写入；主审确认未与执行面授权混同。

---

## 4. 建议优先级与后续

1. **P1-①** [新A-1] L1 fail-open：本轮新引入、触碰 fail-closed 红线，建议立即修 + 跨服务契约测试。
2. **P1-②** [新D-1] + [新D-3]：本轮新引入的数据可靠性/多租户坐标问题，可在同一变更收口。
3. **P1-③** [新B-1] purge 失败路径：上轮残留，建议与 `restore` 互斥测试一并补。
4. **P2** [新B-2]/[新B-3]/[新A-2]：审批/上架链路末步断链，建议逐条补命中校验与联动。
5. **决策项** [新A-3] 门禁绕过需先确认写路径；[新A-4]/上轮 A3 内核开关需产品决策是否翻旗。

本轮为**设计复审定位**，未改任何产品代码、未提交。所有修复建议单列供决策；如需实施，建议先收口工作区其他会话的在途改动或开独立 worktree。

---

*复审数据：三个只读子代理（业务流 / 数据流 / 审批流）+ 主审对全部 P1 与关键矛盾点逐行源码复核；对照上轮 17 项问题的当前状态。*
