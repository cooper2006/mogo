# Requirements Checklist: 离线包自动收集与导出解堵（062）

**Purpose**: 校验 062 规约的完整性与可测性（FR-001~008 / SC-001~006 / 跨卷缓存与导出身份契约），附实现轮与端到端补强轮实测证据。
**Created**: 2026-11-25（r7 审计补齐；原清单 checklist.md 2026-11-17/18）
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [tasks.md](../tasks.md) · [quickstart.md](../quickstart.md)

**Note**: 本清单由特性根目录 `checklist.md`（实现轮 + 2026-11-18 端到端补强轮）归位至标准路径，条目与实测注记原样保留。
**Review Ownership**: 本清单是 reviewer-owned 的需求质量复核产物；仅当 reviewer 判定该需求质量标准已满足时才勾选 `[x]`。
**Marker Semantics**: `[x]` 表示需求质量已被复核并满足，不代表实现工作完成；`[ ]` 表示仍需澄清、修正或 reviewer 评估。

## SDD 合规

- [x] CHK-01 spec.md 含 4 个 US（优先级/独立测试/Acceptance）、FR-001..008、SC-001..006、Assumptions、范围外
- [x] CHK-02 plan.md 含 Technical Context、Constitution Check、关键决策 D1-D5、项目结构、phases、风险
- [x] CHK-03 tasks.md 覆盖全部 FR/SC（Acceptance Coverage 表）
- [x] CHK-04 用户 21:16 ABC 全做 + 21:27 先 specs 后代码，已在 spec 背景与 INDEX 第九节留痕

## A 导出解堵（FR-001/002，SC-001/002）

- [x] CHK-05 `export_to` 空 store + 镜像不可查 → 成功 zip；单测 `test_empty_store_exports_without_image_check` + 实测 HTTP 200/manifest.json
- [x] CHK-06 有 skill 包 + script 镜像不可查 → ValueError；单测 `test_export_with_skill_packages_requires_script_image`
- [x] CHK-07 下游 400 → 客户端 400 + detail 原文；实测 `records=bad` → 400 `Invalid preparation record selection`
- [x] CHK-08 连接级错误 → 503；单测 `test_export_connection_error_is_503`
- [x] CHK-09 025 状态码透传满足（与 /import 400 特判同口径）

## B 收集接线（FR-003/004/005，SC-003/004/005）

- [x] CHK-10 compose 有 offline-packages 卷；sandbox-manager / dsh-runtime-host（含池化 1/2/3）均挂 `/offline-packages`；docker inspect 实测两容器挂 `mogo_offline-packages -> /offline-packages`
- [x] CHK-11 prepare_skill.py pip 去 --no-cache-dir、npm_config_cache 指向卷、apt lists 卷内留副本原目录删；单测 `test_pip_install_uses_volume_cache` + `test_cache_dirs_created_on_volume`
- [x] CHK-12 准备容器 Mounts 含 `/offline-packages:rw`，`/skill:ro` 保留；单测 `test_offline_package_volume_mounted_and_recorded`
- [x] CHK-13 成功写 kind=skill 记录（files 非空、baseImageId=基础脚本镜像 ID，与导出 manifest/import 身份校验同口径；2026-11-18 轮由 commit id 修正）；失败不写；同单测 + `test_offline_collection_skipped_when_no_volume`
- [x] CHK-14 commit 镜像不因缓存膨胀：缓存写入挂载卷（不进容器可写层），`docker commit` 不含卷内容；2026-11-18 实测 A/B：skill-deps 436MB vs 基础 sandbox-script 432MB（差≈安装本体），卷内缓存≈40MB 未进镜像
- [x] CHK-15 插件记录链路保持可用（installer.py 3 处调用未改）；pnpm 目录检测实测生效（store/cache 指向卷）
- [x] CHK-16 端到端真实 Skill 准备产缓存 + 记录：2026-11-18 两次真实准备（pip six / apt hello / npm ms 三类声明）均 ready；卷内 pip 10 / npm 4 / apt-archives 2 / apt-lists 13 文件，kind=skill 记录 files=26、declared 正确；带记录导出与全量导出均 200 + zip（27 文件，baseImageId 条件嵌入、runtimeImageId 不要求）

## C 环境对齐（FR-006，SC-006）

- [x] CHK-17 sandbox-manager env 两镜像 tag == 运行 tag：2026-11-17 轮均为 `8e714c75`；2026-11-18 轮 script=`b0bba2dc-062apt`（准备实际所用）、runtime=`1e5ac454`（== 运行中 dsh-runtime-host），inspect 证据见 quickstart §6.4
- [x] CHK-18 quickstart §6.1 固化完整 IMAGE 变量集命令（含本次踩坑回填）

## 安全与操作边界

- [x] CHK-19 无文件删除；无关会话改动（observability/docs/QA 文档/session-log 他节）未触碰
- [x] CHK-20 重建只定向本特性服务（首次因变量不全失败，已按 §6.1 修正），未跑全栈 up；重建前后 tag 有 inspect 证据
- [x] CHK-21 未 push（用户本轮未授权远端写入）
- [x] CHK-22 session-log 幂等键 `2026-11-17-062-offline-package-auto-collection-impl`（实现轮）与 `2026-11-18-062-e2e-verification-hardening`（补强轮）已写

## 2026-11-18 端到端补强轮（FR-003/004/008 深化）

- [x] CHK-23 apt .deb 直落卷：`prepare_skill.py` 以命令行 `-o Dir::Cache::archives=<卷>/apt-archives` 绕过基础镜像 docker-clean 钩子（钩子只删默认路径）；不改 apt.conf.d、不进 commit 层；实测 hello_2.10-3_arm64.deb 落卷，二次准备 `Need to get 0 B` 命中复用；单测 `test_apt_cache_options_point_to_volume` / `test_apt_install_uses_volume_cache`
- [x] CHK-24 npm TLS 信任：Node 24 内置 CA 库对 npmjs/npmmirror 证书链均报 UNABLE_TO_VERIFY_LEAF_SIGNATURE（pip 系统 CA 库同主机正常）；准备容器 env 注入 `NODE_OPTIONS=--use-system-ca`，镜像内实测 fetch 200；global 源一次通过
- [x] CHK-25 TLS 校验错误纳入 `retryable_failure`（leaf signature/self-signed/verify failed/expired/altname），镜像源回退可达；单测 `test_tls_verification_failures_trigger_fallback`
- [x] CHK-26 npm `_logs` 不混入包源：env `npm_config_logs_dir=/tmp/mogo-npm-logs` + `cache_files`/`export_to` 排除 `_logs`；实测记录与 zip 均无日志；单测 `test_cache_files_exclude_locks_partial_and_logs` / `test_export_excludes_npm_debug_logs`
- [x] CHK-27 收集记录 baseImageId 改为基础脚本镜像 ID（原误用 commit 派生镜像 ID）；实测 r2 记录 baseImageId == `docker image inspect sandbox-script:b0bba2dc-062apt .Id`；单测断言同步修正

> 图例：✅ 已验证 / [~] 部分（单测覆盖、端到端未触发）/ 未勾 = 未完成。
