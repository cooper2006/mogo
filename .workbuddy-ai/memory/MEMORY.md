# mogo 项目长期记忆

> 一页版要诀（已入仓、团队共享）：`docs/runbooks/build-release-cheatsheet.md`；
> 详细：`deploy/production/REMOTE-PUSH-DEPLOY.md`、`docs/offline-bundle-system.md`。
> 只记容易忘的口径；**已入库，不放凭据**

## 〇、Kiri builder 口径（2026-11-24，官方文档 docs.runkiri.com/docker/builds/）

- **2026-12-09 实测 context = `colima`**（`docker context show`），且 `docker ps` 能看到 `mogo-user-web-1` → 当前实际运行引擎是 colima。
  **构建前先 `docker context show`，以实测为准，不要凭记忆切 dory/kiri。**
- **docker context 曾迁移到 `dory`**（2026-11-24 用户确认；kiri 仍可用但默认 context 已切）。
  - 当前默认 context = `dory`（`unix:///Users/cooper/.dory/dory.sock`）；`kiri`（`unix:///Users/cooper/.kiri/run/docker.sock`）仍在。
  - **构建/容器操作都基于 dory**，不要再默认 `docker context use kiri`。dory 下的 buildkit 容器名需单独确认（不再用 kiri-build0）。
  - 查 builder 仍看 `~/.docker/buildx/instances/` + `docker ps --filter name=buildx_buildkit`。
  - **若某次操作发现容器不可见**（`docker ps` 空）：先 `docker context show`，确认是否在 `dory`；不要默认切回 kiri。
- **官方唯一 builder = `kiri-build`**（`kiri setup` 注册在 `kiri` context；node `kiri-build0`；容器 `buildx_buildkit_kiri-build0`；缓存卷 `buildx_buildkit_kiri-build0_state`；docker-container driver + default-load=true）。手工重建命令：`docker buildx create --name kiri-build --driver docker-container --driver-opt default-load=true kiri`。
- **不要**用 `BUILDX_BUILDER=kiri` / `docker --context kiri buildx use kiri`：context 名下无同名 builder 时 buildx 会自动建一个叫 `kiri` 的实例，与 `kiri-build` 指向同一 node → Builds 视图 history **任务记两份**。这就是"过段时间又两个 builder"的根因。发现多余 `kiri` 实例就删它，保留 `kiri-build`。
- buildx CLI 的 `ls/inspect/history/create` 在本机 kiri context 下**会卡死 SIGTERM**；不影响 `docker compose build`。查 builder 直接看 `~/.docker/buildx/instances/`（定义文件）+ `docker ps --filter name=buildx_buildkit`，别依赖 CLI。容器被删后下次构建会按实例定义自动重建，缓存卷不丢。
- 项目脚本里 `BUILDX_BUILDER` 默认值 `kiri-bk2`（k3s 脚本 / pnpm_store_bundle.sh）是别的场景，**本地别沿用**。

## 一、离线 bundle / 构建加速（2026-11-20 定型）

- bundle 在服务目录（apt/pip/playwright/pnpm-store/docling 五类 `*-bundle.tar.gz`），**不入库**；
  缺失跑 `scripts/*_bundle.sh save && pack`（pnpm 用 `scripts/pnpm_store_bundle.sh`）。
- 每个 Dockerfile 有 `FROM ... AS offline-bundles` 解包阶段，主阶段 `--mount=type=bind,from=offline-bundles`。
  **禁止改回** `source=*bundle.tar.gz` —— 会让 RUN 每次 cache miss，1~3 秒退化到 3~17 分钟。
  守卫：`deploy/tests/test_offline_bundle_cache.py`。
- 覆盖 6 个 Dockerfile / 10 个应用镜像（含 `user-web/Dockerfile.prod`；无 `.prod` 那个是 dev-only npm 镜像，别误判）。
- 挂载只读：RUN 里不能 `rm` 解包目录（exit 1）；占位 bundle 靠 `|| true` + 目录判断回退联网。
- 排查构建慢：`buildx history ls`（看 cached%）→ `history logs <id>`；离线生效看 `Installing ... offline`。
- buildx 坑（kiri）：`credsStore=osxkeychain` 缺 helper → 临时 `DOCKER_CONFIG`（去 credsStore + 拷 buildx/contexts）；
  buildkit 镜像用 `docker.1ms.run/moby/buildkit:buildx-stable-1` retag；FROM 超时给 builder 配 docker.io mirror
  （`--buildkitd-config` + `COMPOSE_BUILDER`）。

## 二、本地 registry = Zot（地址 localhost:5000/mogo，替代 Harbor）

- **Harbor 已替换为 Zot**（2026-11-25 用户确认；Harbor 在 `~/harbor` 不再使用）。
- 命名：`localhost:5000/mogo/<service>:<tag>`（不再用 `movo/` 前缀）。
- 脚本变量：`REMOTE_IMAGE_REGISTRY` / `APP_IMAGE_REGISTRY` 默认取 `MOGO_IMAGE_REGISTRY`（`.env` 里 = `localhost:5000/`）。
- **不要再硬编码 `ghcr.io/mogoai`**（永远拉不到的分发名）。
- 省传输：已有同内容镜像时 `docker tag` 原地改名，零传输。
- Harbor 旧镜像（`127.0.0.1:8080/movo/*`）已清理完毕。
- **Harbor 目录** `~/harbor` 已删除，服务不可访问。不要再尝试启动 Harbor。

## 三、本地构建

- 构建源 = **Kiri**（2026-11-23 从 OrbStack 全量迁回；Kiri 开源、OrbStack 闭源）。
  三个脚本默认 context = **`kiri`**，日常无需传参；换引擎再传 `LOCAL_CONTEXT` / `MOGO_DOCKER_CONTEXT`。
- 架构：**本地 test = `linux/arm64`（默认）**，只有远端发布用 `linux/amd64`。compose v5.5.0
  拒绝 `DOCKER_DEFAULT_PLATFORM`、不支持 `build --platform`。
- 应用镜像 **10 个** = 7 核心 + sandbox 三件套；`./mogo build` 自动带全；缺了远端 up 失败/误删镜像。
- 前端 `dist` 必须宿主机预构建（QEMU 下 vite/esbuild 崩），构建带 `MOGO_PREBUILT_DIST=true`。
- **tag 随 HEAD 变、`.env` 不参与 CLI**：`up/build` 按 `git HEAD` 派生 tag，`.env` 只影响直接 compose；
  对齐用 `scripts/sync_env_image_tags.sh [--from-running|--check]`（=`make env-sync-tag`）。

## 四、远端推送（离线 amd64 服务器 172.17.5.96）

- 命令：`bash deploy/production/deploy-remote-push.sh --check`（context 默认 kiri）；
  `--force-push` 才覆盖远端同名 tag，`--sync-secrets` 同步两端密钥。
- 比对看 **`RootFS.Layers` 层指纹**（跨存储引擎镜像 ID 天然不等）。
- 远端 `up -d` 必须带 `COMPOSE_PROFILES=...,sandbox`：否则「离线包管理」读不到源（30s 超时）、
  审批中心连带 10s 超时。
- 两端共享外部 PanWeiDB → `runtime.env` 必须两端一致，否则模型 Key 解密失败；`--sync-secrets`
  会备份 + md5 校验 + 重启（含 `deployment-observer`）。
- 部署脚本改 `.env` 为 prod 值且**不还原**：收尾要恢复 `MOGO_PROFILE=test`、
  `MOGO_PLATFORM=linux/arm64`、删 `MOGO_PULL_POLICY`，并 `docker context use default`。
- 大镜像失败会在远端 `~/mogo-deploy/images/` 残留 tar 打满分区，需清 + prune。

## 五、通用坑

- **zsh**：`"$s:latest"` 的 `:l` 是修饰符 → `chat-apiatest` 怪名；一律用 `"${s}:latest"`。
- pytest `tmp_path` 需 `--basetemp`（shim 冲突）。
- **DSH native binding / noexec tmpfs**：容器内 `/tmp` 是 `noexec tmpfs`，`node-addon-native-custom-loader`
  把 `.node` 拷到 `/tmp/.../native-cache` 再 dlopen 会 `failed to map segment from shared object`。
  靠 `NARB_DISABLE_NATIVE_CACHE=1` 禁用缓存解决（compose 已给主进程设）。**新增隔离子进程时
  必须把 `NARB_DISABLE_NATIVE_CACHE`/`NARB_NATIVE_CACHE_DIR` 加进 env 白名单**，否则插件安装报
  `No usable native binding found for node-addon-require-builtin-linux-arm64-gnu (auto)`。
  位置：`services/chat-api/dsh/runtime-host/src/isolated-plugin-runtime.mjs::childEnvironment()`。
- **改 dsh-runtime-host 源码后**：必须 `bash mogo build` 重建镜像 + `docker compose up -d --force-recreate`
  才生效；`bash mogo restart` 只重启旧容器、代码不更新。直接 compose 要带
  `MOGO_DSH_RUNTIME_HOST_IMAGE=localhost:5000/dsh-runtime-host:<tag>` 覆盖 .env 的旧 registry 路径。
- **`bash mogo up` 失败提示镜像缺失**：tag 由 git HEAD 派生（如 `0e626c3f`），镜像名是
  `localhost:5000/<svc>:<tag>`（无 `/mogo` 段），而 .env 里是 `localhost:5000/mogo/<svc>`——
  这是两套命名，构建产物在前者；别把 up 失败误判为要重 build 或要走 registry。
