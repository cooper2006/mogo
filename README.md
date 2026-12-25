<p align="center">
  <img src="apps/user-web/public/mogo-logo.png" alt="MOGO" width="180">

</p>

<h1 align="center">MOGO</h1>

<p align="center">
  An enterprise Agent platform built on DeepSeek Harness (DSH), developed from the open-source MOGO platform.

</p>

<p align="center">
  <strong>English</strong> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="#start-in-5-minutes"><strong>🚀 Quick Start</strong></a> ·
  <a href="企业级智能体功能补强规划.md"><strong>📐 Capability Roadmap</strong></a> ·
  <a href="SDD界面呈现对照表.md"><strong>🔍 SDD Traceability</strong></a> ·
  <a href="docs/cases/README.md"><strong>🧩 Cases</strong></a>

</p>

<p align="center">
  <sub>If MOVO is useful to you, click <strong>Star</strong> in the upper-right corner to support the project.</sub>
</p>

## 典型场景与不适用边界

**典型场景**（本仓库开箱即用的能力）：
- 自建企业内网 Agent 平台：Docker Compose 一键拉起 14 服务（chat-api / admin-api / document-parser / user-web / admin-web 等），本地或私有云自托管。
- 文档与知识检索：PDF / DOCX / XLSX / PPTX / CSV 多格式解析 + Docling OCR + 企业知识 RAG。
- 多形态 Agent 执行：Browser Agent、Code Agent、桌面子代理、SkillHub 技能市场。
- 报告与内容生成：文章、PPTX、Excel、PDF、翻译与表单填充。
- 会话能力治理：插件按需装载（065）+ 每账号能力偏好（066）+ 会话内按轮选择插件 / 知识 / 技能 / 本体 / 记忆（067）。

**不适用边界**（本仓库不覆盖的场景）：
- **商业多租户 SaaS**：MOGO 开源版是单租户自托管，不提供多租户隔离、计费与 SaaS 运营后台；相关能力在 MOGO 商业版中。
- **多区域 / 多活灾备**：首期仅支持单区域部署 + 可验证的备份恢复；跨区域灾备属后续版本。
- **全自动弹性扩缩容**：水平扩展需手动扩副本 + 前置容量模型；不内置 K8s 或自动弹性调度。
- **微服务拆分**：仓库内服务是模块化单体（Python + Vue3），不引入微服务治理。
- **非 Apache-2.0 商用**：LICENSE 允许在 Apache-2.0 下商用，但不得移除或修改商标与版权声明；若需 MOGO 社区许可或商业白名单，联系维护者。

> **一句话定位**：DSH 运行 Agent，MOGO 把 Agent 带进企业生产。


MOGO is an enterprise Agent platform built on top of the open-source MOGO platform. It keeps the execution foundation and product surface the upstream project already proved, and carries them into enterprise production along three lines: **adopting the spec-kit SDD workflow**, **hardening enterprise capabilities**, and **supporting horizontal scaling of Agent instances**.

> **In one sentence:** DSH runs the Agent; MOGO brings the Agent into enterprise production.

<p align="center">
  <img src="assets/dsh-movo-responsibilities-en.png" alt="How DeepSeek Harness and MOVO divide responsibilities" width="780">
</p>

This repository contains the self-hosted **MOVO Community Edition**.

---

## Product Demo

Watch the 4-minute walkthrough to see MOVO in action—from one-sentence complex task delivery and private model governance to tri-engine enterprise knowledge:

<!-- To enable native inline video playback inside GitHub README, drag the MP4 into any GitHub Issue/PR comment box and replace the clickable poster block below with the generated https://github.com/user-attachments/assets/<id> URL on its own line. -->
<p align="center">
  <img src="docs/assets/dsh-responsibilities-en.png" alt="How DeepSeek Harness and MOGO divide responsibilities" width="760">

</p>

<p align="center">
  <a href="https://www.himovo.com/en/#product-video"><strong>▶ Play on MOVO Website (1080P HD · 04:15)</strong></a> ·
  <a href="https://www.himovo.com/videos/movo-v4-cn.mp4"><strong>Direct MP4 Stream</strong></a>
</p>

This repository contains the self-hosted MOGO Open-Source Edition, currently at release **0.2.13**. The complete change history is in [`CHANGELOG.md`](CHANGELOG.md).

## Relationship to open-source MOGO

MOGO is not a platform written from scratch. It is the enterprise evolution of the open-source MOGO project, a comparatively complete starting point. Five capabilities the upstream project already proved are treated as a "do not rebuild" boundary:
| Highlight | What you will see |
| --- | --- |
| **01 · End-to-End Task Delivery** | Hand over deep research, editable PPT/document generation and scheduled tasks in a single prompt. |
| **02 · Private Models & Access Control** | Connect private LLM endpoints with fine-grained department, role and user permissions. |
| **03 · Tri-Engine Enterprise Knowledge** | Combine **RAG**, **LLM Wiki** and **Knowledge Graph** for grounded, traceable answers. |
---
## Start in 5 Minutes
With **Git** and **Docker Desktop** (or Docker Engine with Docker Compose v2) installed:

| Capability MOGO leads on | What it provides |
| --- | --- |
| Containerised self-hosting | One-command multi-service Docker Compose deployment, CLI launcher and backup/restore — the production operations base is ready |
| Docling multi-format parsing | PDF / DOCX / XLSX / PPTX / CSV plus LibreOffice preview, with complete document understanding |
| Content and file generation | Reports, articles, PPTX, spreadsheets, PDF, translation and form filling — a clear differentiator against comparable solutions |
| Multiple Agent forms | Browser Agent, Code Agent and sub-agents (desktop), covering rich execution shapes |
| SkillHub ecosystem | Enterprise knowledge research, citation evidence, Skill marketplace and ZIP installation — the knowledge loop and distribution model are in place |

MOGO only **adds** on top of these five; every new capability belongs to one of the three lines below.

## Line one: the spec-kit SDD workflow

MOGO adopts [spec-kit](https://github.com/github/spec-kit) Spec-Driven Development so that every capability addition becomes a traceable specification asset instead of a scattering of commit history.

The `.specify/` and `specs/` directories carry that contract:


```text
.specify/                 # spec-kit workflows, templates and project constitution
  memory/constitution.md  #   constitution: agent operating rules, boundaries, quality gates
  templates/              #   spec / plan / tasks templates
  scripts/bash/           #   create-new-feature, setup-plan and friends
  workflows/speckit/      #   workflow registry

specs/                    # 67 feature specifications (001–067), each with a complete chain
  001-gatekeeper-governance/
  ...
  020-platform-multi-tenancy/
  021-unified-context-address/
  022-security-hardening/
  023-observability-resilience/
  024-deployment-hardening/
  025-api-contract-hardening/
  026-performance-scalability/
  027-mongo-to-panweidb-migration/
  028-user-web-trajectory-tab/
  029-user-web-sso-receiver/
  030-ontology-data-permission/
  031-model-provider-discover/
  032-eval-gate/ … 044-multi-agent-modes/   # AgentOS integration batch (032–044, 13 new features, 2026-10-23)
  045-asset-center/                          # 2026-10-29 asset hub (spec/plan/tasks/checklist, 15/15)
  046-project-dimension/                     # 035/042 dimension convergence batch (046–048, 2026-10-31)
  047-quota-discoverability/
  048-business-line-removal/
  049-project-members/                     # project members + project-layer quota convergence (2026-11-05)
  050-sop-human-handoff/                     # 2026-11-09 StaffDeck integration batch (050–053)
  051-digital-employee-profile/
  052-team-collaboration-mode/
  053-plaza-template-distribution/
  054-resource-center/                       # 2026-11-25 platform-resource hub
  055-menu-management/                       # sidebar menu overlay layer (2026-11-25)
  056-unified-approval-kernel/               # 2026-11-12 design-review remediation (056–059)
  057-pg-compat-capability-list/
  058-identity-pricing-quota-consistency/
  059-fail-closed-cross-service/
  060-threeflows-p3-remediation/             # 2026-11-16 three-flow P3 closure
  061-approval-kernel-cutover/               # 2026-11-16 kernel becomes authoritative
  062-offline-package-auto-collection/       # 2026-11-17 offline-package export unblocked
  063-asset-approval-center-merge/           # 2026-11-19 asset approvals into the center
  064-project-quota-merge/                   # 2026-11-20 project quota into traffic split
  065-deferred-plugin-on-demand/             # 2026-11-26 deferred plugin loading
  066-session-capability-preferences/        # 2026-11-26 per-user capability defaults
  067-composer-capability-picker/            # 2026-11-26 in-session capability picker
  INDEX.md                # specification index
```

All 67 feature directories hold `spec.md` (requirements and acceptance), `plan.md` (technical approach) and `tasks.md` (the executable breakdown); all carry `checklists/requirements.md` (quality checklist) and `quickstart.md`. Eight of them (001, 007, 008, 009, 010, 020, 025, 026) additionally carry a `contracts/` directory.

They fall into these groups:

- **17 gap-closing features** (001/002/007–021) — the original backlog plus the platform and context-address scope. **All 17 `tasks.md` files (354 items) are checked off**, with implementation and tests landed together.
- **5 quality-hardening features** (022–026) — split out of the 2026-10-11 QualityForge full-repository QA audit (412 tasks in total). **Status (updated 2026-10-26): all five have landed their machine-reachable scope — 022 security-hardening fully implemented (58/58); 023 observability-resilience fully implemented (126/126); 024 deployment-hardening 112/119 (remaining 7 = real-environment drills T081/T085/T086/T106/T107 and real docker daemon B004/B005); 025 api-contract-hardening fully implemented (52/52); 026 performance-scalability 56/57 (remaining T041 = real horizontal-scaling load test).** Remaining gaps are environment-only and are deliberately left unchecked (see each spec's `tasks.md` 保留项). The former spec-level blocker — 023's eight open questions (OQ-1~OQ-8) — was resolved via `/speckit-clarify` on 2026-10-24 (Loki / Tempo / pybreaker / local disk + S3-compatible offsite / IM webhook + email / SLO 99.9%·P99<3s / RTO≤30min·RPO≤15min / single-host drill, declared honestly), so all four specs now have zero spec-level blockers (see [Quality hardening: 022–026](#quality-hardening-022026) below).
- **4 retrospective features** (003–006) — re-document capabilities the upstream project already had. They originally shipped without `tasks.md`; it was backfilled on 2026-10-11 (141 items).
- **1 data-backend migration** (027) — an opt-in MongoDB → PanWeiDB (openGauss kernel) migration whose compatibility layer (R1: a Motor/PyMongo-compatible facade), aggregation-pipeline compiler + bulk_write wiring (R2) and 44-table relational flattening (R3) have all landed. The default backend is still **MongoDB**; PanWeiDB is enabled opt-in via `MOGO_DATA_BACKEND=panweidb`, and rollback is a single environment variable — no code change.
- **4 data-backend and user-web experience features** (028–031) — both user-web experience features (028–029) landed on 2026-10-15: 028 promotes the per-message execution process to a session-level Chat/Trajectory dual tab, and 029 turns user-web into an SSO receiver so an external portal's logged-in users enter the workspace without a second login; 030 adds per-ontology data-scoped permission (P1, 2026-10-16); 031 adds model-provider discover with multi-protocol support including Anthropic / Gemini / Ollama (P1, 2026-10-18) (see [Data backend and user-web experience: 027–031](#data-backend-and-user-web-experience-027031) below).
- **13 AgentOS integration features** (032–044) — the 2026-10-23 enterprise Agent OS product-landing batch: 13 brand-new features (eval gate, canary rollout, credential encryption, cost attribution, trust rating, unified portal, egress sandbox, visual orchestration, model-tier routing, connector market, three-level quota, session replay, multi-agent modes); each carries spec/plan/tasks/checklist and the code landed on 2026-10-24 (see [AgentOS integration batch: 032–044](#agentos-integration-batch-032044) below).
- **1 asset-center hub** (045) — added 2026-10-29: a unified `(asset_type, asset_key)` coordinate over Skills / capability assets (MCP / tools / connectors) with a catalog page, four status badges (rating / listed / claimed / in-use) and drill-down, wired into portal listing and the approval view; 15/15 tasks landed with `test_capability_assets_admin.py` 5 passed (see [Asset center: 045](#asset-center-045) below).
- **3 dimension-convergence features** (046–048) — the 2026-10-31 "035/042 口径收敛" batch, code landed 2026-11-01: 046 unifies the three same-named "project" concepts into one (project = working directory, `desktop_projects` → `projects`), 047 makes 042's three-level quota discoverable (dedicated 项目管理 menu + `?open=quota` deep link + 配额异常 dashboard card), 048 removes the business-line dimension (no write-side producer, guaranteed single-bucket fake data); all three carry spec/plan/tasks/checklist/quickstart, 046 34/34 · 047 30/30 · 048 13/13 (see [Dimension-convergence batch: 046–048](#dimension-convergence-batch-046048) below).
- **1 project-members convergence** (049) — 2026-11-05: project membership moved back into the project centre and the project-layer quota converged onto the same traffic-split model, so a project has one owner list and one quota source.
- **4 StaffDeck integration features** (050–053) — the 2026-11-09 batch that lifts approval from the tool-call layer to the business-flow layer (050: a `human_approval` node in the orchestration DAG with approve / reject / timeout branches and cross-process resume, the six existing modes untouched), adds the digital employee as an assembly unit (051: capability whitelist + knowledge base + memory scope + model + Harness profile + SOP binding, every execution still passing the 001 six-layer gate), adds the seventh orchestration mode `team` (052: the leader decomposes and assigns, members run asynchronously, material lands on a team blackboard, review can send work back within a round cap), and turns the asset market into a template plaza (053: employee and SOP templates are claimable copies that reuse the 045 coordinate, 016 market, 001 approval and 032 gate); 27/27 · 30/30 · 22/22 · 29/29.
- **1 resource centre** (054) — 2026-11-25: the platform-resource pages (DSH plugins, memories, model centre, knowledge documents, ontology grants, hook rules) get one grouped entry point instead of six root-level siblings, with the boundary against 045 stated explicitly — 054 owns platform resources, 045 owns claims, ratings and listing; 17/17.
- **1 menu-overlay feature** (055) — 2026-11-25: sidebar display metadata (label / visibility / order / icon) becomes editable under 权限中心 → 菜单管理. The route table stays the single source of truth and the backend stores only a diff overlay, so a new route shows up in the menu without any configuration; 25/25.
- **4 design-review remediation features** (056–059) — the 2026-11-12 structural-remediation batch: 056 collapses three approval implementations onto one `ApprovalKernel` with a single todo surface (`/approvals-center`), 057 turns the PG compatibility layer's supported aggregation stages and cursor methods into a machine-checked list (`make check-pg-compat`), 058 single-sources IDs, usage, price and quota (time-ordered 32-hex primary keys instead of ad-hoc `uuid4().hex`), and 059 makes fail-closed the explicit cross-service default with one authoritative contract; 39/39 · 24/24 · 27/27 · 25/25.
- **2 three-flow closure features** (060–061) — 2026-11-16: 060 closes the P3 gaps (tenant purge ordering, approval mirror, action receipts), and 061 moves tool-approval authorisation onto the kernel after the shadow reconciliation ran with zero differences, with A4 receipts enforced in production; 18/18 · 14/14.
- **3 offline-package and consolidation features** (062–064) — 062 (2026-11-17) wires the never-connected offline-package collection side and clears the export 503, 063 (2026-11-19) merges asset approvals into the approval centre so portal claims no longer detour to a second page, and 064 (2026-11-20) folds the standalone project-quota page back into the traffic-split tabs and drops the leftover shell; 25/25 · 10/10 · 13/13.
- **3 capability-control features** (065–067) — 2026-11-26: 065 loads plugin runtimes on demand instead of eagerly into every session profile (deferred tool contract plus a lazily started isolated plugin child runtime), 066 gives an ordinary user per-account capability defaults (`GET`/`PUT /me/capability-preferences`, optimistic locking) plus a per-session baseline, and 067 adds the in-session picker for plugins / knowledge / skills / ontology / memory on top of that baseline without writing back to the stored defaults; 37/37 · 20/21 · 18/20 (the unchecked items are documented as deliberately deferred).

Interface contracts live in two places: the 7 T998 contracts in the top-level [`contracts/`](contracts/) (`orchestration`, `self-evolution`, `session-versioning-contract`, `harness-config`, `a2a-gateway`, `memory-context-contract`, `performance`), plus 8 per-feature `contracts/` directories inside `specs/` ([`001/contracts/gatekeeper.md`](specs/001-gatekeeper-governance/contracts/gatekeeper.md), [`007/contracts/resilience.md`](specs/007-llm-gateway-resilience/contracts/resilience.md), [`008/contracts/dashboard.md`](specs/008-ops-dashboard/contracts/dashboard.md), [`009/contracts/hooks.md`](specs/009-hooks-interception/contracts/hooks.md), [`010/contracts/orchestration.md`](specs/010-dag-orchestration-engine/contracts/orchestration.md), [`020/contracts/tenants.md`](specs/020-platform-multi-tenancy/contracts/tenants.md), [`025/contracts/`](specs/025-api-contract-hardening/contracts/) — yaml contracts + validation rules, [`026/contracts/performance.md`](specs/026-performance-scalability/contracts/performance.md)).

[`specs/INDEX.md`](specs/INDEX.md) is the authoritative inventory: it groups the 67 features into retrospective (003–006), gap-closing (001/002/007–019 and 021), newly-added platform scope (020), the quality-hardening set (022–026), the data-backend migration (027), the user-web / data-permission / model-discover experience set (028–031), the AgentOS integration batch (032–044), the asset-centre hub (045), the dimension-convergence batch (046–048), the project-members convergence (049), the StaffDeck integration batch (050–053), the resource centre (054), menu management (055), the general design-review remediation (056–059), three-flow P3 remediation (060), approval-kernel cutover (061), the offline-package and consolidation batch (062–064) and the capability-control batch (065–067), and records the clarify decisions behind each threshold.

The payoff is that every enterprise capability has a documented requirement source, acceptance criteria and test evidence. The mapping from specifications to UI touch points is recorded in [`SDD界面呈现对照表.md`](SDD界面呈现对照表.md).

## Line two: enterprise capability hardening

The hardening backlog comes from [`企业级智能体功能补强规划.md`](企业级智能体功能补强规划.md) and is sequenced P0 → P1 → P2. **All 15 backlog items are implemented and covered by tests** (the governance item itself spans several sub-capabilities: the six-layer gate, the risk matrix, permission codes and redaction). "Implemented" here means library code plus unit tests, all green; four of them (the 001 six-layer gate on the runtime side, 007 gateway resilience, 009 hooks, 002 session versioning) have completed **production wiring + UI delivery** — see the wiring notes in [`SDD界面呈现对照表.md`](SDD界面呈现对照表.md) §4.
The launcher pulls the official prebuilt images, waits for services to become healthy and prints the setup address. No `.env` file or local image build is required. Windows users should run MOVO inside an Ubuntu WSL 2 distribution; see the [online quick-start guide](https://www.himovo.com/en/guide/getting-started.html).
<details>
<summary><strong>Mainland China mirror (<code>--mirror cn</code>) &amp; image registry notes</strong></summary>
For users in mainland China, use `./movo --mirror cn up` to pull both MOVO and its MongoDB, Redis, Weaviate and Alpine images from the public Beijing ACR mirror. The default `./movo up` continues to use GHCR and Docker Hub. Mirror selection is explicit rather than inferred from language or IP address; no `.env` changes are required. Use the same flag with `update` when upgrading. The China mirror supports `linux/amd64` and `linux/arm64`; Docker selects the matching image for the host. Source builds remain `./movo up --build` without a mirror flag.
If `.env` pins `MOGO_VERSION`, the same tag must exist in the selected registry. The China mirror initially publishes `latest` and the immutable `candidate-<commit SHA>` tag; it does not automatically contain every GHCR release tag. Back up your data before switching an existing deployment between registries.
</details>
> Got MOVO running? Please click **Star** in the upper-right corner—it helps more developers discover the project.
---

### P0 — the compliance entry ticket: production availability

| Capability | What it delivers |
| --- | --- |
| **Gatekeeper six-layer gate** | Identity → RBAC → redaction → approval → quota → audit as one serial chain. R4 red-line actions cannot be overridden by any layer. |
| **Risk grading and autonomy matrix** | R0–R4 tool risk tiers plus an L1–L5 × R0–R4 autonomy matrix (25 cells) that turns ad-hoc "approve the sensitive tool" prompts into systematic, graded delegation of authority. |
| **Fine-grained RBAC permission codes** | `<resource>:<action>[:<target>]` codes with three-level isolation and fail-closed behaviour, replacing coarse job-role checks. |
| **PII redaction** | Private keys, national IDs, bank cards and phone numbers handled by `mask` / `remove` / `hash` / `abstract` policies — applied both at runtime and when a session is saved or shared, with reversible placeholders and read-only clones. |
| **LLM gateway resilience** | Primary → standby failover, a degradation chain that steps down through fallback models, exponential-backoff retry, and usage and cost metering. |
| **Operations dashboard** | A four-dimension cockpit in the admin console: cost, usage, quality and trends. |

### P1 — reliable execution and session hand-off

| Capability | What it delivers |
| --- | --- |
| **Hooks interception** | Five lifecycle events (SessionStart / PreToolUse / PostToolUse / SessionEnd / MemoryCommit) with timeout protection, fail-closed semantics and declarative rules (`deny_tool` / `require_field` / `observe`). PreToolUse ships with tool > session > tenant precedence and a ≤5 s latency budget. |
| **DAG orchestration engine** | Four modes (sequential / supervisor / hybrid / graph), topological sorting with cycle detection, conditional skipping with tri-state fail-closed evaluation and tracing, and node-level exponential-backoff retry. |
| **Session and workflow versioning** | Session `commit` builds a linear timeline, one-time `share` links hand over requirements, discussion and execution context, and co-presence lets several people work in the same session. Workflow definitions are versioned through the orchestration engine. |

### P2 — scale-out ecosystem: nine self-evolving and ecosystem capabilities

The third tier of the backlog holds **nine** planned capabilities, all implemented and covered by tests:

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 1 | **Dream Cycle self-evolution** | Friction capture → candidate ranking → improvement MR (Jaccard ≥ 0.7, sample ≥ 5, draft intermediate state) plus low-adoption retirement (14 days / ≥20 exposures / <10%), with configurable end-to-end audit | [011](specs/011-dream-cycle-self-evolution/) |
| 2 | **A2A Agent interop gateway** | AgentCard (Dify-first) + three JSON-RPC methods + idempotent task ids + outbound client (30 s timeout / failover / backoff) with governance-refusal short-circuit | [012](specs/012-a2a-agent-gateway/) |
| 3 | **Multi-IM entry points** | ChannelRouter (register / enable / disable, read-only) + session-channel binding + webhook entry with unified audit | [013](specs/013-multi-im-entry/) |
| 4 | **Business-system semantic index** | Entity pointer index (never writes to business databases) reusing the retrieval client, with citation anchors on hits | [014](specs/014-business-semantic-index/) |
| 5 | **Knowledge graph layer** | Nodes and edges with multi-hop traversal (CycleGuard) and mutual-exclusion / transitive / cardinality constraints (flagged, not blocking) | [015](specs/015-knowledge-graph-layer/) |
| 6 | **Skill marketplace hardening + consolidation loop** | Quality scoring, rollback and low-quality marking; the loop connects session → experience → Skill draft | [016](specs/016-skill-market-hardening/) |
| 7 | **Three-scope memory** | personal / project / department visibility (v0.2.7 D4 renamed from workspace / org, no runtime compatibility layer) with promotion authorization, 30-day decay and scope-filtered RAG ordering, plus the L0 / L1 / L2 density axis and progressive retrieval | [017](specs/017-three-scope-memory/) |
| 8 | **Capability asset registration** | Four-part contract, scan de-duplication, governance views, status approval and the `a2a_exposed` marker | [018](specs/018-capability-asset-registration/) |
| 9 | **Elastic Harness profiles** | Three-layer profile override chain, layer switches and a compliance floor (R4 always denied) wired into the Gatekeeper | [019](specs/019-harness-elastic-config/) |

### New scope beyond the backlog

Two capabilities sit outside the 15-item backlog. Both were added afterwards as new scope and carry their own spec, plan, checklist and tasks; 020 additionally ships a `contracts/` directory and a `quickstart.md`:

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 10 | **Platform multi-tenancy** | Tenant provisioning on top of the existing `tenant_id` partitioning: a `tenants` master table, one platform administrator (`__platform__`) created by the first-run bootstrap, mandatory tenant selection at login, archive / restore / purge lifecycle with audit and tombstones, and unlimited quota by default | [020](specs/020-platform-multi-tenancy/) |
| 11 | **Unified context address space** | One `mogo://` grammar across four roots (memory / resource / skill / session) with a virtual router, per-tenant adapters, delegated visibility and a unified retrieval trace. The address layer never re-decides authorization — it forwards to the owning spec. The first tenant is memory, which also gains the L0 / L1 / L2 density axis and progressive retrieval | [021](specs/021-unified-context-address/) |

Together the nine backlog items point at the same target: stringing **session → experience → Skill** into one line, so that one person's session becomes the starting point for a team and for later automation. Platform multi-tenancy (020) extends the reach from a single enterprise to many, on one deployment — the existing deployment semantics were "one deployment, one enterprise". The unified context address space (021) then gives every capability one addressable context: a memory, a Skill, a session and a resource are all reached through the same `mogo://` grammar instead of four ad-hoc APIs.

#### Quality hardening: 022–026

The 2026-10-11 QualityForge full-repository QA audit (964 items) surfaced 283 P0/P1 defects that needed new capability rather than a point fix, so they were split into five features — one per risk domain. Each runs the full spec → plan → tasks → checklist chain (412 tasks in total). **Landing status (updated 2026-10-26): 022 fully implemented (58/58); 023 fully implemented (126/126); 024 112/119 (remaining 7 are real-environment drills / real docker daemon); 025 fully implemented (52/52); 026 56/57 (remaining T041 is a real horizontal-scaling load test).** 023's OQ-1~OQ-8 gate was cleared by the 2026-10-24 clarify round:

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 12 | **Security hardening** | 96 P0/P1 defects closed across seven domains (authentication, MFA, tokens, authorisation, input, data, supply chain): a unified password/MFA policy, 1-hour access tokens with one-time refresh rotation and whole-family replay revocation, idle and absolute session timeouts, per-service credentials bound to `service_id`/`tenant_id`/`user_id`, AES-GCM storage with masked responses, an explicit CORS origin allow-list, SSO ticket exchange that keeps tokens out of URLs and browser history, a TLS-terminating gateway, a tamper-evident audit chain in a separate database, and a repository-wide secret-scan gate | [022](specs/022-security-hardening/) |
| 13 | **Observability and resilience** | 74 P0/P1 defects across logging, tracing, metrics, alerting, fault tolerance and recovery | [023](specs/023-observability-resilience/) |
| 14 | **Deployment and release hardening** | 42 P0/P1 defects across deployment security, artefacts, canary release, rollback and disaster recovery | [024](specs/024-deployment-hardening/) |
| 15 | **API contract and semantics** | 50 P0/P1 defects across semantics, error handling, contracts and evolution — including a static check that no GET route writes to the database. **Fully landed (2026-10-26, 52/52): unified `ErrorResponse` (RFC 9457 + compat keys), `X-Trace-ID` middleware, cross-service error-code uniqueness CI gate, plus contract/OpenAPI/versioning gates across all three services.** | [025](specs/025-api-contract-hardening/) |
| 16 | **Performance and scalability** | 51 P0/P1 defects across performance baselines, database, cache, frontend and scaling, with p95 latency regression guards | [026](specs/026-performance-scalability/) |

### Data backend and user-web experience: 027–031

Four specs landed after the hardening waves — one data-backend migration, two user-web experience upgrades, one ontology data-permission feature and one model-provider discover feature. Each carries its own spec, plan and tasks. The two user-web features (028–029) are implemented on main; for 027 the compatibility layer (R1), aggregation/bulk_write wiring (R2) and relational flattening (R3) have all landed, while the data layer still defaults to MongoDB and PanWeiDB is selectable via `MOGO_DATA_BACKEND`:

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 17 | **Data backend migration: MongoDB → PanWeiDB (opt-in)** | An opt-in backend `MOGO_DATA_BACKEND=panweidb` (OpenGauss kernel) shipped behind a Motor/PyMongo-compatible facade (R1), with an aggregation-pipeline compiler + bulk_write wiring (R2) and 44-table relational flattening (R3) all landed; the default backend remains **MongoDB** and existing call sites keep working unchanged — rollback is a single environment variable, no code change | [027](specs/027-mongo-to-panweidb-migration/) |
| 18 | **user-web session-level Chat / Trajectory tabs** | The per-message collapsible execution process is promoted to a session-level "Trajectory" tab sitting next to "Chat". The two views are projections of the same V3 events, so the switch is a pure front-end view change with zero data-layer additions: per-session (pane) tab memory, default "Chat", bilingual labels, and `v-show` switching that never interrupts an in-flight stream — `ChatWindow.vue` itself stays untouched. Route C deliberately keeps four boundaries: no embedded official dsh web (iframe), no direct call to its `/api`, no `@deepseek-ai/dsh-client-ui-*` dependency (React + cordis vs Vue 3), and no bypass of chat-api governance (multi-tenancy / quota / enterprise-skill admission / approval / Mongo persistence) | [028](specs/028-user-web-trajectory-tab/) |
| 19 | **user-web SSO receiver** | Users already logged into an external portal enter the MOGO user workspace without a second login. Four decisions are fixed: accounts match on the shared primary key `id` (not email/login_name), no JIT provisioning, multi-tenant users go through the existing tenant-selection challenge, and tickets cross domains via `state=`/POST (no shared cookie). The portal backend mints a one-time HMAC ticket through the 022 service identity (`POST /api/auth/portal-ticket`, 60 s TTL); user-web exchanges it on startup (`POST /api/auth/portal-exchange`) and reuses the existing `_create_session()`. Replay and expired tickets are rejected by constant-time `hmac.compare_digest` with accept-once, the signing key is the independent `PORTAL_SSO_SECRET` and is rotatable, and any failure falls back to the login dialog instead of a dead page | [029](specs/029-user-web-sso-receiver/) |
| 20 | **ontology data permission** | A data-scope permission layer over the existing ontology domain, orthogonal to RBAC: `mesc_ontology_grant` / `mesc_ontology_class_detail` / `mesc_ontology_perm_audit` plus a general `sys_config` toggle. Runtime resolves visible ontologies per `(tenant_id, user_id)` with fail-closed semantics and 60 s cache; retrieval filters by `ontology_id`. Admin side ships 13 routes plus 1 internal endpoint, a full-list view and a per-user grant dialog. Dual-backend (Mongo + PanWeiDB) both populated; unimplemented rows flagged in tasks | [030](specs/030-ontology-data-permission/) |
| 21 | **model provider discover & multi-protocol** | admin-web 「新增模型配置」免手填模型 ID: backend `POST /api/models/discover` calls the configured provider's real API to pull the model list; frontend 「获取列表」 popup pre-fills the form. Discovered protocols expanded from OpenAI/Azure to Anthropic Claude, Google Gemini and Ollama (local); three new protocol seeds plus dedicated `SetupModelFields` hints per type; five-value `provider_type` system贯穿 seed/setup/connection-test/frontend | [031](specs/031-model-provider-discover/) |

### AgentOS integration batch: 032–044

Thirteen features close the gap between MOGO and the *Enterprise Agent OS* product-landing plan (2026-10-15) and its code-level assessment (`MOGO-AgentOS整合方案.md`). Each is a brand-new feature — spec/plan/tasks were written before implementation (unlike 027/030/031, which were retrospective) — and all 13 landed on 2026-10-24. Per ADR-7, the mobile surface is covered by the 013 multi-IM entry (no separate mobile or desktop client):

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 22 | **Eval gate** | A golden test set plus a publish-time evaluation with hard pass/fail thresholds (hallucination reframed as citation-support rate / refusal-correctness / task-success); an under-performing Agent is refused at `publish()` | [032](specs/032-eval-gate/) |
| 23 | **Canary rollout** | Percentage ramp 1%→10%→50%→100% with shadow dual-run (non-polluting) plus rollback — extends 016's per-tenant canary to ratio stepping | [033](specs/033-canary-rollout/) |
| 24 | **Credential encryption** | Wires 022's AES-GCM / KMS path (built, never called) into tool-credential storage — encrypt on write / decrypt on read / mask in response — plus a plaintext migration; Agent-side server injection is unchanged | [034](specs/034-credential-encryption/) |
| 25 | **Cost attribution** | Adds department / Agent / space / business-line dimensions (four new `agent_id` instrumentation points on `TokenUsageRecord`), six-dimension roll-up and per-call drill-down with single-call cost — replacing 008's placeholder | [035](specs/035-cost-attribution/) |
| 26 | **Trust rating** | Asset trust tiers L1–L4 (experiment → critical, dual review) bound to permissions; maps onto 001's L1–L5 × R0–R4 matrix (caps autonomy); auto-downgrades after 3 weeks below threshold | [036](specs/036-trust-rating/) |
| 27 | **Unified portal** | user-web app portal: catalog → self-service claim → 001 approval → ready-to-use; Web form (ADR-7), distributed via 029 SSO and IM | [037](specs/037-unified-portal/) |
| 28 | **Egress sandbox** | Outbound domain allow-list (default-deny + audit + hot reload) for HTTP tools / browser Agent; the script sandbox's network-deny semantics promoted to unified egress control; remote sandbox kept as a contract reservation | [038](specs/038-egress-sandbox/) |
| 29 | **Visual orchestration canvas** | The 010 engine's front-end canvas (vue-flow): canvas ↔ YAML two-way round-trip (YAML is authoritative), reusing the existing node / tool selectors | [039](specs/039-visual-orchestration/) |
| 30 | **Model-tier routing** | Routes by task complexity (rule-based) across light / main / flagship tiers; backfills the missing `model_routing.yaml`; divides work with 007 (routing picks the cheapest fit, degradation picks the fallback) | [040](specs/040-model-tier-routing/) |
| 31 | **Connector market** | Pre-set connector templates (first 10–20, count not promised) with a "create from template" wizard; upgrades rather than parallels the existing enterprise-tool connections; credential hosting depends on 034 | [041](specs/041-connector-market/) |
| 32 | **Three-level quota** | Quota extended from tenant + user to team/project + tenant + user (teams reuse the department tree, projects are new groups); three levels take the minimum; 001's gate layer gains three-level semantics with zero changes | [042](specs/042-three-level-quota/) |
| 33 | **Session replay** | 028's trajectory promoted from read-only display to jump-to replay: Stage 1 (front-end-only projection — timeline + jump + drill-down, zero backend change) is the MVP; Stage 2 (true replay) is pre-research only | [043](specs/043-session-replay/) |
| 34 | **Multi-agent modes** | 010 engine gains `round_robin` (three configurable selection strategies) and `debate` (round cap + three convergence conditions); the existing four modes are unchanged | [044](specs/044-multi-agent-modes/) |

Wave 1 (governance closed loop) = 032 + 033 + 034; Wave 2 (operations & product completeness) = 035 + 036 + 037 + 038; Wave 3 (ecosystem experience) = 039–044, picked by resource availability.

### Asset center: 045

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 35 | **Asset center hub** | A unified `(asset_type, asset_key)` coordinate joining Skills / capability assets (MCP / tools / connectors) into one catalog page (`GET /api/v1/capabilities/list`): four status badges (rating / listed / claimed / in-use) with drill-down, wired into the portal listing picker and the approval view. 2026-10-29, tasks 15/15, `test_capability_assets_admin.py` 5 passed | [045](specs/045-asset-center/) |

### Dimension-convergence batch: 046–048

Three features close the gap left by 035 (cost attribution) and 042 (three-level quota): the "project" concept had no real data and 042's quota entry was unreachable. All three landed on 2026-11-01 (retrospective spec: code first, spec backfilled, same treatment as 027/030/031):

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 36 | **Project dimension unified** | Collapses the three same-named "project" concepts (user-web working directory / chat-api `desktop_projects` / 042 `quota_projects`) into one — project = working directory: `desktop_projects` → `projects` collection, a default `"default"` project, `chat_sessions.project_id`, gateway binding back-reference, full backfill, sidebar + dashboard read-switch and 042 project-layer `scope_id = project_id`. Tasks 34/35 (one manual browser acceptance left) | [046](specs/046-project-dimension/) |
| 37 | **Quota discoverability** | Makes 042's implemented three-level quota actually findable: a dedicated 项目管理 menu, a fixed `?open=quota` deep link, a "配额异常" dashboard card, "团队" → "部门" copy (identifier kept) and cross-service consistency tests + tz unification. Tasks 30/31 | [047](specs/047-quota-discoverability/) |
| 38 | **Business-line removal** | Deletes the business-line dimension (no write-side producer, guaranteed single-bucket fake data): backend `_resolve_business_line` + `businessLineAttribution`, front-end labels/types, test assertions; the cost section goes from 6 segments to 5. Tasks 13/13 | [048](specs/048-business-line-removal/) |

### Project-members convergence: 049

One read-path fix plus one capability extension, closing the leftovers of 042/046 and adding members to `projects` (ADR-9):

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 39 | **Project members + project-layer quota convergence** | Admin "project management" read path switched from the retired `quota_projects` (0 rows) to the 046 `projects` table; `projects` gains `member_user_ids` (user-web "…" member picker, department-filtered multi-select from `end_users`); visibility becomes "mine ∪ I'm a member"; project-layer quota = sum of members' (incl. creator) cycle token usage, in sync across both `quota_policy.py` services; `quota_projects` retired. Tasks 23/25 | [049](specs/049-project-members/) |

### StaffDeck integration batch: 050–053

Four features lift the platform from "a tool that executes one request" to "an org unit that runs a business flow". Spec-first, all landed 2026-11-09:

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 40 | **SOP human handoff** | Approval moves up from the tool-call layer to the business-flow layer: the 010 DAG gains a `human_approval` node (`services/chat-api/app/orchestration/human_approval.py`) with approve / reject / timeout branches and cross-process resume, so a flow can pause on a person and continue from a different worker. The six existing orchestration modes are untouched. Tasks 27/27 | [050](specs/050-sop-human-handoff/) |
| 41 | **Digital employee profile** | A digital employee becomes an assembly unit: capability whitelist + knowledge base + memory scope + model + Harness profile + SOP binding, versioned as one object. Every execution still passes the 001 six-layer gate — the profile narrows capability, it never widens it. Tasks 30/30 | [051](specs/051-digital-employee-profile/) |
| 42 | **Team collaboration mode** | The seventh orchestration mode `team`: the leader decomposes and assigns, members run asynchronously, material lands on a team blackboard, and review can send work back within a round cap. Tasks 22/22 | [052](specs/052-team-collaboration-mode/) |
| 43 | **Plaza template distribution** | The asset market turns into a template plaza: employee and SOP templates are claimable copies that reuse the 045 `(asset_type, asset_key)` coordinate, the 016 market rules, 001 approval and the 032 eval gate. Tasks 29/29 | [053](specs/053-plaza-template-distribution/) |

### Resource centre and menu overlay: 054–055
## What MOVO Provides
| Capability | What you can do |
| --- | --- |
| **DSH-native Agent runtime** | Use planning, tool calls, Skills, sub-agents and governed execution through the bundled DSH Runtime Host. |
| **Tri-engine enterprise knowledge** | Combine **RAG**, **LLM Wiki** and **Knowledge Graph** with web search and multi-round research, retaining citations and supporting evidence. |
| **Document & multimodal intelligence** | Parse PDF, DOCX, XLSX, PPTX, CSV and Markdown files, including images, charts and other visual content. |
| **Content & file generation** | Create reports, articles, editable PPTX decks, spreadsheets, PDFs and Markdown deliverables. |
| **Skills, Tools & MCP** | Reuse workflows and connect HTTP or MCP services to enterprise business systems. |
| **Automation & governance** | Schedule tasks, require approval for sensitive tool actions, trace executions and retain generated artifacts. |
| **Enterprise administration** | Manage organizations, users, roles, models, knowledge, Skills, Tools, audit records and runtime health. |

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 44 | **Resource centre** | Plugins / memories / models / knowledge / ontology get one grouped first-level entry (资源中心) instead of five root-level siblings. The boundary against 045 is explicit: 054 owns platform resources, 045 owns claims, ratings and listing. Tasks 17/17 | [054](specs/054-resource-center/) |
| 45 | **Menu management** | Sidebar display metadata (label / visibility / order / icon) becomes editable under settings → 菜单管理. The route table stays the single source of truth and the backend stores only a diff overlay, so a new route appears in the menu with zero configuration. Display only, not authorisation — hiding a menu does not block its URL, and 工作台 / 菜单管理 / 平台控制台 are locked. Tasks 25/25 | [055](specs/055-menu-management/) |

### Design-review remediation: 056–059

The 2026-11-12 general design review turned up structural problems rather than missing features; these four specs fix them and add machine checks so they cannot come back:

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 46 | **Unified approval kernel** | Three separate approval implementations collapse onto one `ApprovalKernel` (`services/common/approval_kernel.py`, vendored into each service with `make check-common` enforcing byte equality), with a single todo surface (`/approvals-center`) and one state machine. Tasks 39/39 | [056](specs/056-unified-approval-kernel/) |
| 47 | **PG compatibility capability list** | The PanWeiDB compatibility layer's supported aggregation stages and cursor methods become an explicit, machine-checked list: `make check-pg-compat` scans both dimensions, so an unsupported stage fails the gate instead of failing at runtime. Tasks 24/24 | [057](specs/057-pg-compat-capability-list/) |
| 48 | **ID / usage / price / quota single source** | Time-ordered 32-hex primary keys everywhere (the ad-hoc `uuid4().hex` bypass is gone; `scripts/check_uuid_hex_usage.py` guards it), and one authoritative source each for usage, price and quota. Tasks 27/27 | [058](specs/058-identity-pricing-quota-consistency/) |
| 49 | **Fail-closed across services** | The allow-on-error paths found in four places become explicit fail-closed defaults backed by one authoritative contract, checked by `scripts/check_fail_open_patterns.py`. Tasks 25/25 | [059](specs/059-fail-closed-cross-service/) |

### Three-flow closure: 060–061

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 50 | **Three-flow P3 remediation** | Closes the P3 leftovers across the asset / approval / runtime flows: tenant purge ordering, the approval mirror, and action receipts. Tasks 18/18 | [060](specs/060-threeflows-p3-remediation/) |
| 51 | **Approval-kernel cutover** | Tool-approval authorisation moves onto the kernel after the shadow reconciliation ran with zero differences, with A4 receipts enforced in production — writes without a receipt are rejected. Tasks 14/14 | [061](specs/061-approval-kernel-cutover/) |

### Offline packages and consolidations: 062–064

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 52 | **Offline package auto-collection** | Wires the collection side that was never connected (the export path returned 503) and keeps the sandbox image tag aligned with the running stack (`make check-sandbox-images`). Tasks 25/25 | [062](specs/062-offline-package-auto-collection/) |
| 53 | **Asset approvals into the approval centre** | Asset claims and listings now decide in the unified approval centre instead of a second page with its own state. Tasks 10/10 | [063](specs/063-asset-approval-center-merge/) |
| 54 | **Project quota into traffic split** | The standalone project-quota page folds back into the traffic-split tabs; the leftover shell and its dead API path are removed. Tasks 13/13 | [064](specs/064-project-quota-merge/) |

### Capability control: 065–067

This batch answers a single question — *which capabilities should a given session actually carry?* — in three layers: what the platform loads, what the account defaults to, and what this turn uses.

| # | Capability | What it delivers | Spec |
| :-: | --- | --- | :-: |
| 55 | **Deferred plugin loading** | Plugin runtimes stop being assembled eagerly into every session profile. The host receives only the tool contract (`deferredPlugins` / `runtimePlacement` in the `askai-dsh-host.v1` overlay) and starts an isolated plugin child runtime (`MOGO_DSH_PLUGIN_CHILD`, isolation key `deferred-plugin:`) when a tool is actually called. Requires a host that advertises `deferred-plugin-on-demand`; a locked image without it may not carry deferred sessions. Tasks 37/37 | [065](specs/065-deferred-plugin-on-demand/) |
| 56 | **Session capability preferences** | An ordinary account gets persistent capability defaults — `GET` / `PUT /api/v1/me/capability-preferences` with optimistic locking (409 on a stale `version`) — covering plugins, knowledge, skills, ontology, memory scope, model and upload policy. A new session snapshots them once through `GET /api/v1/sessions/{id}/capability-baseline`. Tasks 20/21 (one item documented as deferred) | [066](specs/066-session-capability-preferences/) |
| 57 | **In-session capability picker** | The composer gains a per-turn picker for plugins / knowledge / skills / ontology / memory, pre-filled from the 066 baseline and scoped so it can only narrow what the account already sees — never widen it — and it does not write back to the stored defaults. Tasks 18/20 (two items documented as deferred) | [067](specs/067-composer-capability-picker/) |

## Line three: multi-instance Agent runtime

In a single-instance deployment the Node DSH Runtime Host keeps kernel session state in process memory. Scale it out and any session request load-balanced to a different replica can no longer find its session.

MOGO implements the layer-A **sticky routing** design from [`docs/open-source-productization/agent-multi-instance-evaluation.md`](docs/open-source-productization/agent-multi-instance-evaluation.md):

- **Consistent hashing on `kernel_session_id`** — every request carries `X-Session-Id`, and a fronting nginx pins that session to one replica with `hash $http_x_session_id consistent`
- **Stable hashing** — `hashlib.sha256` rather than the process-randomised builtin `hash`, so a session still lands on the same replica after a restart
- **Backwards compatible** — with a single Runtime Host configured, behaviour is identical to before
- **Configuration** — `DSH_RUNTIME_HOSTS_URL` (comma separated) declares the replica list; `docker-compose.yml` ships three replicas plus the sticky LB

Contract tests cover hash stability and distribution, single-URL backwards compatibility, header propagation, and a **50 concurrent request × 3 replica session-affinity check**.

## Cases

[`docs/cases/`](docs/cases/README.md) holds two runnable end-to-end cases showing how MOGO's capabilities combine in real work. Both are covered by end-to-end tests that need neither an external LLM nor network access.

| Case | Type | Core capabilities |
| --- | --- | --- |
| [**Customer feedback triage**](docs/cases/single-agent-customer-feedback-triage.md) | Single agent · single Skill | Document parsing · Spreadsheet · RAG · PII redaction · approval · audit · cost dashboard |
| [**Competitor deep dive**](docs/cases/multi-agent-competitor-deep-dive.md) | Multi-agent · DAG graph | DAG orchestration · parallel execution · conditional skipping · failure propagation · report synthesis · cost aggregation |

**One is single-agent and the other multi-agent**, which illustrates the selection rule: use a single agent when the task boundary is clear and sub-tasks depend on each other in sequence; pay the context-rebuild cost of multiple agents only when sub-tasks have genuinely independent data sources and analysis modes.

### Case one: customer feedback triage

Support teams receive hundreds of items a day across tickets, email, community channels and in-app reports. Manual triage is slow and easy to let urgent issues slip. The case turns a batch of feedback (Excel / CSV / text) into a structured triage report in one pass: P0–P3 grading, module categorisation, identification of items needing immediate response, follow-up summaries, and an approval event once P0 volume crosses a threshold.

It ships a `customer_feedback_triage` Skill (templates, scripts and a validation contract) plus a runnable triage runtime, covering batch performance, P0 recall, zero PII leakage, approval triggering, cost accounting, audit completeness, session resume and Skill-package installability.

### Case two: competitor deep dive

Strategy teams need recurring deep research covering market, product, financial and sentiment dimensions — two to three weeks of manual work. The case orchestrates four parallel analysis sub-agents as a **DAG graph**, then a synthesis node cross-references their outputs into an analyst-grade report:

- The four analysis nodes **run in parallel** (their data sources are independent); the synthesis node waits for all of them
- **Conditional skipping**: financial analysis is skipped for a private competitor, with the reason stated in the report
- **Failure propagation**: one sub-agent failing does not stop the others; when fewer than three complete, the synthesis node is skipped and a degraded report is emitted instead of a misleading conclusion
- **Traceable evidence**: every claim carries an evidence id that can be looked up

This required a new YAML orchestration loader, so orchestration definitions can be maintained as declarative documents with topology and condition syntax validated at load time.

## Start in 5 minutes

> 想先把**可观测性与韧性栈**跑起来，用中文分步说明 → [quickstart.md](quickstart.md)
> （起监控 profile、启用三个服务、跑 T116/T117/T118 三剧本、退出码语义）。

With Git and Docker Desktop (or Docker Engine with Docker Compose v2) installed:

```bash
git clone https://cnb.cool/boncmogo/mogo.git
cd mogo
chmod +x mogo

# The gateway serves HTTPS by default and certificates are not committed, so
# generate a self-signed pair first (browsers will warn; fine for localhost).
# For a real deployment, drop your CA-issued server.crt/server.key here instead.
openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout server.key -out server.crt -subj '/CN=localhost' \
  -addext 'subjectAltName = DNS:localhost,IP:127.0.0.1'
bash deploy/tls/setup-certs.sh   # copies into deploy/tls/ and normalises the key mode to 0644

./mogo up --build
```

Then open:

```text
https://localhost/admin/setup
```

The launcher builds the images from this checkout (`--build`), waits for the services to become healthy and prints the setup address. The first run compiles both Vue apps, the Python services and the Node Runtime Host, so it needs network access to the npm and PyPI mirrors and takes several minutes; later runs reuse the cache. No `.env` file is required. HTTPS is on by default — certificates are **not** committed, so the `openssl` step above (or your own CA-issued pair) is a prerequisite; see [HTTPS and TLS certificates](#https-and-tls-certificates). Windows users should run MOGO inside an Ubuntu WSL 2 distribution; see the [Windows installation guide](docs/windows-installation.md).

## Open-Source Edition

A tenant created by the self-hosted setup flow is marked as `community`:

- No member-count limit;
- Billing and commercial plan enforcement are disabled;
- Self-managed model connections are enabled;
- Data and runtime services remain in your own deployment.

The repository includes the Web user workspace, administration console, desktop application (`apps/desktop-electron/`), conversation and Agent APIs, DSH Runtime Host, document parser and retrieval services, and Docker deployment configuration.

Both Web apps share one design system ([`docs/design-system.md`](docs/design-system.md)): semantic `--mg-*` tokens, light and dark themes, a compact/comfortable density toggle, and a single brand mark taken from `public/favicon.svg`. The administration console renders one full-width top bar — brand block, current page title and page actions — and its environment chip shows the **runtime** profile reported by the API (`/health` → `profile`), so a single image labels itself correctly as dev, test or production.

### Browser Agent and Code Agent

The self-hosted Web workspace supports chat, research, knowledge, files and content generation. To use **Browser Agent** or **Code Agent**, install the MOGO desktop client and connect it to your self-hosted MOGO service.

The desktop client provides the local browser session, code workspace, project terminal and Git integration these capabilities require. It is distributed separately as proprietary software; its source code is not included in this repository.
The self-hosted Web workspace supports chat, research, knowledge, files and content generation. To use **Browser Agent** or **Code Agent**, install [MOVO Desktop](https://www.himovo.com/en/download.html) (or build it from [`apps/desktop-electron`](apps/desktop-electron)) and connect it to your self-hosted MOVO service.
MOVO Desktop provides the local browser session, code workspace, project terminal and Git integration required by these capabilities. Its source code is included in this repository under [`apps/desktop-electron`](apps/desktop-electron) under the same [MOVO Community License](LICENSE); it is not built or installed by server Docker commands, and can be built locally following [`apps/desktop-electron/BUILDING.md`](apps/desktop-electron/BUILDING.md).

| Capability | Self-hosted Web | Desktop client |
| --- | :---: | :---: |
| Chat, research and enterprise knowledge | ✓ | ✓ |
| Document understanding and content generation | ✓ | ✓ |
| Browser Agent | — | ✓ |
| Code Agent, local projects, terminal and Git | — | ✓ |
| Requires a self-hosted MOGO service | ✓ | ✓, connects to that service |
| Source included in this repository | ✓ | ✓ (`apps/desktop-electron`) |

## 浏览器与系统支持矩阵

| 浏览器 | 支持版本 | 备注 |
| --- | --- | --- |
| Chrome / Chromium | 最近 2 个大版本 | 推荐浏览器 |
| Microsoft Edge | 最近 2 个大版本 | Chromium 内核 |
| Safari | 最近 2 个大版本 | iOS Safari 同步支持 |
| Firefox | 最近 2 个大版本 | 基础功能支持 |

**不支持**：Internet Explorer 及所有版本；Chrome/Firefox 的 ESR 旧版本（超过
2 个大版本）；非标准浏览器（如 Opera 仅保证基础功能）。

**降级行为**：不支持的浏览器可能无法显示部分 UI 或功能受限。vite 构建目标为
`es2015+`（见 `apps/*/package.json` 的 `browserslist` 字段）。

## Architecture

```mermaid
flowchart LR
    U[User workspace] --> G[Gateway]
    A[Admin console] --> G
    G --> C[Chat API]
    G --> M[Admin API]
    C --> D[DSH Runtime Host pool]
    C --> P[Document services]
    M --> P
    C --> S[(MongoDB / Redis / Weaviate)]
    M --> S
    P --> S
    LB[sticky LB<br/>X-Session-Id consistent hash] --> D
```

The default Docker Compose deployment starts the gateway, two Web applications, three application APIs, the DSH Runtime Host (multiple replicas behind a sticky load balancer), a document worker, MongoDB, Redis, Weaviate and a one-time secret bootstrap service.

PanWeiDB (the optional MongoDB → PanWeiDB migration target) is managed by the same Compose file behind the `panweidb` profile: setting `MOGO_DATA_BACKEND=panweidb` in `.env` brings the database container into the topology, so a single `./mogo up` starts the whole stack including the database. Its data lives in the `panweidb-storage` volume, and the container starts and stops the database itself (no manual `gs_ctl`). See [docs/panweidb-compose-integration.md](docs/panweidb-compose-integration.md).

Environments are selected with Compose profiles: `./mogo --profile dev up` (arm64 + in-stack MongoDB), `./mogo --profile test up` (arm64 + external PanWeiDB) and `./mogo --profile prod up` (amd64 + external PanWeiDB, redis/weaviate still in-stack). Without `--profile` the environment is inferred from `.env`, so existing deployments keep their current behaviour. See [docs/environments.md](docs/environments.md).

## Deployment and Operations

### Requirements and Platform Notes

- Git
- Docker Desktop, or Docker Engine with Docker Compose v2
- at least 8 GB of available memory
- at least 20 GB of available disk space for images and application data
- network access to Docker Hub (or `MOGO_BASE_IMAGE_MIRROR`) for the base images, and to the npm / PyPI mirrors during the first build
- credentials for at least one compatible model API to complete setup


The quick-start command above works on Linux and macOS. `./mogo up --build` builds every application image from this checkout and then starts the stack; the build is the slow part (≈5–6 minutes on an 8-core laptop, cached afterwards). `./mogo up` without `--build` never pulls: it runs strictly on the images already tagged locally and stops with a hint when one is missing, so a fresh clone needs the `--build` form once before plain `./mogo up` works.

On Windows, use Docker Desktop with WSL 2 and Ubuntu. Check that Ubuntu exists with `wsl -l -v`, then enter it explicitly with `wsl -d Ubuntu`; do not run MOGO from a prompt beginning with `docker-desktop:`. See the complete [Windows installation guide](docs/windows-installation.md).

You can also drive native Compose directly, including from Windows PowerShell or Command Prompt: after one `./mogo build`, `docker compose up -d` starts the same local images. Neither form requires an `.env` file, but native Compose gives you neither the launcher's readiness wait nor its image-tag checks, and `docker compose up -d` will not build anything by itself.

After setup:

| Entry | Default URL | Purpose |
| --- | --- | --- |
| User workspace | `https://localhost/` | Conversations, research, knowledge, files and content generation |
| Admin console | `https://localhost/admin/` | Users, models, knowledge, Skills, Tools and governance |
| Setup wizard | `https://localhost/admin/setup` | First-run initialization only |

The gateway terminates TLS on 443 by default. Plain HTTP on the host port (`MOGO_PORT`, default 3000) answers `301` to the matching HTTPS URL, except `/healthz`, which keeps answering HTTP `200` so load balancers and container health checks are unaffected.


</details>

### HTTPS and TLS certificates


The gateway terminates TLS itself. `deploy/nginx/nginx.conf` is the single source of truth for the HTTPS server and `docker-compose.yml` mounts it by default; TLS 1.2/1.3 only, HSTS with `preload`, and the usual security headers are configured there.

**A certificate pair must exist before the first start.** Certificates are deliberately not committed (`deploy/tls/.gitignore`), so a fresh clone has none and the gateway crash-loops on `cannot load certificate key`.

| File | Mode | Description |
| --- | --- | --- |
| `deploy/tls/fullchain.pem` | `0644` | Certificate plus intermediates |
| `deploy/tls/privkey.pem` | `0644` | Private key |

Place them either directly in `deploy/tls/`, or as `server.crt` / `server.key` in the repository root and run `bash deploy/tls/setup-certs.sh`, which copies them across, checks expiry and SAN, normalises the key mode and self-checks that the key is readable by a non-owner uid.

**The private key must be `0644`.** The gateway runs as the non-root `appuser` (UID 10001) and the certificate directory is a bind mount, which on Linux preserves the host uid — a `0600` key is then unreadable inside the container and nginx exits immediately:

```text
nginx: [emerg] cannot load certificate key "/etc/nginx/certs/privkey.pem" (13: Permission denied)
```

`openssl req -newkey` writes `0600` and `cp` preserves the source mode, so always `chmod` after installing certificates. macOS/Kiri maps bind-mount ownership to the container user, so `0600` looks fine locally while still breaking on production Linux. To keep the key out of world-readable territory, hand it to the container uid instead:

```bash
sudo chown 10001:10001 deploy/tls/privkey.pem && chmod 0600 deploy/tls/privkey.pem
```

Both the certificate directory and the gateway config are parameterised, so CA-managed certificates work too — point `MOGO_TLS_CERTS_DIR` at a **copy** rather than Let's Encrypt's `live/` directory, whose symlinks lead into `archive/` (root `0700`) that UID 10001 cannot traverse.

```env
MOGO_TLS_CERTS_DIR=/etc/letsencrypt/live/example.com
MOGO_NGINX_CONF=./deploy/nginx/nginx.conf
```

Because the configuration is mounted rather than baked into the image, switching TLS on or off only needs the gateway container recreated — no image rebuild:

```bash
MOGO_GATEWAY_IMAGE="$(docker inspect mogo-gateway-1 --format '{{.Config.Image}}')" \
  docker compose up -d --no-deps gateway
```

Do **not** use a bare `docker compose up -d gateway`: without an explicit image name the gateway resolves to `ghcr.io/mogoai/gateway:latest` and pulls a remote image over your local build.

To fall back to plain HTTP (local or trusted-network debugging only), point the same variable at the HTTP config and recreate the gateway:

```env
MOGO_NGINX_CONF=./deploy/docker/nginx.conf
```

Verify the switch:

```bash
curl -k https://localhost/healthz                                           # 200
curl -s -o /dev/null -w '%{http_code}\n' http://localhost:3000/admin/setup   # 301
curl -s http://localhost:3000/healthz                                       # 200 (probe exemption)
openssl s_client -connect localhost:443 -servername localhost </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -dates
```

Two behaviours worth knowing before debugging:

- The redirect is `return 301 https://$host$request_uri`. nginx's `$host` carries no port, so `http://localhost:3000/x` lands on `https://localhost/x` (443). Changing `MOGO_HTTPS_PORT` away from 443 therefore also needs the redirect target edited in the config — it is a static file and cannot see the host port.
- If another process already owns host IPv4 `443`, the redirect target is unreachable even though the stack is healthy; use `https://localhost/` (IPv6/loopback) or free the port.

Full operational detail — including the certificate helper, the known-pitfall table and troubleshooting — lives in [`deploy/tls/README.md`](deploy/tls/README.md); the regression guard is `deploy/tests/test_tls_gateway_config.py`.

### Common Operations

```bash
./mogo status
./mogo logs chat-api
./mogo restart
./mogo build && ./mogo up    # upgrade: rebuild from the new checkout, then roll the stack
./mogo backup /path/on/a/large-disk/mogo-backup
./mogo down       # Stop containers and preserve data
./mogo down -v    # Permanently delete MOGO data after confirmation
```

`./mogo update` is retired (it exits 2): the registry name this repository generates (`ghcr.io/mogoai/<service>`) is not published, so the old "pull the newest images" path could only fail. Every upgrade is a local rebuild — `git pull && ./mogo build && ./mogo up` — and the launcher fails fast instead of retrying a pull forever.

For production, install the digest-pinned offline release bundle instead of building on the host; the bundle path is covered under [Air-gapped and cross-architecture releases](#air-gapped-and-cross-architecture-releases). See [Docker deployment](docs/docker-deployment.md) for image selection, upgrade, backup and restore, reverse proxy configuration and the production baseline.

### Horizontal scaling

The DSH Runtime Host supports multiple replicas, pinned per session by the fronting sticky load balancer:

```env
# Comma separated Runtime Host replicas; empty falls back to DSH_RUNTIME_HOST_URL
DSH_RUNTIME_HOSTS_URL=http://dsh-runtime-host-1:8101,http://dsh-runtime-host-2:8101,http://dsh-runtime-host-3:8101
```

`docker-compose.yml` ships a reference configuration with three replicas and the sticky LB; the LB rules live in `deploy/docker/dsh-runtime-lb.conf`. Adding a replica means extending `DSH_RUNTIME_HOSTS_URL` and adding the matching service.

### Runtime versions and dependency pinning

Each service pins its Python runtime on the first line of its Dockerfile (`ARG BASE_IMAGE`), so the interpreter version travels with the image:

| Service | Python | Dependency integrity |
| --- | --- | --- |
| chat-api | 3.13 | `--require-hashes` against 2775 sha256 hashes |
| admin-api | 3.13 | `--require-hashes` against 1063 sha256 hashes |
| document-parser | 3.13 | `--require-hashes` against 1312 sha256 hashes in `requirements.txt`; `requirements-docling.txt` pins versions but carries no hashes by design (see below) |

`services/*/requirements.txt` carries the full hash set for all three services. Regenerate it with `scripts/generate-hashes.sh`, which points pip-compile at the Tsinghua mirror — that alone cuts hash generation from over five minutes to about three. CI installs all three services with `--require-hashes`, so the CI environment stays isomorphic with the production image.

document-parser additionally ships `requirements-docling.txt`, holding the Docling family (`docling==2.108.0`, `docling-core`, `docling-ibm-models`, `docling-parse`, `rapidocr`) plus a relaxed `numpy>=1.24.0,<3.0.0`. That file is deliberately **not** hashed: the pinned Docling tree resolves to CUDA-flavoured `torch` plus 15 `nvidia-*` packages on PyPI, while the image installs CPU wheels from `download.pytorch.org/whl/cpu` — hashing that set either fails the build or drags gigabytes of CUDA wheels into the image. It therefore ships fully `==`-pinned and is installed with `--prefer-binary` (no hash flag) inside the Docker image only. The probe and reasoning are recorded in `docs/WORK_LOG.md` (2026-10-07).

### Air-gapped and cross-architecture releases

Sites without outbound network cannot pull the base images or reach the npm / PyPI mirrors, so the release path builds the images locally, packages them as tarballs and imports them offline:

```bash
cd deploy/production
./prepare-release.sh               # version defaults to the git short hash
./prepare-release.sh --skip-build  # reuse local images, package only
```

One run produces `prod-images-<TAG>/` holding four tarballs (base images, the small app images, chat-api, document-parser), a rendered `docker-compose.portainer.yml` ready to paste into a Portainer standalone stack, a self-contained `DEPLOY.md`, and a `bundle.json` recording every tag and sha256. `verify_bundle.py` checks each archive: expected `RepoTags`, `architecture == amd64/linux`, and `len(Layers) == len(rootfs.diff_ids)` — the last one being a hard precondition of classic `docker load`.

Building for `linux/amd64` from an Apple Silicon machine needs one extra step for the base images, because `docker save` will not export a platform it has not pulled:

```bash
scripts/export_base_images.sh save --platform linux/amd64 ./base-images-amd64
```

Loading a single-platform archive **replaces** a multi-platform tag, so the loader refuses a cross-platform import unless `--allow-platform-mismatch` is passed explicitly. [Docker deployment](docs/docker-deployment.md) covers the full procedure.

Backup, restore and rollback are exercised end to end without touching Docker:

```bash
bash scripts/test_backup_restore_rollback.sh
```

It mocks the Docker calls and asserts all three legs — backup archives the eight named volumes and writes `SHA256SUMS`, restore verifies the checksums and the volume prefix before extracting, and rollback moves `MOGO_VERSION` forward and back.

### DSH runtime version

MOGO pins the DeepSeek Harness (DSH) Agent kernel to an exact release train rather than a floating range, so a rebuild cannot silently change Agent behavior:

| Item | Value |
| --- | --- |
| DSH release train | `0.4.0-alpha.1` |
| Pinned packages | 39 `@deepseek-ai/dsh*` packages in `services/chat-api/dsh/runtime-host/package.json` |
| Node runtime | `^22.19.0 \|\| >=24.0.0` |
| Host protocol | `askai.dsh-host.v1` |
| Host overlay | `askai-dsh-host-v1` (advertises `deferred-plugin-on-demand`, see [065](specs/065-deferred-plugin-on-demand/)) |

The authoritative declaration lives in [`services/chat-api/dsh/compatibility-matrix.yaml`](services/chat-api/dsh/compatibility-matrix.yaml); the resolved dependency graph is locked in `services/chat-api/dsh/runtime-host/pnpm-lock.yaml`, and `versions.lock` plus `sbom.cdx.json` under `services/chat-api/dsh/` are regenerated alongside it. Images built from this checkout carry the pinned kernel, so an ordinary rebuild does not move the DSH train.

**Upgrading the DSH train** is a source change, because the kernel is a build-time dependency:

1. Update the pinned versions in `services/chat-api/dsh/runtime-host/package.json`, refresh that directory's `pnpm-lock.yaml`, then regenerate `versions.lock` and `sbom.cdx.json` under `services/chat-api/dsh/`.
2. Update `active_release` and `supported_releases` in `compatibility-matrix.yaml`. Keep the previous train listed so a rollback image still has a declared contract.
3. Rebuild the Runtime Host image and rebuild from source (`./mogo up --build`).
4. Run the guard tests before deploying: `services/chat-api/dsh/runtime-host` (`node --test tests/*.test.mjs`) and `services/chat-api/tests/dsh_runtime/test_dsh_upgrade_contract.py`, which fails when the matrix, `package.json` and the shipped web app disagree.

Treat a train upgrade as a compatibility change, not a patch bump. DSH releases have historically renamed preset mechanisms, changed tool-result message shapes, and tightened plugin visibility rules; each of those can break a host overlay that still boots successfully. When upgrading, diff the host plane the new train ships before assuming the old overlay still applies — the `0.1.6-alpha.1` → `0.1.7-rc.2` move required the overlay to re-emit the disabled rows the official web-app patch declares. `docs/WORK_LOG.md` records the concrete breakages found in that move, and `docs/DSH-0.1.7-skill-catalog-定位报告.md` documents one of them end to end.

A second trap, hit during the `0.1.7-rc.2` → `0.2.0-rc.2` move: never branch on the kernel version *string*. Production code in `src/official-host/installation.mjs` already detects the preset-plane generation the durable way — by resolving which preset package is actually installed (`isPresetRegistryTrain`) — but a test had written the equivalent check as `ASKAI_DSH_KERNEL_VERSION === '0.1.7-rc.2'`, so the moment the version changed it silently fell back to the old-train branch and asserted a `@deepseek-ai/dsh-agent-presets` package that no longer exists. Branch on resolved package identity, not on a version literal.

<details>
<summary><strong>Configuration (<code>.env</code>) &amp; Build from Source</strong></summary>

### Configuration

The default local deployment does not require an `.env` file. To change the public port, canonical URL, image version or volume prefix:

```bash
cp .env.example .env
```

```env
MOGO_PORT=3000
MOGO_VOLUME_PREFIX=mogo
MOGO_IMAGE_REGISTRY=ghcr.io/mogoai
MOGO_VERSION=vX.Y.Z
PUBLIC_BASE_URL=https://mogo.example.com
```

Keep `MOGO_VOLUME_PREFIX` stable after first startup. DNS, TLS certificates and the external reverse proxy remain the deployment operator's responsibility.

Compose profiles merge from `MOGO_PROFILE` only: `./mogo up` adds `dev` (the in-stack MongoDB) by default and ignores a `COMPOSE_PROFILES=` line written in `.env`. Services behind other profiles — `sandbox` (`sandbox-manager` / `sandbox-egress` / `sandbox-script`) and `pool` (the multi-replica Runtime Host) — start only when the profile is passed explicitly, for example `COMPOSE_PROFILES=dev,sandbox ./mogo up`.


### Build from Source

Building locally is intended for contributors and developers:


```bash
./mogo up --build
```

To build the images without starting the services:

```bash
./mogo build
```

Source builds download Playwright, LibreOffice, Docling and model assets and compile the Node Runtime Host, so they need substantially more time (≈5–6 minutes on an 8-core laptop) and disk space than starting an already-built stack.

Both paths name images the same way — `<registry>/<service>:<tag>`, with the registry read from `MOGO_IMAGE_REGISTRY` in `.env` (default `ghcr.io/mogoai`) and the tag defaulting to the short git hash of the checkout. A build therefore produces exactly the reference a following `./mogo up` looks for, and `./mogo up` without `--build` resolves the same tag a build just wrote.

The DSH Runtime Host is part of the default topology: its Compose service carries no profile, so `./mogo build` builds it together with everything else, and the Runtime Host pool reuses that same image name. Only the multi-replica pool (`dsh-runtime-host-1` … `-3` behind `dsh-runtime-host-lb`) sits behind the `pool` profile — see [Horizontal scaling](#horizontal-scaling).

See [docs/docker-deployment.md](docs/docker-deployment.md) for details.

</details>

## Repository Layout

| Path | Component |
| --- | --- |
| `specs/` | spec-kit SDD specification assets (67 features, plus `INDEX.md`) |
| `contracts/` | the 7 T998 interface contracts (orchestration, self-evolution, session versioning, harness config, A2A gateway, memory-context, performance) |
| `.specify/` | spec-kit workflows, templates and project constitution |
| `apps/user-web/` | Vue 3 user workspace |
| `apps/admin-web/` | Vue 3 setup and administration console |
| `apps/desktop-electron/` | Electron desktop client for Browser Agent and Code Agent |
| `services/chat-api/` | FastAPI conversation, task, Agent, Skill and DSH gateway |
| `services/chat-api/dsh/runtime-host/` | Node.js DSH Runtime Host |
| `services/admin-api/` | FastAPI organization, user, model and platform management API |
| `services/document-parser/` | Document parsing, preview, retrieval API and worker |
| `services/common/` | Shared policy kernel vendored into every Python service (`make check-common` enforces byte equality) |
| `deploy/` | Bootstrap scripts, gateway and sticky LB configuration |
| `deploy/production/` | Offline release packaging for air-gapped sites (Portainer stack template, bundle verifier, deploy doc renderer) |
| `docs/` | Operations guides, deployment and migration runbooks, cases |
| `企业级智能体功能补强规划.md`, `SDD界面呈现对照表.md` (repo root) | Capability roadmap and the spec → UI traceability matrix |

## Contributing and Support

Issues and feature requests are welcome. Clear use cases and reproducible feedback may be implemented quickly when they benefit the wider community.

- [Repository page](https://cnb.cool/boncmogo/mogo) for questions, ideas and deployment experience
- [CNB Issues](https://cnb.cool/boncmogo/mogo/-/issues) for reproducible bugs
- [Contribution guide](CONTRIBUTING.md)
- [Security policy](SECURITY.md)
- [Community support policy](SUPPORT.md)
- [Maintainer release process](docs/release-process.md)
- Security, commercial licensing and support: `support@mogo.com`

Before submitting a change, run the relevant checks described in [CONTRIBUTING.md](CONTRIBUTING.md). CI runs eight jobs on every pull request: `supply-chain-gate` (secret patterns across the tree, action pinning, base-image discovery, contributor guidance), `version-consistency` (the version in every manifest must match the newest CHANGELOG heading), `frontend-quality` (typecheck, build, lint and dependency audit for both Vue apps), `backend-quality` (compile, Python static correctness, production-wiring check, API error-code uniqueness and path naming, the test suite and per-module coverage floors), `security-quality` (secret, content-type and container image scanning), `document-parser-docling` (the Docling pipeline, which needs its own deps), `api-contract-hardening` (the OpenAPI contract checks from 025) and `dsh-host-e2e` (the Node Runtime Host as a real subprocess). At minimum, the repository hygiene check is:

```bash
python3 scripts/check_open_source_hygiene.py
```

Two of those are worth calling out because they catch failures unit tests cannot. `services/chat-api/scripts/check_production_wiring.py` fails when a subsystem has green tests but no production import — the mode where a whole feature ships unreachable. `services/chat-api/scripts/check_module_coverage.py` applies stricter floors than the global 55% to the newer subsystems (017 memory, 021 context space, 009 hooks).

## License

MOGO Open-Source Edition is source-available under the [MOGO Community License](LICENSE), based on Apache License 2.0 with additional conditions. Without written authorization, the license does not permit operating a hosted multi-tenant SaaS offering, removing or modifying the logo and copyright notices in the included frontends, or selling MOGO or a derivative as an OEM, white-label, or rebranded enterprise Agent platform whose primary product is MOGO itself.

These additional restrictions mean that the MOGO Community License is not the unmodified Apache License 2.0 and should not be represented as an OSI-approved open-source license. For commercial licensing, multi-tenant SaaS authorization, OEM or white-label distribution, or alternative branding rights, contact `support@mogo.com`.

## Dependency Mirror Sources

The Docker build images use Chinese mirrors by default, so dependency installation stays fast in mainland China:

| Image | Mirror | Configuration |
| --- | --- | --- |
| user-web | npmmirror.com | `ARG MOGO_NPM_REGISTRY=https://registry.npmmirror.com` in `apps/user-web/Dockerfile.prod` |
| admin-web | npmmirror.com | `ARG MOGO_NPM_REGISTRY=https://registry.npmmirror.com` in `apps/admin-web/Dockerfile` |
| chat-api | tuna.tsinghua.edu.cn | `ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `services/chat-api/Dockerfile` |
| admin-api | tuna.tsinghua.edu.cn | `ENV PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `services/admin-api/Dockerfile` |
| document-parser | tuna.tsinghua.edu.cn | `ARG MOGO_PYPI_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple` in `services/document-parser/Dockerfile` |
| DSH Runtime Host | npmmirror.com | `ARG MOGO_NPM_REGISTRY=https://registry.npmmirror.com` in `services/chat-api/dsh/runtime-host/Dockerfile` |

Three more mirrors are wired in alongside them: the Python base images come from `docker.m.daocloud.io` through `ARG BASE_IMAGE`, chat-api downloads Playwright browsers from `cdn.npmmirror.com`, and chat-api, document-parser and the Runtime Host rewrite `deb.debian.org` to `mirrors.tuna.tsinghua.edu.cn/debian` via `ARG MOGO_APT_MIRROR`.

The movo→mogo brand migration is complete: build args accept the `MOGO_` prefix only, and `MOGO_` is now the single authoritative spelling. The transitional fallback mechanism (the `movo_` key fallback, secret double-writes, the `movo` volume-prefix default and the CLI's internal `movo_*` helper names) has been fully retired — any `MOGO_*` keys still left in `.env` or CI must be renamed to `MOGO_*`.

To use official sources instead, override the build args:

```bash
# npm
docker build --build-arg MOGO_NPM_REGISTRY=https://registry.npmjs.org -t image-name .

# pip (document-parser)
docker build --build-arg MOGO_PYPI_INDEX_URL=https://pypi.org/simple -t image-name .

# Python base image
docker build --build-arg BASE_IMAGE=python:3.13-slim-bookworm -t image-name .

# Debian packages
docker build --build-arg MOGO_APT_MIRROR=http://deb.debian.org/debian -t image-name .
```

chat-api and admin-api declare `PIP_INDEX_URL` as an `ENV` rather than an `ARG`, so switching those two to an official index means editing the Dockerfile. No authentication credentials are required for any of these mirrors; they are public read-only proxies.
MOVO is source-available under the [MOVO Community License, Version 1.0](LICENSE), based on Apache License 2.0 with additional conditions. Without written authorization, the license does not permit operating a hosted multi-tenant SaaS or commercial managed hosting service, removing or modifying the MOVO logo, copyright notices, or the MOVO name and brand identity in the frontends, desktop application, or Agents, or selling MOVO or a derivative as an OEM, white-label, or rebranded enterprise Agent platform whose primary product is MOVO itself.
These additional restrictions mean that the MOVO Community License is not the unmodified Apache License 2.0 and should not be represented as an OSI-approved open-source license. For commercial licensing, multi-tenant SaaS authorization, OEM or white-label distribution, or alternative branding rights, contact `support@himovo.com`.
## Optional Desktop Application
Desktop source lives in [`apps/desktop-electron`](apps/desktop-electron). It is not built or installed by server Docker or deployment commands. To develop or package it, enter that directory and follow its build guide. Users supply their own signing, notarization, and distribution configuration; MOVO supplies no official identity or credentials for user builds. MOVO logos, copyright notices, and the MOVO name in Agents remain protected by the repository license, including desktop packages.
