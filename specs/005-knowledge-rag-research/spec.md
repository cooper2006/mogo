# Feature Specification: Enterprise Knowledge RAG & Multi-Source Research

**Feature Branch**: `005-knowledge-rag-research`

**Created**: 2026-07-08

**Status**: Implemented（2026-11-25 按落地证据闭合 Status 治理债；tasks 32/32 全勾）

**Input**: 回溯固化 MOGO 既有优势能力（规划文档 §1.1"企业知识/RAG：内部文档+公开信息检索、多轮研究、保留引用、个人知识库可分享"）：多源检索（内部文档 + 公开来源）、带引用的知识问答、多轮研究、证据查看、个人知识目录/资源管理。

## User Scenarios & Testing *(mandatory)*

用户故事按优先级排列，每个独立可交付、可测试。

### User Story 1 (P1) — 多源知识检索与带引用问答

用户提问时，系统从内部文档与公开来源检索候选片段，生成回答时**必须保留引用**（引用可回链到源文档），用户可查看每条引用支撑的证据。

**Acceptance Scenarios:**
- 提问命中多个文档 → 回答附引用列表，每条引用可定位到源文档（documentId + chunkId）
- 不同文档存在相同 chunkId → 引用用 `documentId:chunkId` 复合键区分，不串引
- 无有效片段命中 → 回答标注"未找到依据"，不编造引用
- 用户查看某条引用 → 展示该 chunk 原文与出处

### User Story 2 (P1) — 检索访问策略（租户/组织隔离）

检索只在授权的租户/组织范围内返回候选；跨组织/无权限的文档不可见。

**Acceptance Scenarios:**
- 用户 A（租户 1）提问 → 只召回租户 1 的文档
- 组织级知识 → 仅该组织成员可召回
- 无权限文档 → 不在候选中出现

### User Story 3 (P2) — 多轮研究（research mode）

用户可发起多轮研究任务，围绕研究焦点持续检索与综合，产出带引用的研究结论；研究焦点可结构化。

**Acceptance Scenarios:**
- 发起研究 → 生成研究焦点（ResearchFocusBuilder）
- 多轮迭代 → 每轮基于前轮结果深化，引用累积
- 研究结论 → 带引用，可追溯

### User Story 4 (P2) — 个人知识目录与资源管理

用户可管理个人知识目录（增删改查）与资源；个人知识可分享（规划文档 §1.1"个人知识库（可分享）"）。

**Acceptance Scenarios:**
- 创建/更新/删除个人知识目录 → 操作成功且状态一致
- 列出个人知识资源 → 返回资源列表
- 分享个人知识 → 被分享者可见，分享范围受控

### Notes / Assumptions
- 本特性为**回溯固化**既有能力，目标把现有行为写成可验收契约，防止回归
- 知识模块：services/chat-api/app/knowledge（retrieval/citations/agents/prompting/research_focus_builder/skill_md_parser）
- 引用解析：citations/citation_resolver.py（parse_llm_json + resolve_citations）
- 检索客户端：knowledge/retrieval/retrieval_client.py + schemas.py
- 个人知识端点：api/endpoints/personal_knowledge.py（directories + resources CRUD）
- 检索访问策略：document-parser 的 retrieval_access_policy（租户/组织隔离）
- 与特性 003（文档解析）的关系：知识检索的候选片段来源于 003 的解析入库产物
- 与特性 001（gatekeeper）的关系：检索授权复用 001 权限码模型

## Functional Requirements

- FR-1: 知识问答从内部文档 + 公开来源多源检索，回答保留引用
- FR-2: 引用使用 documentId:chunkId 复合键，跨文档不串引
- FR-3: 无有效片段时回答标注"未找到依据"，不编造引用
- FR-4: 用户可查看每条引用的支撑证据（chunk 原文 + 出处）
- FR-5: 检索按租户/组织隔离，无权限文档不出现在候选
- FR-6: 多轮研究围绕结构化研究焦点迭代，引用累积可追溯
- FR-7: 个人知识目录支持增删改查，资源列表可查
- FR-8: 个人知识可分享，分享范围受控
- FR-9: 引用解析对 LLM 输出的 usedChunkIds 做容错（非法/缺失引用降级处理）
- FR-10: 检索与问答事件进入审计通道（与 001 联动）
- FR-11: 知识检索的跨服务调用 MUST 直连 `/api/v1/retrieval/search` 权威路径，MUST NOT 依赖旧 `/api/*` 的 301/308 重定向（`httpx` 默认 `follow_redirects=False`，308 响应会被原样返回而非命中业务路由）
- FR-12: 组织知识 MUST 向同租户成员提供只读清单（`GET /knowledge/organization/documents`，经 `knowledge_access_policy` 逐行过滤）；清单是 FR-5「组织知识成员可召回」的消费面扩展，写操作（上传/移动/删除/重新学习）仍仅限个人知识

## Non-Goals
- 不实现业务系统语义索引（CRM/采购/财务 RAG，规划文档 P2 第 10 项）
- 不实现知识图谱层（规划文档 P2 第 11 项）
- 不实现三范围 Memory 粒度（个人/Workspace/组织记忆，规划文档 P2 第 13 项）
- 不改变既有检索算法与向量库实现，仅固化行为契约
- 不实现跨组织知识共享

## Success Criteria
- 带引用回答中引用可定位率 100%（documentId:chunkId 复合键）
- 跨文档相同 chunkId 0 串引
- 无依据回答 100% 标注"未找到依据"（不编造）
- 租户/组织隔离检索 100% 无越权召回
- 个人知识分享后未授权成员 0 可见

## Further Details
- 技术实现（检索客户端、引用解析、研究焦点构建）由 plan.md 承载
- 与特性 003（文档解析）的关系：候选片段来源
- 与特性 001（gatekeeper）的关系：检索授权与审计

### 跨特性关系（被依赖方视角，2026-07-08 双向声明）
- **与 014（business-semantic-index）**：005 的检索客户端与引用锚点**可扩展支持"业务实体项"**——014 的业务实体检索结果与 005 文档检索结果走同一检索通道，`RetrievalChunkItem` 扩展实体类型字段（来源标注区分 文档片段/业务实体）。
- **与 015（knowledge-graph-layer）**：005 的检索结果**可与图谱推理结果融合**——015 的图谱推理与 005 的 RAG 检索并列返回，融合裁决见 015 FR-9。
- **与 017（three-scope-memory）**：005 的个人知识底层存储**可作为 017 personal scope 的存储基础**（不重复建库）；017 的记忆**进入 005 的 RAG 检索范围**（检索时按 scope 可见性过滤）。
- **与 021（unified-context-address）**：005 的文档检索暴露 `mogo://resource/doc/<tenant>/<documentId>/<chunkId>` 根（citation 锚点 `documentId:chunkId` 即 L2 地址），L0/L1 复用 005 解析产物；021 地址层委托 005 `retrieval_access_policy` 做可见性裁剪（021 FR-1/FR-2/FR-4）。

## 落地更正：组织知识检索改用权威路径（2026-11-17，`e45c164d`）

**背景**：聊天中的组织知识检索经 `KnowledgeRetrievalClient` 转发到 document-parser，此前请求走旧路径 `/api/retrieval/search`。按 025 FR-27 的版本化契约，旧 `/api/*` 由 `LegacyApiRedirectMiddleware` **308 永久重定向**到 `/api/v1/*`——而 `httpx.AsyncClient` **默认 `follow_redirects=False`**，308 响应被原样返回，业务路由从未被命中，**聊天 RAG 链路整体断裂**。

**修复**：`services/chat-api/app/knowledge/retrieval/retrieval_client.py` 与 `services/chat-api/app/services/document_processing_parse_client.py` 改用 `/api/v1/...` 权威路径。

**口径**：本条是 025 FR-27 的**消费侧补齐**——重定向机制对浏览器与外部消费方仍然有效并保留；跨服务调用必须直连权威路径。详见 025 spec「落地更正：跨服务调用必须直连权威路径」。

**影响**：US1（多源知识检索与带引用问答）与 FR-1（知识问答从内部文档多源检索）此前因路径版本不匹配而不可用；修复后 005 的核心链路恢复，FR-3「无有效片段时标注未找到依据，不编造引用」才具备可验证前提。

## 落地更正：知识文档上传白名单与后端支持集合对齐（2026-11-17，`0dad3298`）

admin-web 知识文档上传的 `accept` 白名单此前缺 `.html` / `.markdown`，与后端已支持的格式集合不一致——用户在前端选不到后端能解析的格式。修正为两侧集合对齐（白名单补齐 `.html` / `.markdown`）。本条与 003 的 HTML 支持配套（见 003 spec「落地更正：HTML 文档格式支持落地」），确保**前端可选集合 ⊆ 后端可解析集合**，避免用户选得到却传不上。

## 落地更正：组织知识只读清单视图（2026-11-17，`d4c0b099`）

**背景**：025 契约下 `/personal-knowledge` 仅 `mine|shared` 两视图（纯个人），组织知识只经聊天 RAG 消费（US2/FR-5）——同租户普通用户在「我的知识」看不到组织知识清单，易误解为「管理员添加的知识没有同步」。

**实现**：
- chat-api 新增 `GET /api/v1/knowledge/organization/documents`（`knowledge_sources.py`）：查询租户内非 personal 文档（`deleted_at=None`、`scope≠personal`），支持 keyword/page/pageSize，经 `knowledge_access_policy.require_view` 逐行过滤；
- user-web「我的知识」新增「组织知识」导航与列表（`KnowledgeDirectoryTree.vue` / `MyKnowledgePage.vue`），行点击复用既有文档预览端点；上传/移动/删除/重新学习等写操作仍限 mine/shared 视图。

**口径**：本视图是**只读扩展**（FR-12），不改变 025 `/personal-knowledge` 视图契约，不引入组织知识写路径；可见性仍按 FR-5（成员 + access policy），并非「无条件全员可见」。

## 落地更正：个人知识 relearn 错误透传（2026-11-17，`f1c85bf6`）

**背景**：用户报 relearn 500。失败链三层：① 上传阶段 QF-416 嗅探误判中文文档（见 003 spec 落地更正），资源从未产生文档版本；② admin-api 对文档不可用的 relearn 正确返回 409 `knowledge_document_unavailable`，但 chat-api `KnowledgeLifecycleClient` 把 ≥400 一律包成 `RuntimeError`，端点错误映射只认 LookupError(404)/PermissionError(403)，其余原样抛出 → 500；③ 对无文档版本的资源，「重新学习」反复失败且无出路。

**修复**（chat-api）：
- 新增 `services/personal_knowledge/errors.py` `KnowledgeLifecycleError`：保留下游状态码与 detail，附可读中文文案；
- `lifecycle_client.py` 改抛结构化异常；`personal_knowledge.py` `_raise` 透传下游状态码（409 仍是 409）；
- relearn 前置校验 `processing_document_id`/`active_document_id`，无版本时直接返回 409 与「请重新上传」指引。

**口径**：下游**业务状态码**（409 文档不可用等）MUST 透传给前端，MUST NOT 一律包成 500；`detail` 保持**字符串形态**——前端直接 `message.error(detail)` 渲染，对象会变成 `[object Object]`。本条同时登记于 025（错误契约）。验证：新增 chat-api 12 项回归，修复前红 4 项、修复后全绿。

## 落地更正：组织资源视图范式推广（2026-11-18，`specs/045-asset-center/design-2026-11-17-unified-asset-lifecycle-and-org-resources.md`）

FR-12（组织知识只读清单，`d4c0b099`）被确认为**可复用的「组织资源视图」范式**，设计稿 §5 将其推广到技能/工具/模型（P2 实现）。范式四要素：① 只读清单端点、终端用户会话鉴权、租户取自会话；② 查组织侧集合（`scope≠personal`/`visibility=organization`）经访问策略过滤；③ 前端在既有「我的 X」页加「组织 X」导航 + 列表 + 详情预览；④ **写操作仍限个人视图，组织侧只读**。知识为首个实例，其余资源按同一范式补齐（不反向修改 FR-12 正文；本条记录范式声明）。

## 落地更正：relearn 409 的前端前置状态（2026-11-19，`14252a44`）

> 11-17 已补「relearn 错误透传 + 无文档版本前置校验」于后端（409 归因清晰）。11-19 发现**前端仍把必然失败的入口当作可用入口**，属同一问题的另一半。

### 事实

- 上传阶段即失败（如文件内容与扩展名不匹配）的知识项，其 `processing` / `active` 文档均为空 → 点「重新学习」必然 409（后端 `personal_knowledge.py:311` 的前置校验正确拒绝）。
- 修复（`14252a44`，纯前端）：
  - `KnowledgeLearningStatus` 新增 `hasDocument` prop —— `failed` 且**无文档**时不渲染可点击的重试徽标（两个调用点自动生效）；
  - `MyKnowledgePage` 列表操作列：该情形改为显示「重新上传」，走既有 `replacePersonalKnowledge`；
  - `KnowledgeDetail` 透传 `hasDocument`，`canRetry` 增加文档存在性判断；`retryFromStatus` 加防御。

### FR 增量

1. **FR-增量**：前端 MUST NOT 渲染「必然失败」的操作入口——`retry`（重新学习）的前置条件是**存在可重学文档版本**；不存在时 MUST 降级为「重新上传」并走替换文件链路。
2. **FR-增量**：后端前置校验错误（4xx + detail）与前端入口可见性 MUST 保持同一判定依据（此处均为 `hasDocument`），避免「后端拒绝 / 前端仍劝用户点」。

## 落地更正：向量分批与索引超时防复发（2026-12-07）

**背景**：md 文档「学习失败」的根因不在解析与分块，而在 `document_index` 阶段把整篇 chunk 一次性送 embedding：CHANGELOG.md 19 段（54,366 字符）单请求实测 **38.03s** > `embedding.timeoutSeconds=30`，而 `socket.timeout`（`TimeoutError`）未被 `_open_json_with_retry` 捕获（原实现只捕 `URLError` / `HTTPError`），裸穿透使得内建重试形同虚设，Celery 3 次重试全超时 → `index_status=failed`。**对照组证据**：全部成功样本都是短段少段（html 1 段 234 字符；pdf 34 段均值 259 字符）。

- **FR 增量（已落地，`services/document-parser/app/services/embedding_provider.py`）**：
  1. 单次向量请求 MUST 同时受**条数**与**字符预算**约束（`embedding.maxBatchChars`，默认 8000，区间 500–200000），按预算切批而非只按条数；
  2. 请求超时 MUST 被显式识别并触发**二分降级**重试，单条仍超时才抛可读错误（`EmbeddingTimeoutError`）；
  3. 超时类异常 MUST NOT 以裸 `TimeoutError` 穿透——否则重试逻辑失效且用户只看到 `failed`；
  4. Azure 与 model_center 两路 MUST 复用同一分批器，避免口径分叉。
- **`maxChunkSize` 明确不动**：分段长度影响切段与检索质量，长文档问题由批次预算解决，不得靠调小分段掩盖。
- **可配置面（管理端知识库设置「高级配置 → 解析与索引参数」）**：`embedding.batchSize` / `embedding.maxBatchChars` / `embedding.timeoutSeconds`、`parse.minChunkSize` / `parse.maxChunkSize` / `parse.chunkOverlap`、`index.batchSize` / `index.retryTimes` / `index.retryIntervalSeconds` / `index.autoIndexAfterParse`。后端 `EmbeddingSettingsPayload` MUST 显式声明 `maxBatchChars`——Pydantic 默认 `extra='ignore'`，不声明即静默丢弃，设置页保存后配置传不到解析服务。
- **验证口径**：document-parser 全量 74 passed / 7 skipped；真实栈重跑 CHANGELOG.md **19/19**、`020-platform-multi-tenancy-SDD审计报告.md` **61/61** 均 `succeeded`，其后 25 分钟 worker 日志 0 条 `timed out` / `retry due to`。
- **实现状态**：2026-12-08 已提交 `3a534fb9`（含切批单测与 admin-web「解析与索引参数」10 项），构建部署到本地 test 栈并实测通过；本页为其后的文档回填。
- **相邻已落地修复**：Weaviate 写入前 `pageNo` 类型规范化（`964da02f`）；知识文档预览路由跳转（`4abf48d0`）；默认知识源显示名 `MOVO`→`MOGO`（`83f07043`）；员工知识库挂载校验改查知识目录（`adca3048`）。

## 落地更正：首屏知识引导按「就绪度」而非「已配置」判定（2026-12-08，`6d0c154c`）

**背景**：user-web 聊天首屏曾显示「请先配置内部知识库」引导。该判定只看知识源**配置形态**，不看实际可用性——知识源已配置、但文档全部学习失败时，引导仍以「未配置」的口吻要求用户去配置，而用户恰恰无法通过「再配置一次」解决，属**误导性引导**。

**实现**：判定抽成纯函数 `apps/user-web/src/components/chat/promptGuideNotice.ts`（便于单测与复用），`ChatWindow.vue` 新增 `internalKnowledgeReady`，依据**实际可用文档**选择文案；提示措辞改中性描述，不再断言「未配置」，并配 `hint` 图标区分信息级与告警级提示。

**FR 增量**：
1. 面向用户的知识提示 MUST 依据**实际就绪度**（是否存在可用文档）措辞，MUST NOT 用「未配置」描述「已配置但不可用」的状态；
2. 就绪度探测失败 MUST fail-safe 降级为中性提示，MUST NOT 断言「未配置」。

**验证**：新增 `apps/user-web/tests/prompt-guide-notice.test.ts` 覆盖「已就绪 / 未就绪」两分支；CDP 在两种实际数据状态下实测提示文案与图标。本条不改变 FR-1/FR-5 的检索口径，仅约束提示层的判定依据与措辞。
