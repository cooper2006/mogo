# Requirements Checklist: 插件按需装载（065-deferred-plugin-on-demand）

**Purpose**: 校验 065 规约的完整性与可测性（4 个用户故事 / FR-001~FR-012 / SC-001~SC-007 / 待澄清 Q1~Q4 / Go-No-Go 闸门）。
**Created**: 2026-11-26
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [tasks.md](../tasks.md) · [升级设计文档](../../DEFERRED_PLUGIN_ONDEMAND_UPGRADE_DESIGN.md)

**Note**: 本清单依据 spec 的 User Stories、功能需求、成功标准、待澄清与已定默认值节生成，逐条对应真实条目。
**Review Ownership**: 本清单是 reviewer-owned 的需求质量复核产物；仅当 reviewer 判定该需求质量标准已满足时才勾选 `[x]`。
**Marker Semantics**: `[x]` 表示需求质量已被复核并满足，不代表实现工作完成；`[ ]` 表示仍需澄清、修正或 reviewer 评估。

## Content Quality

- [ ] CHK001 无实现细节泄漏到"背景/用户故事"层：背景聚焦"插件多时启动与 prompt 成本"的用户价值，文件路径/字段/env 细节在 plan 与升级设计文档附录
- [ ] CHK002 四个用户故事均含 Priority、Why this priority、Independent Test 与 Given/When/Then 场景（US1/US2 为 P1，US3/US4 为 P2）
- [ ] CHK003 面向非技术干系人可读：以"会话启动不再加载闲置插件 / 选中即常驻 / 管理员开关回退 / 冲突与非法输入安全处理"的实际体验描述
- [ ] CHK004 无 `[NEEDS CLARIFICATION]` 残留；四个未定项以 Q1~Q4 显式登记（前三已定默认值不阻塞实现，Q4 为组织门禁）
- [ ] CHK005 "性能优化非功能缺口"性质在 spec / plan / tasks 三处口径一致，未把本特性包装成功能缺失修复

## Requirement Completeness

- [ ] CHK006 FR-001~FR-003 覆盖核心优化：按需只发契约、关闭态零回归逐字段一致、惰性拉起 + 复用回收
- [ ] CHK007 FR-004 覆盖显式选中语义：选中即常驻、选中不可用插件 MUST 拒绝且明确报错（不静默降级）
- [ ] CHK008 FR-005 覆盖控制面 fail-closed：默认关闭、查询失败/超时降级关闭、管理员可控开关
- [ ] CHK009 FR-006/FR-007 覆盖契约与参数校验：唯一 owner 去重、非法契约丢弃、schema 前置校验拒绝
- [ ] CHK010 FR-008 覆盖临时会话生命周期：调用后回收 + 同一会话重复调用复用已存在运行时
- [ ] CHK011 FR-009 覆盖权限一致性：复用既有插件鉴权与资源可见性，deferred 路径不绕过（对应 SC-007）
- [ ] CHK012 FR-010 覆盖与会话能力偏好的关系：偏好 mode 扩展依赖本特性、运行模式非按需时写 deferred 拒绝 422、且该扩展不在本特性实现范围（边界清楚）
- [ ] CHK013 FR-011 覆盖模式切换后新会话行为正确、无上一种模式运行时残留
- [ ] CHK014 FR-012 覆盖 host overlay 字段纳入兼容矩阵、禁止未登记镜像发布（constitution II 门禁）
- [ ] CHK015 每个 US 的验收场景可测且给出可断言结果（首帧 N→0、复用计数、模式切换、冲突不注册、参数拒绝）

## Feature Readiness

- [ ] CHK016 成功标准可机器复核且逐项列明：SC-001 首帧插件运行时 N→0、SC-002 工具契约不丢、SC-004 关闭后逐字段一致、SC-005 控制面失败 100% 安全降级、SC-006 冲突 0 歧义工具、SC-007 越权 0 通过
- [ ] CHK017 边界与异常场景齐全：无插件、插件禁用/卸载、安装 ID 变化、模式值非法、执行超时、控制面不可达但有缓存
- [ ] CHK018 关闭态零回归在 spec（FR-002/SC-004）、plan（Constraints/Constitution Check）、tasks（T035 回归门禁/T036 E2E）三处均有落点，口径一致
- [ ] CHK019 Go/No-Go 门禁在 plan（独立节）与 tasks（Phase 0 T001-T003，未 GO 冻结全部后续）均有阻塞设计，不被实现绕过
- [ ] CHK020 组织门禁（Q4）与技术未定项（Q1~Q3）分离清楚：前三按合理默认消解不阻塞，Q4 明确不由 spec 默认消解、需团队判定

## Constitution / Cross-feature

- [ ] CHK021 与 constitution I（Specification-First）一致：spec 只写做什么/为什么、技术落点在 plan、四步依赖与门禁显式登记
- [ ] CHK022 与 constitution II（Enterprise Production Readiness）一致：每步可回退（模式开关）、异常全 fail-closed、host 镜像纳入 CI 与兼容矩阵门禁
- [ ] CHK023 与 constitution III（Security）一致：复用既有插件鉴权、无新凭据面；movo 素材借鉴边界（同源可 port、非第三方许可证风险）已在 Assumptions 写明
- [ ] CHK024 与 constitution V（Observability and Simplicity）一致：控制面带单调缓存、复用既有运行时池与桥接、无新业务集合/依赖
- [ ] CHK025 与会话能力偏好设计（SESSION_CAPABILITY_PREFERENCES_DESIGN_MOGO.md §13.3）的边界清楚：本特性是其前置依赖、偏好 mode 扩展是下游特性、不越界实现
- [ ] CHK026 与 movo 升级设计文档附录 A 的可移植素材对应：FR/SC 的行为契约均能映射到附录 A.1~A.9 的具体实现，无悬空需求

## Notes

- 勾选仅代表需求质量复核通过，不代表实现完成；实现状态回填 spec Status / INDEX.md（tasks T037）。
- Phase 0 闸门（T001–T003）未 GO 前，本特性全部实现任务冻结——reviewer 复核时应确认该阻塞关系未被削弱。
- 本清单由撰写方按模板生成，`[ ]` 为初态；reviewer 复核后逐项勾选并可在条目下追加发现。
