# Feature Specification: Deployment & Release Hardening（部署与发布加固）

**Feature Branch**: `024-deployment-hardening`

**Created**: 2026-10-11

**Status**: Implemented（2026-11-25 闭合 Status 治理债；tasks 112/119，余 7 项为远端/预发真实演练环境依赖留空）

**Input**: QualityForge 审计（`.qualityforge/QUALITYFORGE-REPORT.md`），部署与发布范围共 **42 个 P0/P1 缺陷：1 项 fail（QF-818）+ 41 项 blocked**，覆盖部署安全（QF-816~824）、制品与可追溯性（QF-811~817）、灰度与回滚（QF-825~832）、特性开关与发布管理（QF-828/833~835）、持续运行与灾备（QF-836~860）。相邻的发布流程项 QF-021（破坏性变更迁移说明）、QF-024（发布制品一键安装验证）一并纳入。

> **重要口径**：42 项中 **41 项为 `blocked`**，含义是"该能力**尚未建立任何基础设施**，因此无法验证"，不是"验证失败"。本特性的主体工作是**建立基础设施**（脚本、配置、流水线、文档、演练），而非修补已存在逻辑。唯一 `fail` 项 QF-818（镜像以 root 运行）是当前唯一的实证缺陷。

---

## User Scenarios & Testing *(mandatory)*

用户故事按优先级排列，每个独立可交付、可测试。

### User Story 1 (P1) — 部署安全基线

现有部署中，三个 Python 服务（`chat-api` / `admin-api` / `document-parser`）与 `gateway` 的 Dockerfile 均无 `USER` 指令，`docker-compose.yml` 中 `user:` / `read_only:` / `cap_drop:` / `no-new-privileges:` 出现次数为 **0**，即全部容器以 root 运行、文件系统可写、持有全部内核能力。配置则散落在 `.env` 与各服务配置类中，无清单、无变更审计、无漂移检测。

本故事建立最小部署安全基线：非 root、只读文件系统、最小内核能力、配置与代码分离、配置清单可枚举、配置变更可审计可回滚、手工变更可检出。

**Why this priority**: 这是其余所有故事的底座。非 root 是唯一实证缺陷（QF-818 fail），也是容器逃逸到宿主的直接路径。基线不建立，后续灰度/回滚/灾备都建立在不可信的运行环境上。

**Independent Test**: `docker inspect` 任一运行中容器，`User` 字段非 `0`；`ReadonlyRootfs` 为 `true`；`CapDrop` 包含 `ALL`；配置清单文件与服务代码中的读取点一一对应，可审计出一条配置变更的历史。

**Acceptance Scenarios**:

1. **Given** 任一服务镜像（`chat-api` / `admin-api` / `document-parser` / `gateway` / `admin-web` / `user-web`），**When** 构建完成，**Then** 镜像包含非特权用户且在启动前切换，`docker run` 默认以非 root 身份运行
2. **Given** 运行中的业务容器，**When** `docker inspect` 检查，**Then** `ReadonlyRootfs=true`，写入路径仅限显式挂载的 `tmpfs` 或命名卷，且各自限定用途
3. **Given** 运行中的业务容器，**When** `docker inspect` 检查，**Then** `CapDrop=["ALL"]`，仅挂载所需的最小 `CapAdd`，且 `NoNewPrivileges=true`
4. **Given** 运行镜像，**When** 检查镜像层内容，**Then** 不含构建工具（`gcc` / `pip build` 依赖）、测试文件与源码缓存
5. **Given** 仓库中存在配置清单，**When** 比对代码中的配置读取点，**Then** 每个配置键在清单中有登记，每个登记项在代码中有读取点
6. **Given** 修改任一环境配置，**When** 执行部署，**Then** 变更被记录（操作者、时间、旧值→新值、受影响服务），并可回滚到任一历史版本
7. **Given** 有人在宿主机手工 `docker exec` 改了一个卷内文件，**When** 运行漂移检测，**Then** 该变更被检出并报告差异
8. **Given** 任一服务的配置中存在未登记于清单的必填键，**When** 部署，**Then** 部署被拒绝并指出缺失键名

---

### User Story 2 (P1) — 制品与可追溯性

QF-811~815 在审计中已 `pass`（制品与流水线一致、带版本与提交标识、各环境同制品、配置与代码分离、缺失配置启动失败）。本故事的增量是：把这套**已被验证的实践固化为强制门禁**，补齐环境配置差异枚举（QF-816 blocked）、配置变更审计（QF-817 blocked）、部署计划预审（QF-823 blocked）与手工变更检出（QF-824 blocked），并让发布制品可从发布说明一键安装验证（QF-024 blocked）。

**Why this priority**: 可追溯性是灰度与回滚的前提——无法确定线上跑的是哪份产物，就无法定义"回滚到哪里"。这一层大部分能力已存在，成本低、收益直接。

**Independent Test**: 取线上任一容器的镜像 digest，能在流水线的发布记录中反查到同一 digest 及其对应 git commit；删除一个必填配置键后启动失败并在日志中指明该键名。

**Acceptance Scenarios**:

1. **Given** 线上运行的任一容器，**When** 取出其镜像 digest，**Then** 可在流水线发布记录中反查到同一 digest 与对应 git commit，二者不匹配则告警
2. **Given** 任一制品，**When** 查看其标签与元数据，**Then** 含语义化版本号、git commit SHA、构建时间，三者齐全
3. **Given** 同一制品部署到 dev 与 prod，**When** 比对两环境，**Then** 镜像 digest 完全一致，差异仅存在于配置层
4. **Given** 删除一个必填配置键，**When** 启动服务，**Then** 进程以非零码退出，日志指明缺失的键名与期望取值范围，不进入半初始化状态
5. **Given** 一次计划中的部署变更，**When** 执行 dry-run，**Then** 产出计划 diff 供预审，实际执行结果与计划一致，任何偏离被报告
6. **Given** 一份发布说明，**When** 按说明在干净机器上安装，**Then** 可一键完成安装并通过最小可用性验证
7. **Given** 有人在宿主机手工修改了容器配置或卷内容，**When** 运行漂移检测，**Then** 该未纳管变更被检出并标记
8. **Given** 制品晋级（candidate → promoted），**When** 查看流水线记录，**Then** 有明确的晋级动作、执行者与时间

---

### User Story 3 (P1) — 灰度与回滚

当前部署模型为单机 Docker Compose 一次替换全部服务实例，不存在灰度通道，也不存在"新版本失败自动切回旧版本"的能力。QF-825~832 全部 `blocked`。`scripts/test_backup_restore_rollback.sh` 已覆盖"备份 → 升级 → 回滚"的函数级演练（Docker 调用被 mock），但那是**版本回退演练**，不是**灰度发布 + 指标驱动自动回滚**。

本故事建立灰度通道（新旧版本并存 + 按比例分流）、观察窗口与指标对比、自动回滚条件、真实回滚演练、数据变更与代码回滚的兼容性结论。

**Why this priority**: 灰度与回滚直接决定"出错时能否止血"。这是从"能发布"到"敢发布"的分界线，且 QF-827（自动回滚条件）与 QF-831（回滚耗时）是 P0。

**Independent Test**: 发布新版本到 10% 流量，观察窗口内新旧版本指标可并排对比；人为注入错误率超阈，自动回滚在约定时限内触发并完成；演练记录可查。

**Acceptance Scenarios**:

1. **Given** 一次新版本发布，**When** 进入灰度阶段，**Then** 流量按比例推进（默认 1% → 10% → 50% → 100%），每档有观察窗口与校验点
2. **Given** 灰度进行中，**When** 查询指标，**Then** 新旧两个版本在同一维度（错误率、延迟、吞吐）可并排对比
3. **Given** 灰度观察窗口内错误率或延迟超过预设阈值，**When** 达到观察时长，**Then** 自动回滚被触发，无需人工介入
4. **Given** 自动回滚条件定义文档，**When** 在预发环境执行，**Then** 条件被实际触发并验证过，验证记录可查
5. **Given** 一次代码回滚，**When** 检查其依赖的数据变更，**Then** 有明确的兼容性结论：可回滚 / 不可逆，不可逆项需迁移脚本兜底
6. **Given** 一次回滚演练，**When** 演练完成，**Then** 记录实测耗时，且实测值 ≤ 约定目标
7. **Given** 回滚完成，**When** 检查关键指标，**Then** 错误率、延迟、可用性恢复至回滚前基线，并有校验记录
8. **Given** 一次发布计划声明了数据库变更，**When** 执行代码回滚，**Then** 数据库变更按兼容性结论处理，不产生数据损坏

---

### User Story 4 (P1) — 特性开关与发布管理

当前无特性开关机制，发布过程依赖 `docs/release-process.md` 与 `docs/open-source-productization/release-checklist.md` 的人工检查单，但检查单**不覆盖自托管企业部署的配置差异与依赖差异**，且没有"每项有执行人与结论"的强制记录。数据库变更无"先于代码"的顺序约束，破坏性变更无扩展-收缩流程。QF-828 / QF-833 / QF-834 / QF-835 全部 `blocked`。

**Why this priority**: 灰度与回滚（US3）的实际收益取决于"能否把变更切小、能否让数据库不阻塞"。特性开关是把变更切小的唯一手段；发布检查单是把所有约束变成可执行门禁的唯一手段。

**Independent Test**: 一个后端能力可通过特性开关单独开启/关闭而不重新部署；一次涉及 schema 变更的发布，数据库变更先落地且不影响线上服务，代码回滚后旧版本仍能工作。

**Acceptance Scenarios**:

1. **Given** 一个功能特性，**When** 查询其特性开关，**Then** 有属主、默认值、到期日期与清理计划四项登记
2. **Given** 一个特性开关已到期，**When** 运行清理检查，**Then** 发出告警，提示属主处理残留代码分支
3. **Given** 一次包含数据库变更的发布，**When** 执行，**Then** 数据库变更先于依赖它的代码落地
4. **Given** 一个破坏性 schema 变更，**When** 规划，**Then** 使用扩展-收缩流程：先扩展并双写、再切换读写、最后收缩，三个版本兼容
5. **Given** 一次迁移执行中，**When** 线上持续有请求，**Then** 迁移不阻塞线上服务，长事务被拆分或异步执行
6. **Given** 一份发布检查单，**When** 发布前检查，**Then** 覆盖配置差异（各环境）与依赖差异（镜像 digest、运行时版本）
7. **Given** 检查单每项，**When** 发布评审，**Then** 有执行人姓名与明确结论（通过 / 不适用并说明原因）
8. **Given** 一个标记为"不适用"的检查项，**When** 复核，**Then** 必须有理由说明，否则视为未通过

---

### User Story 5 (P1) — 持续运行与灾备

当前具备：`mogo backup` / `mogo restore`（`deploy/cli/backup.sh`，归档 8 个命名卷 + SHA256SUMS + 版本/commit 标记）与 `scripts/test_backup_restore_rollback.sh` 的 mock 演练；QF-837（备份可恢复并通过业务校验）已 `pass`。缺口是：**没有自动备份策略**、备份**未加密**、无保留策略、单区单机（QF-840~843）、无书面 DR 预案（QF-844~847）、证书**手工放置无续期告警**（`deploy/tls/README.md` 要求手工拷贝 `fullchain.pem`，QF-848~850）、无水位告警与容量模型（QF-854~857）、无值班表与告警升级路径（QF-858~860）。

**Why this priority**: 这一组全部是 P0/P1 且全部 blocked，是本特性中工作量最大、"缺基础设施"最彻底的部分。首期以**单区域 + 可验证备份恢复 + 完备 DR 预案与演练**达成 RTO/RPO 承诺，把跨可用区与自动扩缩容留到后续。

**Independent Test**: 从最近一次自动备份恢复到一台干净主机，业务校验通过；单区故障（拉掉整台主机）后在 RTO 内恢复服务；DR 预案文档含 RTO/RPO 目标与上次演练的实测值。

**Acceptance Scenarios**:

1. **Given** 备份策略已配置，**When** 到达备份周期，**Then** 备份自动执行，最近一次成功时间在约定窗口内
2. **Given** 一次备份失败，**When** 失败发生，**Then** 触发告警，并在平台可查询失败记录
3. **Given** 一个备份集，**When** 检查其内容，**Then** 已加密，访问受控（仅授权身份可解密）
4. **Given** 备份保留策略，**When** 备份份数或时长超限，**Then** 按策略清理，且保留数量始终满足恢复需求
5. **Given** 从任一保留中的备份集恢复，**When** 恢复到干净环境，**Then** 业务校验通过（关键数据可读写、功能可用）
6. **Given** 单区故障（整台主机不可用），**When** 从备份在新主机重建，**Then** 在 RTO 内恢复服务，数据丢失 ≤ RPO
7. **Given** 一次切换（含数据库），**When** 切换完成，**Then** 数据一致性经过校验脚本验证并记录
8. **Given** 一份 DR 预案，**When** 审阅，**Then** 含场景清单、决策人、切换与恢复步骤、通信方式、外部联系人、责任人、版本号与更新日期
9. **Given** 一次 DR 演练，**When** 演练完成，**Then** 记录 RTO 与 RPO 的**实测值**，覆盖数据丢失与区域不可用两类场景
10. **Given** 演练发现的问题，**When** 整改，**Then** 有闭环记录（发现 → 责任人 → 修复 → 验证）
11. **Given** 对外证书剩余有效期 ≤ 30 天，**When** 检查，**Then** 自动续期已执行或告警已触发，续期记录可查
12. **Given** 域名与证书清单，**When** 审阅，**Then** 每项含责任人、用途、到期时间，且证书链与协议被外部拨测校验
13. **Given** 关键资源（磁盘、CPU、内存、MongoDB 连接数、队列深度），**When** 水位超阈值，**Then** 分级告警触发并可追溯到负责人
14. **Given** 一份容量模型，**When** 换算业务量，**Then** 可得出资源需求与扩容触发点
15. **Given** 一份值班表，**When** 检查任意时段，**Then** 有明确值班人且联系方式经演练验证可达
16. **Given** 一次告警升级，**When** 升级发生，**Then** 升级路径、各层级响应时限明确，交接与在办事项有记录

---

### Edge Cases

- 业务容器被设为 `read_only` 但服务需要写日志或临时文件 → 必须显式挂载 `tmpfs` 并限定大小，不得为图省事放开整个根文件系统
- 非 root 用户写不进去既有命名卷（卷由 root 预创建，权限为 `755`） → 容器启动时用 `init` 容器 `chown`，不得回退到 root 运行
- 基础镜像切到 `distroless` 导致缺少 CA 证书或 shell → 保留 `slim-bookworm` 并显式安装 `ca-certificates`，不追求极致精简
- 灰度分流依赖 nginx，但当前 nginx 同时是入口反代与 dsh-runtime 反代 → 灰度只作用于业务服务（`chat-api` / `admin-api` / `document-api`），基础设施与 dsh-runtime 不参与灰度
- 回滚代码但数据库已收缩（drop 了旧列） → 不可逆，必须在扩展-收缩流程中明确禁止在未完成收缩前回滚
- 迁移执行中发生回滚 → 迁移必须幂等且可前向修复，不得假设"回滚代码就会回滚数据"
- 备份集加密密钥丢失 → 备份等同废纸；密钥与备份集**必须异地存放**，且密钥可用性是 DR 演练的必测项
- 单区故障时备份在新主机重建，但 MongoDB 无副本集 → RTO 取决于备份恢复时长，必须在预案中如实写明，不得承诺"秒级切换"
- 证书自动续期需要域名控制（ACME）→ 首期若客户使用自有证书，退化为阈值告警 + 手工更换流程，不得假装已自动续期
- 特性开关无人清理，代码分支永久残留 → 到期告警 + 属主负责；属主离职时需有属主转移流程
- 检查单被"全套勾选但不写执行人"糊弄 → 检查单格式强制每项有执行人字段，空值视为未通过
- 演练只在 mock 上通过（现有 `test_backup_restore_rollback.sh` 把 Docker 调用全部 mock） → 必须补一次真实环境演练，mock 结果不得计入 RTO/RPO 实测值

---

## Requirements *(mandatory)*

### Functional Requirements

**部署安全基线（US1）**

- **FR-001**: 全部运行镜像（`chat-api` / `admin-api` / `document-parser` / `gateway` / `admin-web` / `user-web`）MUST 定义非特权用户并在启动前切换 `USER`，MUST NOT 以 root 运行
- **FR-002**: 运行镜像 MUST 基于最小化基础镜像（`slim` / `distroless` 类），MUST NOT 包含构建工具、测试文件与源码缓存
- **FR-003**: 镜像分层数量与总体积 MUST 有基线记录，超出基线阈值 MUST 告警
- **FR-004**: 业务容器 MUST 设置 `read_only: true`；所有必要的写入路径 MUST 显式挂载 `tmpfs`（限定大小）或命名卷并说明用途
- **FR-005**: 业务容器 MUST 设置 `cap_drop: [ALL]` 且仅按需追加 `cap_add`，MUST 启用 `no-new-privileges: true`
- **FR-006**: 全部基础设施（网络、数据库、缓存、向量库、队列、运行时）MUST 由代码定义（`docker-compose.yml` + `deploy/`），变更 MUST 经评审并附带计划输出与实际变更的对照
- **FR-007**: 各环境配置清单 MUST 可枚举，字段至少含键名、用途、是否必填、取值来源、默认值、允许取值范围，且与代码中的配置读取点一一对应
- **FR-008**: 密钥 MUST NOT 入库（含 `.env` 文件）；MUST 通过 `deployment-secrets` 卷或外部密钥源注入，仓库仅保留 `.env.example`
- **FR-009**: 配置变更 MUST 可审计（操作者、时间、旧值 → 新值、受影响服务），且 MUST 可回滚到任一历史版本
- **FR-010**: 未纳管的手工变更 MUST 可被检出（漂移检测比对运行中容器实际配置与 `docker-compose.yml` 声明）
- **FR-011**: 部署流程 MUST 拒绝部署配置中未在清单登记却为必填的键，并指出缺失键名

**制品与可追溯性（US2）**

- **FR-012**: 线上运行的镜像 digest MUST 与流水线产物一致，不一致 MUST 告警
- **FR-013**: 制品 MUST 携带语义化版本号、git commit SHA 与构建时间三项元数据
- **FR-014**: 各环境部署 MUST 使用同一制品，环境差异 MUST 仅存在于配置层
- **FR-015**: 缺失或非法配置 MUST 导致启动失败，日志 MUST 指出具体键名与期望取值范围，MUST NOT 进入半初始化状态
- **FR-016**: 部署 MUST 支持 dry-run 输出计划 diff 供预审，实际执行 MUST 与计划一致，偏离 MUST 被报告
- **FR-017**: 发布制品 MUST 可从发布说明一键安装并通过最小可用性验证
- **FR-018**: 制品晋级（candidate → promoted）MUST 有流水线记录，含晋级动作、执行者与时间
- **FR-019**: 制品 MUST 有完整性校验（digest 校验和或签名），部署前 MUST 验证

**灰度与回滚（US3）**

- **FR-020**: 新版本 MUST 支持按比例灰度（默认 `1% → 10% → 50% → 100%`），每档 MUST 有观察窗口与校验点
- **FR-021**: 灰度期间 MUST 支持新旧版本在同一指标维度（错误率、延迟、吞吐）的并排对比
- **FR-022**: 自动回滚条件 MUST 明确定义（触发指标 + 阈值 + 观察时长），MUST 在预发环境实际验证过并留存记录
- **FR-023**: 回滚流程 MUST 存在且 MUST 经过真实环境演练（不得以 mock 演练结果替代），演练记录可查
- **FR-024**: 数据变更与代码回滚的兼容性 MUST 有明确结论，不可逆变更 MUST 有迁移脚本兜底
- **FR-025**: 回滚耗时 MUST 满足约定目标（T1 级回滚 ≤ 约定分钟数），且 MUST 有实测记录
- **FR-026**: 回滚后关键指标 MUST 恢复至回滚前基线，恢复过程 MUST 有校验记录

**特性开关与发布管理（US4）**

- **FR-027**: 特性开关 MUST 登记属主、默认值、到期日期与清理计划四项
- **FR-028**: 特性开关到期 MUST 发出清理告警，属主离职时 MUST 有属主转移流程
- **FR-029**: 数据库变更 MUST 先于依赖它的代码发布
- **FR-030**: 破坏性变更 MUST 使用扩展-收缩（expand/contract）多版本流程，三个版本 MUST 互相兼容
- **FR-031**: 迁移执行 MUST NOT 阻塞线上服务，长事务 MUST 拆分或异步执行，迁移 MUST 幂等
- **FR-032**: 发布检查单 MUST 覆盖配置差异（各环境）与依赖差异（镜像 digest、运行时版本）
- **FR-033**: 发布检查单每项 MUST 有执行人与明确结论（通过 / 不适用并附理由），空值 MUST 视为未通过

**持续运行与灾备（US5）**

- **FR-034**: 备份 MUST 按策略自动执行（周期、目标窗口、失败告警），最近一次成功时间 MUST 可查
- **FR-035**: 备份 MUST 加密，访问 MUST 受控；加密密钥 MUST 与备份集异地存放
- **FR-036**: 备份保留策略 MUST 满足恢复与合规需求（保留份数、时长、过期清理），清理后剩余份数 MUST 仍满足恢复需求
- **FR-037**: 备份 MUST 可被实际恢复并通过业务校验，恢复演练 MUST 有记录
- **FR-038**: 服务 MUST 具备跨可用区部署能力，单区故障（整台主机不可用）时 MUST 能在 RTO 内恢复存活（首期以"备份 + 新主机重建"达成）
- **FR-039**: 数据库与缓存 MUST 具备跨区切换能力（首期：MongoDB 副本集 + 从备份重建，Redis 接受数据丢失并声明 RPO）
- **FR-040**: 流量切换手段与执行权限 MUST 明确（谁可切、如何切、如何验证切换成功）
- **FR-041**: 切换后数据一致性 MUST 经过校验脚本验证并留存记录
- **FR-042**: MUST 存在书面 DR 预案，含场景清单、决策人、切换与恢复步骤、通信方式、外部联系人、责任人、版本号与更新日期
- **FR-043**: DR 演练 MUST 有记录，含 RTO 与 RPO 的**实测值**
- **FR-044**: DR 演练 MUST 覆盖数据丢失与区域不可用两类场景
- **FR-045**: 演练发现的问题 MUST 有整改闭环（发现 → 责任人 → 修复 → 验证）
- **FR-046**: 对外证书 MUST 在到期前自动续期，或 MUST 设置阈值告警（剩余 ≤ 30 天）；续期或告警记录 MUST 可查
- **FR-047**: 域名与证书清单 MUST 含责任人、用途、到期时间三项
- **FR-048**: 证书链与协议配置 MUST 被外部拨测校验（不得仅依赖本机检查）
- **FR-049**: 关键资源水位（磁盘、CPU、内存、MongoDB 连接数、队列深度）MUST 有监控与分级告警
- **FR-050**: 容量模型与业务量的换算关系 MUST 可查，含扩容触发点
- **FR-051**: 值班表 MUST 覆盖全部时段且无空档，联系方式 MUST 经演练验证可达
- **FR-052**: 告警升级路径与各层级响应时限 MUST 明确；值班交接与在办事项 MUST 有记录
- **FR-053**: 基础镜像发现清单（`deploy/cli/base-images.sh` 的 `MOGO_BASE_IMAGE_DOCKERFILES`）MUST 与 `docker-compose.build.yml` 的**全部构建目标**一一对应；两个方向都 MUST 被守卫脚本覆盖（构建目标漏登记 → 报错；清单中的陈旧条目 → 报错）。MUST 有可执行的校验脚本（`scripts/check_base_image_discovery.sh`），并纳入 CI
- **FR-054**: 所有构建目标的 Python 基座版本 MUST 一致；依赖闭包按该版本编译的，MUST NOT 混用旧版本基座。版本升级 MUST 同步更新 CI 的 `python-version`、离线 ACR 同步清单与 base-images manifest

### Key Entities

- **制品（Artifact）**: 一个可部署的不可变镜像集合。属性：语义化版本、git commit SHA、构建时间、镜像 digest、所属发布、晋级状态（candidate / promoted）。
- **环境配置清单（Env Config Manifest）**: 每个环境（dev / staging / prod）的配置键登记。属性：键名、用途、是否必填、取值来源、默认值、允许取值范围、对应代码读取点。
- **漂移检测报告（Drift Report）**: 运行中容器实际配置与 `docker-compose.yml` 声明的差异。属性：服务名、配置项、声明值、实际值、检出时间。
- **灰度计划（Canary Plan）**: 一次灰度发布的推进计划。属性：版本号、档位比例序列、每档观察窗口、校验点、责任人。
- **回滚记录（Rollback Record）**: 一次回滚的完整记录。属性：触发原因（人工 / 自动）、触发指标与阈值、开始与结束时间、实测耗时、回滚后关键指标、是否恢复基线。
- **特性开关（Feature Flag）**: 一个可独立启停的功能开关。属性：开关名、属主、默认值、到期日期、清理计划、覆盖代码分支位置。
- **迁移脚本（Migration）**: 一次数据库变更的可执行脚本。属性：版本、顺序、是否幂等、可逆性（可回滚 / 不可逆）、依赖的代码版本区间。
- **备份集（Backup Set）**: 一次备份的全部产物。属性：时间戳、卷清单、SHA256SUMS、加密状态、版本与 commit 标记、保留期、校验状态。
- **DR 预案（DR Plan）**: 书面灾难恢复预案。属性：版本、更新日期、场景清单、决策人、责任人、切换步骤、恢复步骤、通信方式、外部联系人、RTO/RPO 目标。
- **演练记录（Drill Record）**: 一次演练的实测记录。属性：演练日期、场景、RTO 实测值、RPO 实测值、发现问题清单、整改闭环状态。
- **值班表（On-call Roster）**: 覆盖全部时段的排班。属性：时段、值班人、联系方式、升级路径、交接记录。
- **证书清单（Certificate Inventory）**: 全部对外域名与证书。属性：域名、证书有效期、责任人、用途、续期方式、外部拨测状态。

## Non-Goals *(mandatory)*

- **不引入 Kubernetes**：首期部署形态仍是 Docker Compose 单机部署，灰度通过 nginx 分流实现，不做编排层替换。
- **不实现多区域灾备（multi-region active-active）**：首期以单区域 + 可验证备份恢复达成 RTO/RPO 承诺，跨可用区能力以 MongoDB 副本集 + 备份重建方式提供，不做异地多活。
- **不实现全自动扩缩容**：扩容流程与触发点以文档和告警形式提供，由人工执行；自动伸缩不在本特性范围。
- **不重建既有制品与配置机制**：QF-811~815 已 `pass` 的实践（同制品、配置与代码分离、缺失配置启动失败）只加固为强制门禁，不重写。
- **不引入 Vault 作为强制依赖**：外部密钥源在 FR-008 中是可选路径，首期以 `deployment-secrets` 卷满足密钥不入库要求。
- **不追求 `distroless` 基础镜像**：保留 `slim-bookworm` 并显式安装 `ca-certificates`，避免为极致精简引入运维复杂度（见 Edge Cases）。
- **不追求全量服务灰度**：基础设施（mongo / redis / weaviate / dsh-runtime）不参与灰度，仅业务服务参与。

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `docker inspect` 全部业务容器，`User` 非 `0`、`ReadonlyRootfs=true`、`CapDrop=["ALL"]`、`NoNewPrivileges=true` 四项全绿（覆盖 QF-818 fail 与 QF-819~820 blocked）
- **SC-002**: 配置清单登记的键与代码配置读取点一一对应，无未登记必填键；一次配置变更可在审计中查到操作者、时间、旧值→新值
- **SC-003**: 漂移检测在人工注入变更后可 100% 检出
- **SC-004**: 线上任一容器 digest 可反查到流水线发布记录与 git commit；删除任一必填配置键启动即以非零码失败并指明键名
- **SC-005**: 灰度 1%→10%→50%→100% 四档可执行，每档观察窗口内新旧版本指标可并排对比
- **SC-006**: 自动回滚条件在预发环境实际触发过；真实环境回滚演练实测耗时 ≤ 约定目标，回滚后关键指标恢复基线
- **SC-007**: 特性开关四项登记齐全且到期可告警；一次含 schema 变更的发布中数据库变更先于代码落地，且代码回滚后旧版本仍可运行
- **SC-008**: 发布检查单每项均有执行人与结论，无空值项
- **SC-009**: 自动备份最近一次成功时间在约定窗口内；备份已加密且密钥异地；恢复演练业务校验通过
- **SC-010**: 单区故障（整台主机不可用）后在 RTO 内恢复服务，数据丢失 ≤ RPO；DR 预案与演练记录含 RTO/RPO 实测值并覆盖数据丢失与区域不可用两类场景
- **SC-011**: 证书剩余 ≤ 30 天时告警或自动续期触发；域名与证书清单 100% 含责任人、用途、到期时间
- **SC-012**: 值班表零空档；告警升级路径与各层级响应时限明确且经演练验证

## Assumptions

- 部署形态为单机 Docker Compose（`docker-compose.yml` 已定义 13 个服务、10 个命名卷，卷前缀 `mogo_`，环境变量 `MOGO_VOLUME_PREFIX`），本特性不改变该形态。**〔事实更正 2026-11-17〕**：原文写作 `movo_`，卷前缀默认值已在 `327fe093` 改为 `mogo`（存量 `movo_*` 卷为历史遗留）。
- 现有 `mogo backup` / `mogo restore`（`deploy/cli/backup.sh`）已归档 8 个卷并写 SHA256SUMS 与版本/commit 标记，QF-837 已 `pass`；US5 在此基础上补自动化、加密、保留策略与真实演练，不重写备份函数。
- `scripts/test_backup_restore_rollback.sh` 目前把 Docker 调用全部 mock，其结果**不计入** RTO/RPO 实测值；US3 与 US5 均需一次真实环境演练。
- 首期单区域意味着"跨可用区"以 MongoDB 副本集 + 备份重建达成，不承诺秒级切换；Redis 数据在切换中视为可丢失（RPO 按 Redis 自身持久化配置如实声明）。
- 灰度分流依赖现有 nginx（`deploy/docker/nginx.conf`），nginx 同时承担入口反代与 dsh-runtime 反代，因此灰度作用域限定为业务服务。
- TLS 当前为手工放置（`deploy/tls/README.md` 要求手工拷贝 `fullchain.pem` 与 `privkey.pem`），首期退化为阈值告警 + 手工更换；ACME 自动续期作为可选增强，不作硬性成功条件。
- 与 001 gatekeeper-governance 联动：配置变更审计、发布检查单结论、演练记录均写入既有审计体系，不新建平行审计存储。
- 与 007 llm-gateway-resilience 联动：自动回滚触发的指标中，大模型调用相关的重试与超时指标复用 007 已定义口径，不重复定义。
- 42 个缺陷中 41 项 `blocked` 是"基础设施未建立"，本特性绝大多数任务是**新建**（脚本、配置模板、流水线步骤、文档、演练记录），而非修改既有业务代码；因此本特性的验收主要看"基础设施存在且可验证"，不看业务代码改动量。

## 落地更正：Python 基座统一到 3.13 与基础镜像发现守卫（2026-11-17，`4b7b6f30` / `276f6f41`）

**背景**：sandbox 三件套（`sandbox-manager` / `sandbox-egress` / `Dockerfile.sandbox-script`）仍停留在 `python:3.10-slim-bookworm`，而 chat-api / admin-api / document-parser 的依赖闭包早已用 **Python 3.13** 编译（含 `numpy==2.5.3`，要求 `>=3.12`）。这让 base-images 离线包必须额外携带一个 `python:3.10` 镜像，而它**既不在 base-images 目录也不在 Harbor 中**——离线构建必然失败。

**更深的根因（发现逻辑自身的漏项）**：`deploy/cli/base-images.sh` 的 `MOGO_BASE_IMAGE_DOCKERFILES` **漏了** `Dockerfile.sandbox-script` / `sandbox-manager` / `sandbox-egress` 三个构建目标。漏项**不会报错**——对应基础镜像对 `mogo_base_images()` 直接不可见，既不会被离线构建拉取，也不会进入导出的 base-images manifest。这正是 `python:3.10` 漏出清单的机制层原因。

**修复（两条）**：

1. **统一基座而非增加镜像**：`sandbox-manager` / `sandbox-egress` / `Dockerfile.sandbox-script` 的 Python 基座 3.10 → **3.13**；`Dockerfile.sandbox-script` 的 node-runtime 阶段 22 → 24（`node:22-bookworm-slim` 是唯一不在 base-images 包里的 node 基础镜像，其余服务统一 `node:24`，且 dsh-runtime-host engines 为 `^22.19.0 || >=24.0.0`）。连带更新 CI 的 `python-version`（`dsh-migration-step1.yml` / `runtime-guard.yml`）、`scripts/sync_cn_build_bases.sh` 的 ACR 同步清单、`scripts/generate-hashes.sh` 的过时说明（改为「版本须与目标服务 BASE_IMAGE 一致」）、`base-images/images/{amd64,arm64}/manifest.txt` 重新生成。
2. **补齐发现清单 + 双向守卫**：`MOGO_BASE_IMAGE_DOCKERFILES` 补齐三个构建目标，使其与 `docker-compose.build.yml` 的 build 目标一一对应；新增 `scripts/check_base_image_discovery.sh`——在**两个方向**都拦截漂移：构建目标未登记（漏覆盖）与清单中的陈旧条目（无对应构建目标）。脚本纳入 CI（`276f6f41`）。

**口径（对应 FR-053 / FR-054）**：漏登记型缺陷**不会让构建失败**，只会让缺陷静默传播到离线环境，表现为后续对不可达 registry 的拉取失败——因此必须由**显式守卫脚本**兜住，而不是依赖构建期报错。FR-053 的「两个方向都覆盖」正是针对本次发现的「漏覆盖」与「陈旧条目」两类漂移。

**连带修正**：`docs/dev-build-guide.md` 澄清 manifest 只管构建期镜像，运行时镜像由 `deploy-offline.sh` 的 `*.tar` 全量加载覆盖。

## 落地更正：环境变量前缀统一为 `MOGO_`（2026-11-17，`8e431460` / `e5bd062d`）

全仓 `MOVO_` → `MOGO_` 前缀统一（78 个文件，覆盖服务、部署、脚本与文档），并修正 `docker-compose.yml` 中 sandbox token 清理的陈旧删除块。相关约定同步落到 `deploy/cli/backup.sh`（`MOGO_VOLUME_SUFFIXES`）与 `deploy/cli/base-images.sh`（`MOGO_BASE_IMAGE_DOCKERFILES`）。`SANDBOX_COMPOSE_PROJECT` 的默认值由 `movo` 改为 `mogo`，使 compose project 名与仓库/镜像命名空间一致——避免同机并存两套栈时互相覆盖卷与容器。

**假设条款同步**：本文 Assumptions 首条「10 个命名卷，卷前缀 `movo_`」中的卷前缀默认值在 `327fe093`（`fix(deploy): 修复合并遗留缺陷与 observability 配置`）已由 `movo` 改为 `mogo`，本轮 `8e431460` 统一的是**环境变量名**（`MOVO_VOLUME_PREFIX` → `MOGO_VOLUME_PREFIX`），**变量名与默认值均为 `MOGO_` / `mogo`**。本条为该 Asumption 的事实更正——存量 `movo_*` 卷仍留在宿主机上，属历史遗留，升级后新卷使用 `mogo_*` 前缀。

## 落地更正：网关反代重定向契约——静态目录命名空间隔离（2026-11-18，`c1eb660d`）

**背景（缺陷形态）**：直连 `http://<host>:3000/admin/assets` 返回 301 且 `Location` 丢端口（`http://127.0.0.1/assets/`），浏览器跟随后连 80 被拒。根因两层叠加：① admin-web / user-web 的 Vite 产物目录叫 `assets/`，网关 `location /admin/` 把 `/admin/assets` 重写为 `/assets` 后，容器内 nginx `try_files $uri $uri/` 把「与静态产物目录同名的路径」当目录自动 301——**SPA 前端路由命名空间与静态产物目录撞名**（资产中心路由 `/assets` 是触发者，同类风险覆盖任何与路由同名的顶层目录）；② 该 301 由容器内 nginx 生成，Location 用容器 `listen 80` 拼绝对 URL，网关自身 `absolute_redirect off` 管不到上游透传的重定向。

**固化契约（对应网关/静态资源类 FR，不重写正文）**：
1. **产物目录命名空间隔离**：SPA 静态产物目录 MUST NOT 与任何前端路由顶层段同名。Vite 产物目录 `assets/` → `static/`，且 `chunkFileNames` / **`entryFileNames`** / `assetFileNames` **三处必须同步**——`entryFileNames` 默认仍落 `assets/`，只改前两处会残留 `dist/assets/index-*.js`、撞名依旧（本次构建实测踩到）。构建变量（`VITE_BASE_PATH=/admin/` 等）MUST 与 Dockerfile ARG 一致。
2. **网关必须改写上游绝对 Location**：`location /admin/` 与 `location /` 各加 `proxy_redirect ~^https?://[^/]+(/.*)$ ...`——admin 侧替换值 `/admin$1` 同时**补回被网关剥掉的 `/admin` 前缀**；根侧 `$1` 保路径。受控实验（假上游返回绝对 Location）验证两条规则各自生效。
3. **网关配置多副本同步**：实际生效配置由 `.env` 的 `MOGO_NGINX_CONF` 指向（当前 `deploy/docker/nginx.conf`，HTTP 侧）；`deploy/nginx/nginx.conf`（TLS 主配置）与 `deploy/docker/nginx-https.conf`（TLS 模板）MUST 同步修改，后两者受回归守卫 `test_tls_configs_are_semantically_equivalent`（去注释后完全相等）约束。**改网关配置前必须确认实际生效的是哪一份**，只改 TLS 主配置不会生效（本次实测踩到）。
4. **部署顺序**：涉及 proxy_redirect 变更时 MUST **前端先上线、网关最后 restart**——顺序反了会与旧前端产物（仍落 `assets/`）的 301 形成重定向循环。
5. **验收口径**：`/admin/assets` 直达 200（原 301）、`/admin/assets/` 200（原 403）、`/admin` 302 `Location: /admin/`（相对、端口保留）、静态资源全部 `/admin/static/*` / `/static/*` 200；浏览器实测页面完整渲染。

## 落地更正：环境 profile 语义、配置漂移门禁与离线远端推送路线（2026-11-18 ~ 2026-11-20，`1a17d6b4` `95aded49` `77986f54` `2ac8a55d` `7389306b` `dbfd23cc`）

> 本节把 2026-11-18 至 11-20 期间**已落地**的部署链改动反向写回规格。原 FR/SC 正文保留不动。

### 1. 三环境 profile 语义固化为可执行契约（`1a17d6b4`）

`deploy/cli/env-profiles.sh` 把 dev / test / prod 固化为 compose profile 组合，并**强制**配套变量：

| profile | 架构 | 数据后端 | 数据库容器 | 强制变量 |
| --- | --- | --- | --- | --- |
| `dev` | 宿主原生（arm64） | `mongo` | 栈内 `mongo` | `MOGO_DATA_BACKEND=mongo` |
| `test` | `linux/arm64` | `panweidb`（**栈外**） | 栈内不启 mongo/panweidb | `MOGO_PLATFORM=linux/arm64`、强制 external overlay（`MOGO_USE_EXTERNAL_DB=1`） |
| `prod` | `linux/amd64` | `panweidb`（栈外） | 栈内不启 mongo/panweidb | `MOGO_PLATFORM=linux/amd64` |

- **FR 增量**：`MOGO_PLATFORM` 只允许由 profile 决定，调用方不应在命令里另设；`dev` 下若 `.env` 仍写 `panweidb` 视为环境冲突并直接失败（避免「起了 mongo 却连 panweidb」）。
- **FR 增量**：`test` 的语义即「arm64 + 栈外 PanWeiDB」，因此 `MOGO_USE_EXTERNAL_DB` 在 test 下**恒为 1**，不接受 `.env` 覆盖为 0。
- 回归：`deploy/tests/test_env_profiles.py`（+52 行断言覆盖上述矩阵）。

### 2. 配置漂移门禁收敛（`95aded49`）

- `deploy/config/{dev,prod,staging}.yml` 三份配置按同一基线收敛；新增 `scripts/config_drift.py`（210 项 FAIL → 0）与 `scripts/verify_release_artifact.py`（发布产物校验），并挂到 `Makefile` 目标，纳入 CI 前置。
- **FR 增量**：三环境配置文件的键集合与默认值 MUST 与基线一致；新增键必须三份同步登记，否则门禁失败。

### 3. `./mogo build` 必须覆盖带 profile 的 sandbox 镜像（`77986f54`）

`sandbox-egress` / `sandbox-script` 带 compose profile，`compose build` 对未启用 profile 的服务**静默跳过**，导致 `up` 时报缺镜像。`deploy/cli/images.sh` 现自动追加这两个 profile 的构建，`./mogo build` 一条命令即可产出完整镜像集。

### 4. 离线远端 amd64 推送路线（`2ac8a55d` `7389306b` `dbfd23cc`，配套手册 `deploy/production/REMOTE-PUSH-DEPLOY.md`）

| 约束 | 落地要求 |
| --- | --- |
| 构建源 | 本地构建 daemon 现为 OrbStack `default` context（Kiri 已下线）；脚本须传 `LOCAL_CONTEXT=default` / `MOGO_DOCKER_CONTEXT=default`（默认值仍是 `kiri`） |
| 架构开关 | compose v5.5.0 **拒绝** `DOCKER_DEFAULT_PLATFORM=linux/amd64`（`build.platforms does not support`）且不支持 `build --platform`；唯一有效路径是服务级 `MOGO_PLATFORM=linux/amd64` |
| 镜像清单 | 应用镜像为 **10 个**（7 核心 + sandbox-manager/egress/script）；push 脚本的 `APP_IMAGES` 与 prune 脚本保留清单 MUST 同源同集合（曾因两边都缺 sandbox 三件套，prune 把刚推上去的 `:latest` 当旧版本删除并移除刚启动的容器） |
| 远端启动 | `up -d` MUST 带 `COMPOSE_PROFILES=...sandbox`：`deployment-observer`（无 profile、必启）用 sandbox-manager 镜像，admin-api 的离线包管理代理到 `sandbox-manager:8300` |
| 镜像名对齐 | 远端 `up` 实际在**本机仓库目录**执行（compose 读本机 `.env`），因此 `.env` 中所有 `MOGO_*_IMAGE` 覆盖（本地 Harbor `127.0.0.1:8080/...`、dev tag）MUST 在脚本内显式对齐到 `ghcr.io/mogoai/<svc>:${MOGO_VERSION}`，否则离线远端拉取失败 |
| 内容比对 | 跨存储引擎（OrbStack ↔ 远端 graph driver）**镜像 ID 天然不等**，比对口径 MUST 为 `RootFS.Layers` 层指纹 |
| 磁盘 | 大镜像 `tar + scp + 远端 load` 失败会在远端 `images/` 残留 tar（脚本只清本地临时目录），**运维动作**：失败后必须清远端残留并 `docker image prune -f`（实测 12 个残留 11GB 打满 30GB 根分区，导致后续全部 scp `Failure`） |

### 5. secrets 一致性（`dbfd23cc`）——多环境共享数据后端的强制前置

- **事实**：模型 API Key 等凭文以 `MODEL_CONFIG_SECRET` 加密后写入数据后端。两端若共享同一外部 PanWeiDB，而 `deployment-secrets` 卷各自独立 bootstrap（随机值不同），则**任一侧重录的凭文到另一侧必然解密失败**（远端实测：用户端对话报「模型 API Key 解密失败」，本地同账号正常）。
- **FR 增量（部署脚本）**：每次运行 MUST 比对两端 `deployment-secrets/runtime.env` 的 md5 并在不一致时告警；`--sync-secrets` 才执行覆盖，且 MUST 满足：① 覆盖前备份到远端 `~/runtime.env.pre-sync-<时间戳>.bak`；② 覆盖后 md5 校验；③ 交互确认（非 tty 需 `--yes`）；④ 远端独有键先告警（覆盖即丢失）；⑤ 重启清单 MUST 含 `deployment-observer`（其 token 缓存在内存，健康检查每次重读文件，不同步重启会 401 转 unhealthy）。
- **验证**：临时卷演练「不一致 → 告警 → 备份 → 覆盖 → md5 一致」全链路；远端 13 容器 healthy；`deploy/tests/test_deploy_push_guard.py` 新增 4 条契约测试（24 passed）。

---

## 落地更正：构建期离线 bundle 全覆盖与构建成功后旧镜像清理（2026-11-20 ~ 2026-11-24，`557bb062` `8c4bc17f` `b713c840` `0e04e17b` `68df430d`）

> 本节反向写回 11-20 至 11-24 **构建链**的已落地改动。属构建期依赖离线化（宿主机 `base-images/` 里的 wheel/deb/pnpm store 服务于镜像构建），与 062 spec 的**运行期**离线包源（沙箱内 Skill/插件安装）是两套体系，两者口径不得混用（权威对照见 `docs/offline-bundle-system.md`）。原 FR/SC 正文保留不动。

### 1. 解包前置到独立 `offline-bundles` 阶段（`557bb062` `8c4bc17f`）

- **根因**：原写法在主阶段用 `--mount=type=bind,source=*.tar.gz` 挂 bundle，导致所在 RUN **每次构建都 cache miss**（同平台重复构建仅 5~10% 命中），apt/pip/playwright/pnpm 全量重跑。
- **改造**：每个用到 bundle 的 Dockerfile 新增 `FROM <base> AS offline-bundles`，在独立阶段 `COPY` + `tar -xzf` 解包到 `/out/<kind>`；主阶段改用 `--mount=type=bind,from=offline-bundles` 只读挂载，解包产物不进最终镜像、不受主阶段缓存失效影响。判断条件由 `du -sb bundle > 1024` 改为「解包目录存在」（占位 bundle 解包后为空目录，仍回退联网）。
- **实测收益**（arm64 bundle 与代码未变）：chat-api 3m24s→1.2s、dsh-runtime-host 16m→3s、document-parser 17m23s→2s、admin-web 12m21s→1s、admin-api 2m40s→1s、user-web 7m57s→0.5s。
- **FR 增量**：使用离线 bundle 的构建 MUST 把 tar 解包放在独立命名阶段并经 bind mount 消费，不得在主阶段直接挂 tar.gz；离线判定 MUST 基于解包目录存在而非 tar 体积。

### 2. 覆盖口径由 6 个 Dockerfile 扩到 8 个（`0e04e17b` `68df430d`）

- 11-20 口径为「6 个 Dockerfile 覆盖全部 10 个应用镜像」（chat-api / admin-api / document-parser / dsh-runtime-host / admin-web / user-web），**不含** sandbox 两件套（当时走公网 pip）。11-24 补齐：
  - `0e04e17b`：`Dockerfile.sandbox-script` 接入 pip wheel bundle + `PIP_OFFLINE_INSTALL` 判定，不再回公网 pip。
  - `68df430d`：`services/sandbox-manager/Dockerfile` 加 `offline-bundles` 阶段 + `PIP_OFFLINE_INSTALL`；`docker-compose.build.yml` 的 sandbox-manager 与 deployment-observer 两个 build 段各补 `PIP_OFFLINE_INSTALL: ${PIP_OFFLINE_INSTALL:-true}`（**两者共用 `MOGO_SANDBOX_MANAGER_IMAGE`，必须各带一份**）。`SERVICE_LIST` 纳入 sandbox-manager，bundle 12.4 MiB / arm64·amd64 各 19 wheel。
- **FR 增量**：共用同一镜像的多个 build 目标 MUST 各自携带相同的离线构建参数；应用镜像涉及的每个构建上下文 MUST 有对应 bundle 且纳入 `SERVICE_LIST`。
- **验证**：真机 `./mogo build` 日志出现 `Installing requirements.txt offline for arm64 (19 wheels)`，sandbox-manager 构建未回公网。

### 3. 构建期 Python 依赖离线化的两处硬约束（`68df430d`）

- **Dockerfile 阶段顺序**：`FROM <base> AS offline-bundles` 必须在主阶段 `FROM` **之前**，主阶段必须另起一个 `FROM`。若把主阶段指令留在 `offline-bundles` 阶段内，其 `--mount=from=offline-bundles` 会自引用，BuildKit 报 `circular dependency detected on stage: offline-bundles`（真机 build 实测失败后修复）。
- **bash 3.2 空数组**：`pip_wheels_bundle.sh` 的 `emit_requirement_split` 对空 sdist 名单（sandbox-manager 3 个 pin 全有 wheel）需用 `${arr[@]+"${arr[@]}"}` 展开，否则 macOS bash 3.2 `set -u` 报 unbound variable。

### 4. 旧 tag 应用镜像清理固化为命令（`68df430d`）

- Makefile 新增 `clean-old-images` 目标 → `scripts/clean_old_images.sh`；按 `.env` 的 `MOGO_*_IMAGE=<repo>:<8位hex>` 正则取当前 tag（11 行 tag → 10 个去重 repo，document-api/document-worker 共用 repo），保留该 tag、删除同 repo 其余旧 tag；infra 语义版本 tag 不匹配正则、不会误删；占用中的镜像跳过；支持 `--dry-run` / `--keep`。
- **标准更新链**：`build && up && make env-sync-tag && make clean-old-images`（先对齐 `.env` tag 再清理，避免误删当前镜像）。
- **Docker 27 repo 查询坑**：不能写 `docker images "$REPO"`（`127.0.0.1:8080/movo/...` 带 registry 前缀的位置参数在 Docker 27.5.1 匹配不到任何镜像，`--filter reference=` 同样失效），须用 `docker images --format '{{.Repository}}|{{.Tag}}' | grep -F "${repo}|"`；`docker ps --filter ancestor=` 不受影响。
- **验证**：真机打临时旧 tag `sandbox-manager:aaaaaaaa`，脚本正确 `[plan]` → `[del]` 删除并保留 `8885e93c`；清理后 11 应用容器全 healthy。

## 落地更正：网络网段参数化与远端离线 amd64 交付（2026-11-27）

**性质**：11-20 的部署 / secrets 口径之后，网络与离线交付链又落地四组硬约束。本节补 FR 增量，不重写原 FR-053 / FR-054 与 §十七 构建期离线 bundle 正文。

- **网络网段 MUST 参数化且显式钉住（`c470735e` `80aa7e50` `ff9f7129`）**：`docker-compose.yml` 四网段全部参数化（`MOGO_HOST_SUBNET` / `MOGO_PUBLIC_SUBNET` / `MOGO_BACKEND_SUBNET` / `MOGO_DEFAULT_SUBNET`），生产不再需要额外 override 文件。两条硬约束：① 自定义网段不得与内网 PanWeiDB 段重叠（与 `172.19` / `172.18` 撞池时改 `172.30` / `172.31`）；② **隐式 `default` 网络也必须钉**——不钉时段值由 Docker 按最小可用段分配，会抢走 `backend` 的 `172.18` 导致 `Pool overlaps` 启动失败。
- **远端离线 amd64 交付固化（`5e520b62` `44a05d5e`）**：`deploy/production/build-remote-offline.sh` 的 `SERVICE_TABLE` 第 5 字段是**镜像名**（缺省回落服务名）；`services/document-parser` MUST 产出 `document-parser:latest`，否则与 `MOGO_DOCUMENT_API_IMAGE` 及 `deploy-remote-push.sh` 的 `APP_IMAGES` 对不齐，远端 `up` 拉不到镜像。
- **部署状态记录与展示（`ac1862cb` `cfa37a62` `108131b2`）**：`./mogo up` MUST 写入部署状态供管理端「部署状态」页展示；「代码版本」缺记录时 MUST 显示「未知」而非回退镜像 ID（镜像 tag 不等于提交）；profile 可选服务缺席 MUST 标「未启用」而非「缺失」，不得据此判为部署失败。
- **本地 override 不入库（`434e1e40`）**：`docker-compose.override.yml` 加入忽略清单，本地调试文件不得随仓库分发。

**验证**：本地 test 栈按网段参数重建后四网段无重叠、13 容器 healthy（2026-11-27 实测）；远端离线 amd64 链的镜像名对齐为脚本级修正（`44a05d5e`），本轮刷新未重跑远端部署。

## 落地更正：运行时 profile 单一事实源与管理端环境标签（2026-12-08，`829dd332`）

**性质**：本节补 2026-11-18「三环境 profile 语义固化」在**展示层**的落地缺口，不重写该节 FR 正文。

**背景**：管理端顶栏的「环境标签」原由前端 `import.meta.env.PROD` 推断。该值在**构建期**固化为常量，而本地 test 栈同样以 production 模式构建（`vite build`），同一个镜像在 dev / test / prod 三种部署下都显示「生产环境」——**构建模式猜不出部署档位**，把测试环境误标成生产环境在运维属高风险误报。

**实现**：

- `services/admin-api/app/observability/health.py` 新增 `resolve_runtime_profile()`，`/health` 响应新增 `profile` 字段：`MOGO_PROFILE`（compose 注入，与 `.env` 同源）优先 → `ASKAI_ADMIN_APP_ENV` → 兜底 `prod`；别名归一化（`development` / `local` → `dev`，`staging` / `stage` → `test`，`production` / `release` → `prod`）。
- `apps/admin-web/src/api/system-env.ts`：`fetchRuntimeProfile()` 用**裸 `fetch`** 读 `/health`（公开端点，不走带 401 拦截的 `apiClient`，避免探测失败把用户踢回登录页）；失败返回 `null`，标签回退「预览环境」，不猜具体档位。
- `BasicLayout.vue` 把标签渲染进顶栏品牌区（`.brand-env-chip`）：折叠侧栏时仍显示——折叠的是侧栏，不是顶栏。

**FR 增量**：

1. 环境档位的**唯一事实源** MUST 是运行时后端值（`MOGO_PROFILE` 归一化链），前端 MUST NOT 用构建期常量（`import.meta.env.PROD` / `MODE`）推断部署档位；
2. 归一化失败 MUST 显示中性的「预览环境」，MUST NOT 猜一个具体环境名；
3. 后端缺省兜底 MUST 为 `prod`（安全侧）：未配置的实例宁可显示成生产环境，也不要伪装成开发环境；
4. 环境标签属**展示层**，MUST NOT 参与授权、门禁或功能开关判定。

**验证**：`services/admin-api/tests/test_health_profile.py` 覆盖优先级、别名归一化、回退 `app_env`、未知值兜底 `prod` 四组用例；本地 test 栈 `/admin-api/health` 回 `profile=test`，管理端顶栏实测显示「测试环境」。前端无单测，以 CDP 实测为准。
