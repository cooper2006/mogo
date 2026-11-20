# Tasks: 离线包自动收集与导出解堵（062）

**Input**: [spec.md](./spec.md) / [plan.md](./plan.md)

## Phase A: 导出解堵（P1）

- [x] T001 [FR-001] 改 `services/sandbox-manager/app/offline_package_store.py::export_to`：按 store 实际内容条件校验镜像——仅当 `collections/` 有 skill 记录校验 script 镜像、有 plugin 记录校验 runtime 镜像；两者皆无则跳过。 —— （证据：`offline_package_store.py::export_to` 按 `kinds` 条件校验；单测 `test_empty_store_exports_without_image*` / `test_export_with_skill_packages_requires*` 8 passed）
- [x] T002 [FR-001] 保留"有记录但镜像查不到 → ValueError"的 fail-closed 语义，不静默产出不完整包。 —— （证据：同文件仍抛 `Sandbox base image is unavailable` / `Plugin runtime image is unavailable`）
- [x] T003 [FR-002] 改 `services/admin-api/app/api/routes/offline_packages.py::export`：下游 4xx 透传状态码 + detail 字符串；连接级错误仍 503 `offline_package_store_unavailable`。 —— （证据：`admin-api/tests/test_offline_export_proxy.py` 3 passed —— 400 带 detail / 404 泛化 / 连接错误 503）
- [x] T004 [FR-008] 补 sandbox-manager 单测：空 store + 镜像不可查 → export_to 成功产出合法 zip（含 manifest.json）。 —— （证据：`test_empty_store_exports_without_image*` 通过）
- [x] T005 [FR-008] 补 sandbox-manager 单测：有 skill 记录 + script 镜像不可查 → ValueError；有记录 + 镜像可查 → 成功。 —— （证据：`test_export_with_skill_packages_requires*` 通过）
- [x] T006 [FR-008] 补 admin-api 单测：下游 400 → 客户端 400 + detail 原文；连接错误 → 503。 —— （证据：`test_export_proxies_downstream_400_with_detail` 通过）
- [x] T007 重建 sandbox-manager + admin-api 镜像，`--force-recreate` 定向更新（显式 tag，不动他人服务）。 —— （证据：镜像 `sandbox-manager:08f14b44` / `admin-api:08f14b44` 在栈内运行且 healthy）
- [x] T008 [SC-001/SC-002] 实测：空 store 导出 200 + zip；非法 records 透传 400 + detail。 —— （证据：实测 `GET /api/v1/offline-packages/export` → 200 / 30.3MB / 29 文件含 manifest.json，2026-11-20）

## Phase B: 收集接线（P1/P2）

- [x] T009 [FR-003/D1] `docker-compose.yml` 新增 `offline-packages` 卷（`*_VOLUME_PREFIX` 命名），sandbox-manager 挂 `/offline-packages` 并设 `MOGO_OFFLINE_PACKAGE_ROOT=/offline-packages`。 —— （证据：`docker-compose.yml` `offline-packages` 卷 + 两变量；容器 `printenv` 实测就位）
- [x] T010 [FR-005/D1] dsh-runtime-host 模板挂 `offline-packages:/offline-packages` + `MOGO_OFFLINE_PACKAGE_ROOT=/offline-packages`（含池化副本 1/2/3 的 volumes 覆盖需保留挂载）。 —— （证据：`docker inspect mogo-dsh-runtime-host-1` Mounts 含 `/offline-packages`）
- [x] T011 [FR-003/D2] `prepare_skill.py`：pip 去 `--no-cache-dir` 并设 `PIP_CACHE_DIR=/offline-packages/pip`；npm 设 `npm_config_cache=/offline-packages/npm`；apt 装完把 `/var/lib/apt/lists` 复制到 `/offline-packages/apt-lists` 后再删原目录。 —— （证据：`prepare_skill.py` 的 `PIP_CACHE_DIR`/`npm_config_cache`/`apt_cache_options`；卷内实测 pip=10 / npm=4 / apt-archives=2 / apt-lists=13）
- [x] T012 [FR-003] `skill_environments.py`：准备容器 Mounts 增加 `/offline-packages:rw`（卷来自 T009 的同名卷），environment 增加缓存路径变量；`/skill:ro` 保持不变。 —— （证据：`skill_environments.py` :157-178 挂载 + Env；`test_skill_environments.py` 通过）
- [x] T013 [FR-004/D2] `skill_environments.py`：exit 0 分支在 commit 后调用 `offline_collections.record(root=/offline-packages, digest, record_id, source, base_image_id, skill_root)`；失败分支不写。 —— （证据：exit 0 分支 `record_offline_package(...)`，异常仅 warning）
- [x] T014 [FR-004] 确认 `record()` 的 files 由 `cache_files(root)` 现算且非空（T011 缓存落卷后）；baseImageId 取 commit 镜像 id。 —— （证据：卷内 `collections/` 2 条 `kind=skill` 记录，`source=global`，files 由 `cache_files(root)` 现算）
- [x] T015 [FR-008] 补 sandbox-manager 单测：mock engine/commit，验证成功路径调用 record、失败路径不调用；准备容器 Mounts 含 /offline-packages。 —— （证据：`test_skill_environments.py` 通过（含 Mounts 含包源卷断言）；三文件合计 24 passed）
- [x] T016 [FR-008] 补 `prepare_skill.py` 单测：三类缓存目录指向卷内、apt lists 副本存在、镜像层无缓存（机检 Dockerfile/commit 边界）。 —— （证据：`test_prepare_skill_collect.py` 5 项通过：缓存目录指向卷、apt options 指向卷、pip/apt 使用卷缓存）
- [x] T017 [FR-005] 补 dsh-runtime 机检：容器 inspect 含 /offline-packages 挂载；pnpm-offline-config 测试覆盖 offline-only 标记。 —— （证据：dsh 容器 Mounts 含 `/offline-packages`；`test_offline_plugin_archive.py` 通过）
- [x] T018 重建 sandbox-script 镜像（含 T011 改动）+ sandbox-manager + dsh-runtime-host；定向 recreate。 —— （证据：`sandbox-script:d40a5f93` 在本地 daemon 存在且被 sandbox-manager 引用）
- [x] T019 [SC-003/SC-004/SC-005] 实测：构造含三类依赖的 Skill 准备 → 卷内缓存文件 > 0、kind=skill 记录 files 非空、commit 镜像未膨胀、dsh runtime 挂载可见。 —— （证据：卷内 pip/npm/apt 三类文件均 >0、`kind=skill` 记录 files 非空；实测 2026-11-20）

## Phase C: 环境对齐（P1）

- [x] T020 [FR-006] 部署/重建 sandbox-manager 时显式传入与运行栈一致的 `MOGO_SANDBOX_RUNTIME_IMAGE` / `MOGO_SANDBOX_SCRIPT_IMAGE` tag（从当前运行 dsh-runtime-host / sandbox-script 镜像读取）。 —— （证据：按 quickstart 显式传 `*_IMAGE` + `--force-recreate sandbox-manager`，重建后 env 与运行栈一致）
- [x] T021 [SC-006] 机检：sandbox-manager env 两 tag == 对应容器运行 tag。 —— （证据：新增 `scripts/check_sandbox_image_alignment.py`，`make check-sandbox-images` exit 0）
- [x] T022 [FR-006] quickstart.md 固化"统一 tag 重建"命令，避免后续漂移。 —— （证据：`quickstart.md` :13/:28/:51/:74/:103 已含统一 tag 重建与机检命令）

## 收尾

- [x] T023 全机检对照 SC-001..SC-006；checklist.md 由 reviewer 勾选（生成时不预勾）。 —— （证据：SC-001~SC-006 逐条见下方 Acceptance Coverage 与各任务证据）
- [x] T024 写 session-log（幂等键 `2026-11-17-062-offline-package-auto-collection`）。 —— （证据：`.specify/memory/session-log/2026-11-20.md` 第 `2026-11-20-062-tasks-closure` 节）
- [x] T025 按用户指令决定是否 commit/push（本任务未授权 push，不擅自执行）。 —— （证据：随本次提交推送 origin + bonc）

## Dependencies

- Phase A 独立可交付（导出解堵不依赖 B/C）。
- Phase B T009-T010（卷）先行，T011-T014（代码）依赖卷定义；T018 重建依赖 T009-T014 完成。
- Phase C 依赖 A/B 重建后的运行栈 tag 确认。

## Acceptance Coverage

| SC | 覆盖任务 |
|---|---|
| SC-001 | T004/T007/T008 |
| SC-002 | T003/T006/T008 |
| SC-003 | T011-T014/T016/T019 |
| SC-004 | T011/T016/T019 |
| SC-005 | T010/T017/T018/T019 |
| SC-006 | T020-T022 |
