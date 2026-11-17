# Implementation Plan: 离线包自动收集与导出解堵（062）

**Branch**: main | **Date**: 2026-11-17 | **Spec**: [spec.md](./spec.md)

## Summary

分三层修复：A 导出解堵（条件校验 + 4xx 透传）；B 收集接线（准备容器挂包源卷 + 缓存落卷 + skill 记录；dsh-runtime 挂 `/offline-packages`）；C 环境对齐（沙箱镜像 tag 从统一版本变量派生）。核心权衡是包源卷的物理位置与路径统一，以及缓存落卷但不进 commit 镜像层。

## Technical Context

**Language/Version**: Python 3.13（FastAPI 服务）、Node.js（dsh runtime-host）、YAML（compose）
**Primary Dependencies**: httpx（admin-api 代理 / chat-api 回写）、docker SDK（sandbox-manager 起容器）、pnpm/npm/apt/pip
**Storage**: Docker volume `mogo_dsh-runtime-data`（sandbox-manager 挂 `/runtime-data`、dsh-runtime 挂 `/data/dsh-runtime`）；离线 store root = `/workspaces/.manager-state/offline-packages`（workspace 卷）
**Testing**: pytest（sandbox-manager / admin-api / chat-api）、node test（dsh runtime-host）、docker inspect 机检
**Target Platform**: Linux 容器（dev: mongo / arm64）
**Constraints**: 缓存不得进 commit 镜像层；只动本特性服务、避免覆盖并行会话 redeploy；下游 4xx 必须透传
**Scale/Scope**: 3 服务代码改动 + 1 compose 环境改动 + 单测；不涉及数据库 schema

## Constitution Check

- ✅ 简体中文；✅ 仅工作区内；✅ 不删文件；✅ 涉及远端操作先问用户；✅ 写入 session-log（最后一轮）；✅ 只改必要文件；✅ 测试仅本轮范围；✅ 出错最小修改；✅ 不擅自 push（用户本轮未授权 push，仅授权代码改动+重建）。
- 025「下游业务状态码 MUST 透传」为硬约束 → FR-002/SC-002 直接承接。

## 关键决策与权衡

### D1：包源卷路径统一（B 的核心）
- **现状**：store root 在 workspace 卷 `/workspaces/.manager-state/offline-packages`；sandbox-manager 通过 `OfflinePackageStore()` 直接读写该路径；dsh-runtime 挂的是 dsh-runtime-data 卷（另一物理卷）。
- **决策**：引入独立 `offline-packages` 卷（compose 顶层 volumes + `*_VOLUME_PREFIX` 命名），统一挂到：
  - sandbox-manager：`/offline-packages`（设 `MOGO_OFFLINE_PACKAGE_ROOT=/offline-packages`，覆盖默认 workspace 路径）
  - dsh-runtime-host：`/offline-packages`（`MOGO_OFFLINE_PACKAGE_ROOT=/offline-packages`，供 pnpm 配置检测）
  - 准备容器：`/offline-packages:rw`（与 `/skill:ro` 并列）
- **理由**：workspace 卷只被 sandbox-manager 持有、dsh-runtime 无法共享；独立卷让三方看到同一 store，避免跨卷拷来拷去。代价：现有 workspace 内旧 store 数据不自动迁移（dev 全空，无影响；生产需 runbook 说明——列入范围外）。
- **不采用**：让 dsh-runtime 挂 workspace 卷的 `.manager-state` 子路径（会暴露整个 workspace 给 dsh runtime，权限面扩大）。

### D2：缓存落卷但不进镜像层（B）
- `prepare_skill.py` 保持 `commit` 流程不变，但把 pip/npm/apt 缓存 dir 指向 `/offline-packages/{pip,npm,apt-archives,apt-lists}`（卷内）。挂载卷的内容**不进** `docker commit` 的镜像层，故镜像不膨胀；apt lists 从"删掉"改为"移到卷内保留副本"（`/var/lib/apt/lists` 仍删，卷内留 copy）。
- 成功终点（exit 0）由 sandbox-manager 在 commit 后调用 `offline_collections.record(root=/offline-packages, ...)`，files 用 `cache_files(root)` 现算。
- 失败路径不写记录；卷内 partial 子目录按现有约定排除。

### D3：导出条件校验（A）
- `export_to()` 按 store 内容推断需要的镜像：仅当 `collections/` 存在 skill 记录 → 校验 script 镜像；仅当存在 plugin 记录 → 校验 runtime 镜像；两者都无 → 跳过镜像校验、直接打包现有文件。
- 明确：有记录但镜像查不到 → 仍抛 ValueError（透传 400），不可静默产出不完整包。

### D4：代理 4xx 透传（A）
- admin-api `export()`：对下游响应先判 `response.status_code`，4xx → `HTTPException(status_code=下游码, detail=下游 detail 字符串)`；仅 `httpx.HTTPError`（连接/超时）→ 503。与 `/import` 现有的 400 特判口径一致（025）。

### D5：环境对齐（C）
- compose 中 sandbox-manager 的 `MOGO_SANDBOX_RUNTIME_IMAGE` 继续引用 `${MOGO_DSH_RUNTIME_HOST_IMAGE}`（已如此），`MOGO_SANDBOX_SCRIPT_IMAGE` 引用 `${MOGO_SANDBOX_SCRIPT_IMAGE}`（已如此）；差异来自 `.env` 的 `*_IMAGE=...:latest` 与部署时显式 tag 不一致。
- **决策**：不改 compose 变量结构（避免影响其他服务），在重建 sandbox-manager 时显式传入与运行栈相同的 tag 变量（部署步骤），并把该要求写入 quickstart 的部署命令；长期由统一 `MOGO_VERSION` 保证（INDEX 口径）。

## Project Structure

### Documentation (this feature)

```text
specs/062-offline-package-auto-collection/
├── spec.md          # 本轮
├── plan.md          # 本文件
├── tasks.md         # 本轮
├── checklist.md     # 本轮
└── quickstart.md    # 本轮（部署与验收命令）
```

### Source Code (repository root)

```text
services/sandbox-manager/app/offline_package_store.py   # A: export_to 条件校验
services/admin-api/app/api/routes/offline_packages.py   # A: 代理 4xx 透传
services/sandbox-manager/app/skill_environments.py      # B: 准备容器挂 /offline-packages + 成功写记录
services/chat-api/sandbox_script/prepare_skill.py       # B: pip/npm/apt 缓存落卷
services/chat-api/sandbox_script/Dockerfile             # B: 若需环境变量默认值（待 Phase 0 确认）
docker-compose.yml                                       # B/C: offline-packages 卷 + 三方挂载 + 环境变量
services/sandbox-manager/tests/                          # B/A 单测
services/admin-api/tests/                                # A 代理单测
services/chat-api/dsh/runtime-host/tests/                # B pnpm 配置机检（已存在，按需补）
```

## Implementation phases

1. **Phase A（解堵）**：改 `offline_package_store.export_to` + admin-api 导出代理；补两个单测；重建 sandbox-manager + admin-api；实测空 store 导出 200、非法 records 透传 400。
2. **Phase B（收集接线）**：compose 加卷 + 三方挂载；`prepare_skill.py` 缓存路径；`skill_environments.py` 挂卷与 record；补单测；重建 sandbox-script 镜像 + sandbox-manager + dsh-runtime-host；实测 skill 准备产缓存与记录。
3. **Phase C（环境对齐）**：部署时显式统一 tag；机检 env tag == 运行 tag。
4. **收尾**：checklist 勾选、session-log、按用户指令决定是否提交推送（本轮不擅自 push）。

## Risks & Mitigation

- **并行会话 redeploy**：每阶段只 `--force-recreate` 本特性服务，显式指定 tag，不跑全栈 `up`；重建前后 docker inspect 对比，发现他人改动即停。
- **卷挂载权限**：容器 `read_only: true` + `cap_drop ALL`，卷须以 rw 显式挂；缓存目录需 `0o777`（store 已对子目录 chmod）。
- **记录与缓存一致性**：record 在 commit 成功后写；若 commit 成功但 record 写失败，下次准备会重写新 record——可接受的最终一致（不产生假成功记录）。
- **镜像层膨胀回归**：以 SC-004 机检 commit 前后镜像大小对比守护。
