# 第二十五次审计遗留问题：修复必要性设计文档

> 日期：2026-12-16　关联提交：`4af6216f`（fix(audit): 修复第二十五次审计多类问题（18 项））
> 目的：对审计报告 20 条中未修/部分修条目、Not checked 的 8 条、以及本次修复引入的次生取舍逐条定性——哪些需要修、哪些不是问题、哪些属于已解决或可接受取舍。仅分析，不改代码。

## 一、背景与判定口径

第二十五次审计产出 Must 12 / Should 6 / Nice 2 共 20 条，并列出 8 条已核实但未纳入的「Not checked」。本轮修复提交 `4af6216f` 覆盖 18 项（Must 12 全部 + Should 5 + Nice 2 + Not checked 1）。剩余遗留按四类判定：

- **需要修（P0/P1）**：真实存在当前代码、有明确触发 case、影响安全或数据正确性或 SLO，且修复边界清晰。
- **不是问题**：经核实当前代码不成立（已修/本就安全/误报），或属于负载假设之外的理论场景。
- **需验证（v1）**：静态判断可疑但在本仓库负载假设下影响有限，建议用真实多副本压测或端到端演练后再定，不盲目改。
- **可接受取舍 / 已解决**：修复当时有意保留的权衡，或已被本轮其它修复连带解决。

判定原则沿用审计技能：每条必须有具体 case；「已修」须有当前代码证据；`SHORTCUT:`/`ponytail:` 明确标注的取舍不算问题（除非负载已越过标注条件）。

## 二、逐条分析

### 1. 预扣后提前返回不释放预扣 —— 需要修（P1，次生风险）

NaN
NaN
NaN
NaN
NaN

### 2. P0 延迟自动回滚条件永不触发 —— 需验证 / 取舍接受（v1）

- **问题定位**：`deploy/canary/rollback-conditions.yml:16-24` 的 `p95_latency_ms` PromQL 已 `*1000` 返回毫秒，`deploy/cli/auto-rollback.sh` 的 `hit()` 对 `gt_baseline_plus_*` 先判 `value>1.0` 返回 False → 恒不触发（audit #17）。
NaN
- **判定**：不是当前需要修的问题——已按技能规则用 `SHORTCUT` 明确标注未做原因，且其余 4 条回滚条件（错误率、5xx、超时率、可用率）均可正常触发，P0 延迟劣化还有人工兜底，负载假设下未越过标注条件。
NaN

### 3. 会话搜索陈旧响应覆盖 —— 需要修（P1）

- **问题定位**：`apps/user-web/src/App.vue:2385-2415` 的 `runSessionSearch` 捕获 `queryText` 但 `await` 后不复核，`finally` 无条件关 loading；`scheduleSessionSearch` 仅 250ms 防抖不取消在途（Not checked C；原报告因 20 条上限未纳入，但已核实）。
NaN
NaN
NaN
NaN

### 4. list_tenants 正则元字符导致 500 —— 需要修（P2）

- **问题定位**：`services/admin-api/app/api/routes/platform/tenants.py:110` 只转义 `\`、`$`、`.` 三个字符后拼进 `{"$regex": escaped, "$options": "i"}`（Not checked A）。
NaN
NaN
NaN

### 5. 权限自查端点恒 false —— 需要修（P2）

- **问题定位**：`services/admin-api/app/api/routes/governance.py:198-204` 构造 `granted = {str(actor.get("user_id") or "")}`，把用户 id 字符串当权限码集合传给 `has_permission`（Not checked B）。
NaN
NaN
NaN

### 6. 定时任务 heartbeat 异常漏清理 wait_task —— 已解决（v1 复核后降级）

NaN
NaN
NaN
NaN

### 7. 导入镜像先 load 后校验 imageId —— 不是问题（v1，边界内不可行）

NaN
NaN
NaN

### 8. 确定性错误重试风暴 —— 需要修（P2，成本极低）

NaN
NaN
NaN
NaN

### 9. admin-sso 签发链零测试 —— 已解决（本轮连带）

NaN
NaN
NaN

### 10. MAX_ROLLBACKS 死配置 —— 不是问题（v1，属配置卫生）

NaN
NaN
NaN

### 11. 工作记录（session-log）本轮未写入 —— 不是代码问题（流程说明）

NaN
NaN

## 三、汇总表

| # | 遗留项 | 判定 | 优先级 | 备注 |
|---|---|---|---|---|
| 1 | 预扣后提前返回不释放 | 需要修 | P1 | 本轮次生风险，加 release/后移预扣 |
| 2 | P0 回滚条件永不触发 | 取舍接受→T045 转需修 | v1 | 已 SHORTCUT 标注，挂 T045 验收 |
| 3 | 会话搜索陈旧响应覆盖 | 需要修 | P1 | 落 App.vue，generation id 比对 |
| 4 | list_tenants 正则 500 | 需要修 | P2 | re.escape 一行修 |
| 5 | 权限自查恒 false | 需要修 | P2 | 改用真实授权集 + 正向用例 |
| 6 | heartbeat 孤儿 wait_task | 已部分解决 | v1 | 结构已变，可选两行卫生清理 |
| 7 | 导入镜像先 load 后校验 | 不是问题 | — | 边界内不可行，第三方开放时再升 P1 |
| 8 | 确定性错误重试风暴 | 需要修 | P2 | 一行分支判断 |
| 9 | admin-sso 零测试 | 已解决 | — | 本轮 11 用例已补 |
| 10 | MAX_ROLLBACKS 死配置 | 不是问题 | — | 配置卫生，随 T045 清理 |
| 11 | session-log 未写入 | 不是代码问题 | — | 并行会话取舍，独立留痕 |

NaN

## 四、执行建议

1. **应立即修（P1）**：#1 预扣释放、#3 搜索竞态——前者涉及计费正确性且是本轮引入，后者用户可见；两项改动边界都小，建议同批处理并各补一条回归测试。
2. **可批量修（P2）**：#4 re.escape、#5 权限自查、#8 重试分支——三处各一行到十几行，测试齐全后可随下一个 fix(audit) 提交。
3. **挂靠 T045**：#2 baseline 接入时同步修正 `hit()` 并删 SHORTCUT；#10 同批实现或删除死配置。
4. **不单独动**：#7、#9、#10、#11——除非触发各自标注的升级条件（第三方镜像、测试完备度要求、配置卫生专项、会话边界变化）。

> 本文档为只读分析产物，未修改任何源代码。所有判定基于 `4af6216f` 提交后的工作区代码逐条核实。