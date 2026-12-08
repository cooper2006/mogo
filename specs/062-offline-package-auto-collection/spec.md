# Feature Specification: 离线包自动收集与导出解堵（offline-package-auto-collection）

**Status**: Implemented（2026-11-20 复核：Phase A/B/C 全部落地，`tasks.md` 25/25 附证据）
**Created**: 2026-11-17
**Source**: 用户 2026-11-17 缺陷报告「离线包导出 503」+ 代码级根因分析（sandbox-manager / admin-api / chat-api dsh runtime）
**Branch**: main

## 背景

离线包机制的三段骨架（store 落盘 / 导出 / 导入 / 页面 / 记录数据结构）完整存在，但**收集侧从未真正接线**，且导出侧存在两处缺陷。2026-11-17 实测：

- **导出失败**（可直接复现）：`GET /api/v1/offline-packages/export` → 503。链路为 admin-api 代理 `sandbox-manager:8300/v1/offline-packages/export` → 400 → admin-api 用 `raise_for_status()` 吞成 503。下游 400 的真因是 `ValueError: Plugin runtime image is unavailable`：`offline_package_store.export_to()`（:90-102）**无条件**校验 `SANDBOX_SCRIPT_IMAGE` 与 `SANDBOX_RUNTIME_IMAGE` 两个镜像 ID；sandbox-manager 环境仍指 `dsh-runtime-host:8ecaf61e`，而运行栈已被 redeploy 到 `ba636c34`（环境漂移），镜像查不到 → 空 store 也导不出。
- **三收集路径实测全空**（store 8 类各 0 文件）：
  1. Skill 准备容器（`skill_environments.py:161-165`）只挂 `/skill` 只读，无包源卷；`prepare_skill.py` 中 pip `--no-cache-dir`(:62)、apt 装完删 `/var/lib/apt/lists`(:59)、npm 缓存随容器丢弃 —— 三类下载无落盘路径；`offline_collections.record()` 零调用方（skill 记录不产生）。
  2. 插件安装：`pnpm-offline-config.mjs:6-11` 把 pnpm store/cache 指向 `/offline-packages`，但 dsh-runtime-host 容器无该挂载 → `existsSync(root)` 为假、配置原样返回；`pnpm-package-manager.mjs:7` 依赖此配置，故 pnpm 缓存也丢弃。插件**记录**链路实际已接线（chat-api `installer.py:221/298/336` → `offline_package_capture.record_plugin()` → POST sandbox-manager `/collections/plugin` → `offline_routes.py:54` 写 `kind=plugin` 记录；`.tgz` 上传走 `offline_routes.py` plugin-archives），但 dev 从未装插件，故无记录。
  3. 页面导入 zip（sha256 + 平台/镜像身份校验）——唯一活的写入路径，dev 未使用。

## User Scenarios & Testing *(mandatory)*

### User Story 1 — 导出解堵：错误可见、空 store 可导出 (Priority: P1)

运维点击「导出离线包」，系统要么产出可用 zip，要么返回**可诊断的真实错误**（下游业务状态码与 detail 透传），不再一律 503。空 store 且镜像不可用时，按 store 实际内容做条件校验：无对应种类包就不校验对应镜像。

**Why this priority**：当前导出功能 100% 失败且错误被吞，是用户可见的直接故障，必须先解堵。

**Independent Test**：空 store 下点导出 → 得到 zip（manifest.json 存在）而非 503；构造下游 400（如非法 records）→ 页面/API 收到 400 与原始 detail，而非 503 通用串。

**Acceptance Scenarios**：
1. **Given** store 8 类全空、两个沙箱镜像 ID 任不可查，**When** 无参导出，**Then** 返回 200 + application/zip（manifest.json 的 files 为空），不因镜像缺失拒绝。
2. **Given** store 含 `pip`/`pnpm` 包但无镜像包，**When** 导出，**Then** 仅校验与已收集内容对应的镜像身份，不校验无关镜像。
3. **Given** 下游返回 400 且 detail 为「Preparation record was not found」，**When** 经 admin-api 代理，**Then** 客户端收到 **400** 且 detail 为该原文（不再包装成 503）。
4. **Given** 下游确实不可达（连接错误/超时），**When** 代理，**Then** 返回 503 `offline_package_store_unavailable`（保留原语义）。

---

### User Story 2 — Skill 准备缓存落卷并写记录 (Priority: P1)

Skill 依赖准备成功后，apt/pip/npm 三类下载缓存落入**共享包源卷**（而非被丢弃或 commit 进镜像层），并在卷内产生 `kind=skill` 准备记录，供导出/导入复用。

**Why this priority**：这是"自动下载"的主路径；不落盘则离线包永远为空，离线环境无法复用任何 Skill 依赖。

**Independent Test**：跑一次含 requirements.txt / apt-packages.txt / package-lock.json 的 Skill 准备 → 卷内 `pip/`、`apt-archives/`、`apt-lists/`、`npm/` 出现文件，且 `collections/*-*.json` 出现一条 `kind=skill` 记录（files 非空）。

**Acceptance Scenarios**：
1. **Given** 准备容器挂载了包源卷且 `prepare_skill.py` 的 PIP_CACHE_DIR / npm_config_cache / apt Dir::Cache::archives 指向卷内路径，**When** 准备成功，**Then** 对应子目录有缓存文件，`offline_collections.record` 写入记录且 `files` 列表含这些相对路径。
2. **Given** 准备失败（exit≠0）或走镜像层 commit 路径，**When** 结束，**Then** 不产生 `kind=skill` 成功记录；包源卷不残留半截缓存（partial 约定）。
3. **Given** 缓存落卷，**When** `engine.commit` 生成 skill-deps 镜像，**Then** 缓存**不在**镜像层内（卷挂载内容不进 commit），镜像体积不因缓存膨胀。
4. **Given** 同一 digest 重复准备，**When** 再次成功，**Then** 记录按 `{digest}-{recordId}` 追加，不覆盖历史（幂等键为 record_id）。

---

### User Story 3 — 插件 pnpm 缓存落卷 (Priority: P2)

dsh-runtime-host 容器挂载共享包源卷到 `/offline-packages`，使 `pnpm-offline-config.mjs` 的目录检测生效，插件安装时的 pnpm store/cache 落入卷内；插件记录链路（已接线）继续写入 `kind=plugin` 记录。

**Why this priority**：补齐插件侧的缓存落盘；记录侧本已可用，挂载后整条链闭合。

**Independent Test**：dsh-runtime-host 容器 `inspect` 可见 `/offline-packages` 挂载；安装一个 pnpm 系插件后，卷内 `pnpm/`、`pnpm-cache/` 出现文件且 `collections/plugin-*.json` 记录 files 非空。

**Acceptance Scenarios**：
1. **Given** dsh-runtime-host 挂载 `offline-packages` 卷到 `/offline-packages`，**When** 容器启动，**Then** `pnpm-package-manager.mjs` 注入的 `pnpm_config_store_dir/cache_dir` 指向卷内目录。
2. **Given** 卷内存在 `offline-only` 标记，**When** 插件包管理调用，**Then** `pnpm_config_offline=true`（离线优先）。
3. **Given** 插件通过 ZIP 导入，**When** `record_plugin` 执行，**Then** `.tgz` 上传至 `plugin-archives/` 且 `kind=plugin` 记录写入，archiveDigest 可被 `imported_plugin_record` 反查。

---

### User Story 4 — 环境对齐：沙箱镜像 tag 跟随实际部署 (Priority: P1)

sandbox-manager 的 `MOGO_SANDBOX_RUNTIME_IMAGE` / `MOGO_SANDBOX_SCRIPT_IMAGE` 与实际运行栈 tag 保持一致，消除 `8ecaf61e` 滞后于 `ba636c34` 导致的"镜像查不到"。

**Why this priority**：不改这一项，Story 1 的条件校验虽能解堵空导出，但含镜像包的导出仍会失败。

**Independent Test**：sandbox-manager 容器内 `env` 中两个镜像 tag 与 `docker inspect` 中 dsh-runtime-host / sandbox-script 运行 tag 一致。

**Acceptance Scenarios**：
1. **Given** 运行栈 tag 为 `X`，**When** 执行部署/重建，**Then** sandbox-manager 的 `MOGO_SANDBOX_RUNTIME_IMAGE` 与 `MOGO_SANDBOX_SCRIPT_IMAGE` 均为 `X`。
2. **Given** 未设置显式覆盖变量，**When** 环境构造，**Then** 默认值从统一版本变量派生（不出现硬编码旧 tag）。

---

### Edge Cases

- 空 store + 镜像不可查：Story 1 场景 1 明确允许导出（条件校验）。
- store 含镜像包但该镜像缺失：导出 MUST 失败并透传明确 detail（不可静默产出不完整离线包）。
- 下游 4xx 与 5xx 必须分类：4xx 透传业务码+detail；仅连接级错误归 503。
- 准备容器与包源卷的 `Subpath`/`NoCopy` 语义：卷子目录挂载须保留现有 `/skill` 只读 skill 源，新增挂载不得污染它。
- apt lists 保留副本进卷但**不进镜像层**（commit 边界）；pip/npm 同理。
- 并行会话正在 redeploy 栈：实现阶段重建容器需定向、避免覆盖他人镜像 tag。

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**：`OfflinePackageStore.export_to()` MUST 改为按 store 实际内容条件校验镜像身份——仅当存在对应种类收集内容时才校验 `SANDBOX_SCRIPT_IMAGE` / `SANDBOX_RUNTIME_IMAGE`。
- **FR-002**：admin-api `export` 代理 MUST 透传下游 4xx 的状态码与 detail；仅连接级错误（httpx 连接错误/超时）归 503 `offline_package_store_unavailable`。
- **FR-003**：sandbox-manager 准备容器 MUST 额外挂载共享包源卷（与 store root 同一物理卷），且 `prepare_skill.py` MUST 将 pip/npm/apt 缓存目录指向卷内路径并保留 apt lists 副本。
- **FR-004**：Skill 准备成功 MUST 调用 `offline_collections.record()` 写入 `kind=skill` 记录（files 非空、baseImageId 正确）；失败 MUST NOT 写成功记录。
- **FR-005**：dsh-runtime-host MUST 挂载 `offline-packages` 卷到 `/offline-packages`，使 `pnpm-offline-config.mjs` 目录检测生效；插件记录链路保持现状可用。
- **FR-006**：沙箱相关镜像环境变量 MUST 从统一版本变量派生，保证与运行栈 tag 一致（消除 `8ecaf61e` 滞后）。
- **FR-007**：所有新增/改动行为 MUST 不破坏现有导出/导入 zip 的 sha256 + 平台/镜像身份校验契约。
- **FR-008**：脚本/配置改动 MUST 附对应单测或等价机检（导出条件校验、代理状态码透传、缓存落卷、记录生成）。

### Key Entities *(include if feature involves data)*

- **OfflinePackageStore**：8 类根（pip/npm/pnpm/pnpm-cache/apt-archives/apt-lists/plugin-archives/collections）+ offline-only 标记 + manifest.json；root 默认 `/workspaces/.manager-state/offline-packages`（即 `dsh-runtime-data` 卷的 manager-state 子路径）。
- **PreparationRecord**（`collections/{digest}-{recordId}.json`）：kind=skill，含 declared/files/baseImageId/createdAt。
- **PluginRecord**（`collections/plugin-{recordId}.json`）：kind=plugin，含 name/version/archiveDigest/dshVersion。
- **沙箱镜像身份**：`SANDBOX_SCRIPT_IMAGE` / `SANDBOX_RUNTIME_IMAGE` 的 docker image id，用于导出/导入校验。

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**：空 store 导出 200、产出合法 zip（manifest.json 存在），失败率从 100% → 0。
- **SC-002**：下游 400 经代理后客户端收到 400 + 原文 detail（机检断言）；连接级错误仍 503。
- **SC-003**：一次含 pip/apt/npm 三类依赖的 Skill 准备后，卷内对应缓存目录文件数 > 0 且 `kind=skill` 记录 files 列表非空。
- **SC-004**：准备成功生成的 skill-deps 镜像体积相对基线不因缓存膨胀（缓存不在镜像层）。
- **SC-005**：dsh-runtime-host 容器可见 `/offline-packages` 挂载；pnpm store/cache 目录在插件安装后非空。
- **SC-006**：sandbox-manager 环境两镜像 tag 与运行栈一致（机检：env tag == docker inspect tag）。

## Assumptions

- 用户已授权 A+B+C 全做（2026-11-17 21:16 指令），本 spec 覆盖三方案。
- 并行会话redeploys 到 `ba636c34` 是既成事实；实现阶段以当前 HEAD 为准，重建只动本特性相关服务。
- `offline-packages` 物理卷复用现有 `dsh-runtime-data`（sandbox-manager 已挂 `/runtime-data`、dsh-runtime 已挂 `/data/dsh-runtime`），新增 `/offline-packages` 挂载指向同一卷的 store 子路径，不新增独立卷（除非机检证明必须）。
- dev 环境无真实插件安装记录、无 Skill 准备缓存，验收以构造样例 + 单测为主。

## 范围外

- 生产环境部署与真实离线环境验证（人工）。
- Skill 依赖"准备容器之外"的运行时下载拦截（若需强制走卷，另开特性）。
- 已有 061 及之前 spec 的正文重写（如需反向刷新，按 INDEX 既有「落地更正」节追加）。
- 删除任何文件或改动无关服务（observability / docs / session-log 等其他会话在途工作）。

## 落地更正：收集接线已完整落地、生产拓扑强制 sandbox profile、Phase C 对齐已机检化（2026-11-18 ~ 2026-11-20）

> **口径更正（2026-11-20 复核）**：本轮初次回填时曾把「技能三路径仍无 `record_skill` 生产调用方」
> 记入本节，**该结论错误**——`record()` 以 `from .offline_collections import record as
> record_offline_package` 的别名方式引用，按 `record_skill` 字面量搜索会漏掉。实测核验后按实际情况改写，
> 并以证据为准（不静默改写，保留更正痕迹）。

### 1. US1（导出解堵）已落地

`services/sandbox-manager/app/offline_package_store.py::export_to()` **按 store 实际内容做条件校验**（兑现 FR-001/FR-002）：

- 先由实际收集文件推导 `kinds`，再分 `skill_packages`（pip/npm/apt-archives/apt-lists）与
  `plugin_packages`（pnpm/pnpm-cache/plugin-archives）两组；
- 仅当「对应种类有包 **且** 配置了镜像名」时才查镜像 ID，可能抛
  `Sandbox base image is unavailable` / `Plugin runtime image is unavailable`（保留 fail-closed）；
- 因此**空 store 也能导出**，不再因环境漂移无条件 503。
- 实测：`GET /api/v1/offline-packages/export` → 200 / 30.3MB zip / 29 文件含 `manifest.json`。

### 2. US2/US3（自动收集）已接线，不是「待实现」

| 环节 | 实现位置 | 证据 |
| --- | --- | --- |
| 共享包源卷 | `docker-compose.yml` `offline-packages` 卷；sandbox-manager 挂 `/offline-packages` 并设 `MOGO_OFFLINE_PACKAGE_ROOT` / `MOGO_OFFLINE_PACKAGE_VOLUME` | 容器 `printenv` 实测两变量就位 |
| 准备容器挂载 + 缓存变量 | `services/sandbox-manager/app/skill_environments.py`：Mounts 增加包源卷（rw），Env 注入 `PIP_CACHE_DIR` / `npm_config_cache` / `npm_config_logs_dir`（日志改指 `/tmp`，避免混入包源） | 同文件 :157-178 |
| pip/npm 缓存落卷 | 同上（环境变量） | 卷内实测 `pip=10` / `npm=4` 个文件 |
| apt 缓存落卷 | `services/chat-api/sandbox_script/prepare_skill.py::apt_cache_options`（`-o Dir::Cache::archives` 指向卷内，命令行传参不改镜像配置）+ lists 副本 | 卷内实测 `apt-archives=2` / `apt-lists=13` |
| `kind=skill` 记录 | `skill_environments.py` exit 0 分支在 commit 后调用 `record_offline_package(...)`（失败仅 warning，不影响已成功的准备） | 卷内 `collections/` 实测 2 条 `kind=skill` 记录（`source=global`） |

### 3. Phase C（环境对齐）——对齐语义与机检

- **对齐由派生保证，不靠人工记忆**：compose 中 `MOGO_SANDBOX_RUNTIME_IMAGE` 直接取
  `${MOGO_DSH_RUNTIME_HOST_IMAGE}`，而后者与其余服务镜像名由 `./mogo` 在**同一** `MOGO_VERSION`
  下派生 —— 同一次 `up` 创建的容器天然同 tag。
- **漂移只会在「容器没跟着重建」时出现**（2026-11-20 实测：sandbox-manager 仍持
  `dsh-runtime-host:70e32c49`，而运行栈已是 `08f14b44`）。处置见 `quickstart.md`「统一 tag 重建」：
  显式传 `*_IMAGE` + `up -d --force-recreate sandbox-manager`。
- **机检已脚本化**：`scripts/check_sandbox_image_alignment.py`（`make check-sandbox-images`）
  检查三项 —— ① runtime tag == 运行中 dsh-runtime-host 镜像；② script tag == 运行中
  sandbox-script 镜像（若存在）；③ 两个 tag 在本地 daemon 中真实存在。修复后实测 exit 0。

### 4. 生产拓扑约束（FR 增量，`7389306b`）

admin-api 的 `/api/v1/offline-packages*` 全部是代理（`MOGO_SANDBOX_MANAGER_URL=http://sandbox-manager:8300`），
而 `sandbox-manager` 带 `profiles: ["sandbox"]`。**生产/远端 `up -d` MUST 显式启用该 profile**，
否则现场表现为：① 管理端「离线包管理」报 **无法读取离线包源**（代理 30s 超时 → 503）；
② 同进程的「审批中心」连带报 `AxiosError: timeout of 10000ms exceeded`（服务端本身 0.02s，纯排队）。
修复后：`/api/v1/offline-packages` → 200 / 0.07s。部署脚本已在远端 up 段固化
`COMPOSE_PROFILES=...,sandbox`。

## 落地更正：pnpm store 落卷与注入链路复活（2026-11-27，`42d34a5f`）

**性质**：FR-005 只要求「挂载 `offline-packages` 卷使 `pnpm-offline-config.mjs` 目录检测生效」。真机实测发现卷挂载正确但**注入从未执行**，插件仍写 `$HOME/.pnpm-store`（`/app/host-profile-home`，64M tmpfs，`docker-compose.yml:65`）→ 装几个插件即 `ENOSPC`。故补三条约束。

- **注入 MUST 落在真正被执行的入口**：原 `packageManagerEnvironment()` 只被 `pnpm-package-manager.mjs` 调用，而该 shim 全仓无人 import；DSH 实际走 `managed-profile.mjs` 的 `packageManager.args = [pnpm.mjs 本体]`。注入 MUST 移到 `host.mjs` 的 `main()` 开头。
- **子进程 env 白名单 MUST 透传注入键**：`isolated-plugin-runtime.mjs` 的 `childEnvironment()` 会过滤 `MOGO_*` 与 `pnpm_config_*`；只做注入不改白名单等于没注入。
- **offline 判定 MUST 双条件**：`pnpm_config_offline=true` 需「offline-only 标记存在」**且**「离线库非空」同时成立；否则标记在而库空时全部在线安装 `ENOTCACHED` 失败。
- **验证**：实测 store / cache 落到 `/offline-packages/pnpm`，插件安装不再 ENOSPC（本项为 FR-008「脚本改动须附单测或等价机检」的补充：缓存路径属部署期行为，以真机安装验证代替单测）。
