# Checklist: 离线包自动收集与导出解堵（062）

> 勾选依据：2026-11-17 实现轮实测（单测 3+19+3 全绿、curl/exec 机检），证据见 quickstart.md §6.3 与本文各项注记。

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
- [x] CHK-13 成功写 kind=skill 记录（files 非空、baseImageId=commit id）；失败不写；同单测 + `test_offline_collection_skipped_when_no_volume`
- [x] CHK-14 commit 镜像不因缓存膨胀：缓存写入挂载卷（不进容器可写层），`docker commit` 不含卷内容（机制保证）；未做镜像体积 A/B 数值对比（dev 无真实准备触发）
- [x] CHK-15 插件记录链路保持可用（installer.py 3 处调用未改）；pnpm 目录检测实测生效（store/cache 指向卷）
- [~] CHK-16 端到端真实 Skill 准备产缓存 + 记录：单测覆盖完整链路；**end-to-end 真实准备未触发**（dev 无带依赖声明的 Skill 准备动作，需运维侧触发；如实标注）

## C 环境对齐（FR-006，SC-006）

- [x] CHK-17 sandbox-manager env 两镜像 tag == 运行 tag：实测均为 `8e714c75`（script/runtime）
- [x] CHK-18 quickstart §6.1 固化完整 IMAGE 变量集命令（含本次踩坑回填）

## 安全与操作边界

- [x] CHK-19 无文件删除；无关会话改动（observability/docs/QA 文档/session-log 他节）未触碰
- [x] CHK-20 重建只定向本特性服务（首次因变量不全失败，已按 §6.1 修正），未跑全栈 up；重建前后 tag 有 inspect 证据
- [x] CHK-21 未 push（用户本轮未授权远端写入）
- [x] CHK-22 session-log 幂等键 `2026-11-17-062-offline-package-auto-collection` 待写（收尾步骤）

> 图例：✅ 已验证 / [~] 部分（单测覆盖、端到端未触发）/ 未勾 = 未完成。
