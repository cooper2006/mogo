# 离线构建 Bundle 体系说明

> 目的：把构建时"需要从互联网（尽量国内源）下载的文件"缓存到 `base-images/` 目录，**按 `amd64` / `arm64` 分架构保存**，再按架构生成 tar 文件，构建时离线使用，避免重复下载、加速本地/CI 构建。
>
> 环境说明（2026-11-23 更新）：本地开发栈跑在 **Kiri** 上（完全开源；已从闭源的 OrbStack
> 全量迁回），全局默认 context 与 `deploy/production/` 下三个脚本的默认值均为 `kiri`，
> 日常无需传参。镜像统一用本地 Harbor `127.0.0.1:8080/movo`。
> 本文的 bundle 路径是宿主机共享文件，**不随引擎/context 变化，不需要迁移**；
> 完整流程见 [`docs/dev-build-guide.md`](dev-build-guide.md)。

## 两套离线体系：构建期 bundle（本文）vs 运行期「离线包源」

仓库里有两套名称相近、但数据与消费方完全不同的离线机制，勿混淆：

| | 构建期 bundle（本文） | 运行期「离线包源」（admin 页面） |
|---|---|---|
| 数据位置 | 宿主机 `base-images/`（整目录 gitignore） | sandbox-manager 状态卷 `offline-packages/`（`OFFLINE_PACKAGE_ROOT` 可覆盖） |
| 数据种类 | 基础镜像 tar、apt `.deb`、pip wheel、pnpm store+CLI、playwright 浏览器、docling 模型、代理根 CA | pip / npm / pnpm / pnpm-cache / apt-archives / apt-lists / plugin-archives / collections（环境准备记录） |
| 生产方式 | `scripts/*_bundle.sh` 在目标架构容器内在线抓取后 `pack` | Skill/插件环境准备时自动捕获（chat-api `app/dsh_runtime/plugin_management/offline_package_capture.py`）+ 插件归档上传 |
| 消费方 | Dockerfile `--mount=type=bind` 挂载 `*-bundle.tar.gz`，镜像构建离线安装 | sandbox-manager `/v1/offline-packages`（清单/仅离线开关/导出/导入）→ admin-api `/api/offline-packages` 代理 → admin-web「系统运维 → 离线包源」页 |
| 跨网迁移 | tar / tar.gz 拷贝 + `docker load` | 页面导出 zip（`manifest.json` + sha256 + 平台/镜像身份校验）→ 内网页面导入 |

**admin「离线包源」页不读 `base-images/`**：base-images 里的 wheel/deb/pnpm store 服务于**镜像构建**；运行期包源服务于**沙箱内 Skill/插件安装**，两者同类不同源、布局不同。运行期 store 的导出/导入契约见 `services/sandbox-manager/app/offline_package_store.py`（KINDS 八类、2GiB 归档上限、平台与基镜像/运行时镜像 identity 校验、路径逃逸与符号链接防护）。

## 目录结构

```
base-images/                        # 整目录 gitignore（/base-images/），宿主机本地数据
├── images/<arch>/*.tar             # 基础镜像；manifest.txt 只列构建基座（python/node/nginx）
│                                   #   alpine/redis/weaviate tar 属运行时镜像；panweidb 仅 arm64
├── apt/<service>/<arch>/           # 各服务 apt 离线包（.deb + Packages 索引 + manifest.txt）
├── pip-wheels/<service>/<arch>/    # pip 离线 wheel 缓存；pip-wheels/manifest.txt 按服务汇总
├── playwright/
│   ├── browsers/<arch>/            # chromium-1194 / chromium_headless_shell-1194 / ffmpeg-1011
│   └── manifest.txt                # playwright_version=1.56.0
├── docling-models/                 # docling 模型（刻意不分架构）
│   ├── models/  RapidOcr/  docling-project--docling-models/  docling-project--docling-layout-heron/
│   └── manifest.txt
├── pnpm-store/                     # pnpm v11 内容寻址 store + 各架构 pnpm CLI
│   ├── store/v11/{files,index.db,links,projects}
│   ├── store-prev/v11/             # 旧 store 备份（现行脚本不引用）
│   ├── pnpm-cli/<arch>/pnpm        # @pnpm/exe.<platform-arch> 原生二进制（12.14.0）
│   └── manifest.txt
└── ca/proxy-root.crt               # 代理根 CA（proxy_ca_bundle.sh，见下文）
```

- `docling-models` **不分架构**：模型目录只有 `safetensors`/`onnx`/`json`，没有 `.so`、没有可执行文件，纯数据跨架构通用。
- 各 `<arch>` 子目录：`amd64` / `arm64`。
- 脚本工作目录（**不是 bundle 数据**）：`.pack-staging/`（打包 staging）、`.pack-fingerprints/`（可复现打包指纹）、`apt/.fetch-logs/`、`pip-wheels/.fetch-logs/`（fetch 日志）。另有历史探测/备份残留 `.pnpm-fetch-stage/`、`.store-probe/`、`.probe_img/`、`pnpm-cli-probe/`——现行脚本均不引用，清理前需人工确认归属。

## 基础镜像（`base-images/images`）

- 以 tar 形式保存：`arm64/` **7 个 tar**（含 `panweidb_3.2.0.tar`），`amd64/` **6 个**（无 panweidb）。
- `manifest.txt` **只列构建期基础镜像**——当前 3 个：`python:3.13-slim-bookworm` / `node:24-bookworm-slim` / `nginx:1.31.5-alpine3.24-slim`（2026-11-17 重新生成）。它由 `deploy/cli/base-images.sh` 的发现清单（`MOGO_BASE_IMAGE_DOCKERFILES` 解析各 Dockerfile 的 `FROM`）驱动；alpine / redis / weaviate / panweidb 等**运行时镜像不在 manifest 内**，离线部署由 `deploy/production/deploy-offline.sh` 按 `*.tar` 全量加载覆盖（口径见 024 spec FR-053/FR-054 与 `docs/dev-build-guide.md` §4）。发现清单 ↔ 构建目标的双向守卫是 `scripts/check_base_image_discovery.sh`（已纳入 CI）。
- **离线构建前必须先 `docker load`**：Docker daemon 无法从 docker.io 拉取缺失架构的镜像（本机网络只通代理/国内源）。加载后规范名标签（如 `node:24-bookworm-slim`）即变为对应架构，构建/运行原生进行。
- 导出/加载/校验脚本是 `scripts/export_base_images.sh`（子命令 `save` / `load` / `list` / `verify`，选项 `--platform` / `--mirror` / `--manifest-only` / `--allow-platform-mismatch`），复用构建自身的基础镜像发现逻辑，导出集不会与 Dockerfile 实际引用漂移。

```bash
docker load -i base-images/images/arm64/node_24-bookworm-slim.tar
docker load -i base-images/images/arm64/nginx_1.31.5-alpine3.24-slim.tar
docker load -i base-images/images/arm64/python_3.13-slim-bookworm.tar
docker load -i base-images/images/arm64/redis_7.4.2-alpine.tar
docker load -i base-images/images/arm64/semitechnologies_weaviate_1.25.7.tar
```

## Bundle 脚本（`scripts/`）

| 脚本 | 作用 | 子命令 |
|---|---|---|
| `apt_packages_bundle.sh` | 各服务 apt `.deb` + 索引离线包 | `save` `fetch` `fetch-one` `pack` `list` `packages` `verify` `audit` |
| `pip_wheels_bundle.sh` | pip wheel 离线缓存 | `save` `fetch` `fetch-one` `pack` `list` `verify` |
| `playwright_browsers_bundle.sh` | playwright 浏览器 | `save` `fetch` `pack` `list` `verify` |
| `docling_models_bundle.sh` | docling 模型（不分架构） | `save` `fetch` `pack` `list` `verify` |
| `pnpm_store_bundle.sh` | pnpm store + 各架构 pnpm 原生 CLI | `fetch` `cli` `pack` `save` `status` |
| `proxy_ca_bundle.sh` | 代理根 CA（sandbox 镜像 pip 段用，见下节） | `export` `pack` `status` |
| `export_base_images.sh` | 导出/加载/校验基础镜像 tar | `save` `load` `list` `verify` |
| `bundle_pack_lib.sh` | 可复现打包公共库（被各 `pack` source；staging `.pack-staging/`、指纹 `.pack-fingerprints/`） | —（库） |
| `check_base_image_discovery.sh` | 发现清单 ↔ 构建目标双向守卫（CI，024 FR-053） | 直接执行 |
| `generate-hashes.sh` | 依赖哈希生成（版本须与目标服务 BASE_IMAGE 一致） | 直接执行 |

通用子命令（以 apt 为例）：

```bash
ARCH_LIST=arm64 scripts/apt_packages_bundle.sh save <service>   # fetch + pack 一步到位
scripts/apt_packages_bundle.sh fetch <service>                  # 仅下载到 base-images/apt/<svc>/<arch>/
scripts/apt_packages_bundle.sh pack <service>                   # 仅重新打包 tar.gz 到构建上下文
```

**fetch 原理**：在"目标架构的基础镜像容器"里在线 `apt-get update`（国内镜像）+ `--reinstall --download-only` 把 `.deb` 抓到 `base-images/apt/<svc>/<arch>/`，并拷贝 apt 索引（`Packages.lz4` + `InRelease`）。`pack` 再把该目录打成 `services/<svc>/apt-packages-bundle.tar.gz` 供 Dockerfile 挂载后离线安装（`apt-get install --no-download`）。

## 代理根 CA bundle（`base-images/ca/`）

`scripts/proxy_ca_bundle.sh`（`export` / `pack` / `status`）管理 `base-images/ca/proxy-root.crt`。背景：pip 自带 vendored certifi CA bundle，**不读系统信任库**；宿主机出口若经 TLS 终止代理，服务端证书链到私有根 CA，sandbox 镜像的 pip 段会证书校验失败。该 bundle 把代理根 CA 带进构建（`.gitignore` 单列 `base-images/ca/`）。无代理的环境不需要此类 bundle。

## pnpm bundle（第五类 bundle）

覆盖 `admin-web` / `user-web` / `dsh-runtime-host` 三个 Node 服务。此前它们每次构建都要从 `registry.npmmirror.com` 拉 600–1000 个包；在 Apple Silicon 上用 QEMU 仿真构建 linux/amd64 时实测 `npm install -g pnpm` **722.6s**、`admin-web` 整段安装 **1081.2s**（`backups/amd64-push-20261108/amd64-build.log` #49 / #50）。

当前 manifest（`base-images/pnpm-store/manifest.txt`，2026-11-09 生成）：`pnpm_version=12.14.0`、`store_source=pnpm-fetch:multiarch(linux/amd64+linux/arm64)`、`cli_arches=amd64,arm64`、`store_files=61101`、`store_index_rows=1052`。

**必须离线化的有两样，只做 store 不够：**

| 内容 | 来源 | 说明 |
|---|---|---|
| `store/v11/files/...` + `v11/index.db` | 宿主机 `pnpm fetch` + `supportedArchitectures` | 三个服务全量依赖，一次覆盖 linux/amd64 + linux/arm64 |
| `pnpm-cli/<arch>/pnpm` | `@pnpm/exe.linux-x64` / `linux-arm64` | pnpm ≥ 11 的 CLI 是 **平台原生二进制**，不是 JS；`npm install -g pnpm` 本身就要下 ~24MB |

`ARCH_LIST` 默认 **`amd64 arm64`，两种架构的 CLI 都必须进包**：

- `amd64` 是 QEMU 仿真目标，`npm install -g pnpm` 实测 722s；
- `arm64` 是本地 dev 目标（`.env` 为 `MOGO_PLATFORM=linux/arm64`）。原生架构下联网安装确实很快，**但离线／受限网络的构建环境里这一步会直接 `ETIMEDOUT`**——2026-11-09 本地重建就卡在 `services/chat-api/dsh/runtime-host/Dockerfile:24` 的回退分支，`connect ETIMEDOUT 220.181.166.14:443` 耗时 495s。

> ⚠️ **store 内容寻址虽与架构无关，但「需要哪些包」与架构有关**：`optionalDependencies` 会按 `os`/`cpu`/`libc` 选包（`@koromix/koffi-linux-arm64`、`@img/sharp-linux-arm64`、`sherpa-onnx-linux-arm64` …）。从一次 amd64 构建导出的 cache mount 里没有这些包，arm64 `pnpm install --offline` 会报 `ERR_PNPM_NO_OFFLINE_TARBALL` 并回退联网（2026-11-09 实测缺 385 个包）。因此**必须用 `fetch` 显式生成多架构 store**，不能只靠 `save` 复用某次构建的 cache。

若手头已有运行中的目标架构容器，可以零网络拿到 CLI（脚本会直接复用已存在的二进制，跳过下载）：

```bash
mkdir -p base-images/pnpm-store/pnpm-cli/arm64
docker --context kiri cp \
  'mogo-dsh-runtime-host-1:/app/node_modules/.pnpm/@pnpm+exe.linux-arm64@12.14.0/node_modules/@pnpm/exe.linux-arm64/pnpm' \
  base-images/pnpm-store/pnpm-cli/arm64/pnpm
chmod 0755 base-images/pnpm-store/pnpm-cli/arm64/pnpm
scripts/pnpm_store_bundle.sh pack
```

> 排查口径：构建日志里出现 `npm install --global pnpm@12.14.0` 就说明**该架构的 CLI 没命中 bundle**，先跑 `scripts/pnpm_store_bundle.sh status` 看 `cli/<arch>` 是否 MISSING。

```bash
# 推荐：宿主机从 committed lockfile 生成完备多架构 store（宿主机需可联网；
# fetch 会为每个服务准备临时 stage 并追加 supportedArchitectures，一次覆盖
# linux/amd64 + linux/arm64，不依赖构建容器出网）
scripts/pnpm_store_bundle.sh fetch
scripts/pnpm_store_bundle.sh cli     # 可选：只刷新 CLI 二进制，不动 store
scripts/pnpm_store_bundle.sh pack
scripts/pnpm_store_bundle.sh status

# 备选：从 BuildKit cache mount 导出 store。注意这会覆盖 fetch 的结果，
# 且 cache 只含「那一次构建实际装过的包」，通常不完整。
DOCKER_BIN=/opt/homebrew/bin/docker MOGO_DOCKER_CONTEXT=kiri \
  scripts/pnpm_store_bundle.sh save
```

`pack` 只把 `v11/files/` + `v11/index.db` + 各架构 CLI 打进包：宿主机 store 里的
`v11/links/`（硬链接缓存，可达 2GB）和 `v11/projects/` 会被排除，pnpm 在容器内自行重建。
写出三个同内容的构建上下文包（内容指纹相同则跳过重打，复用 `scripts/bundle_pack_lib.sh` 的可复现打包）：

```
apps/admin-web/pnpm-store-bundle.tar.gz
apps/user-web/pnpm-store-bundle.tar.gz
services/chat-api/dsh/runtime-host/pnpm-store-bundle.tar.gz
```

Dockerfile 契约（`ARG PNPM_OFFLINE_INSTALL=true`，由 `docker-compose.build.yml` 显式传入）：

1. **解包发生在独立的 `offline-bundles` 阶段**（2026-11-20 起）：该阶段 `COPY` bundle 后
   `tar -xzf` 到 `/out/pnpm`，主阶段用 `--mount=type=bind,from=offline-bundles,source=/out/pnpm`
   只读挂载解包结果 —— 解包产物既不进最终镜像，也不受主阶段层缓存失效影响；
2. `cp -a` 解包结果进 cache mount `/pnpm-store`，`pnpm install --offline --frozen-lockfile --trust-lockfile`；`--trust-lockfile` 不可省——pnpm ≥ 12 默认会做 supply-chain 策略校验并索要 registry 元数据，纯离线时会报 `ERR_PNPM_NO_OFFLINE_META` 而退化成联网（实测每个元数据请求 10–47s）。联网回退分支不加该参数，保留 pnpm 默认校验；
3. 按 `TARGETARCH` 取 `pnpm-cli/${arch}/pnpm` 装到 `/usr/local/bin/pnpm`，命中即完全不联网；
4. 包缺失/占位（<1KB）、CLI 缺失或 `--offline` 安装失败时**自动回退联网**，不会把构建直接搞挂；但若构建容器本身无外网（例如代理只配在宿主机、构建容器直连 registry 超时），这一步会卡到 npm 超时（实测 `ETIMEDOUT` 495s）才失败。所以 **bundle 必须完备**，回退只能当安全网。

> **构建前必须先 `pack`**：与 pip/apt bundle 一样，这些 tar.gz 不入库（`.gitignore` 已列），而 Dockerfile 的 `offline-bundles` 阶段用 `COPY` 引用它们 —— 文件不存在会直接报 "not found"，构建不会静默退化。

> 📌 一页版操作要诀（含构建/发布命令与排障速查）：
> [`docs/runbooks/build-release-cheatsheet.md`](runbooks/build-release-cheatsheet.md)。

### 为什么解包要单独一个阶段（2026-11-20，实测）

`--mount=type=bind,source=*.tar.gz` 虽然"不产生镜像层"，但它会让**所在 RUN 每次构建都
cache miss**：build 记录显示同平台、同 bundle、同参数的重复构建仍只有 `5%~10% cached`，
pip/apt/playwright/pnpm 四步全量重跑。实测（arm64，`chat-api`）：

| 场景 | 耗时 |
| --- | --- |
| 改造前·冷构建 | 11m17s（apt 134s + pip 172s + playwright 100s + context 传输） |
| 改造前·同参数重建 | 3m24s（仍只有 10% 命中） |
| 改造后·首次 | 2m52s |
| 改造后·重复构建 | **1.2s / 0.4s，73% 命中** |

做法：每个用到 bundle 的 Dockerfile 顶部加一段

```dockerfile
FROM ${BASE_IMAGE} AS offline-bundles
COPY apt-packages-bundle.tar.gz pip-wheels-bundle.tar.gz playwright-browsers-bundle.tar.gz /tmp/bundles/
RUN set -eux; \
    mkdir -p /out/apt /out/pip /out/playwright; \
    tar -xzf /tmp/bundles/apt-packages-bundle.tar.gz -C /out/apt 2>/dev/null || true; \
    ...; \
    rm -rf /tmp/bundles
```

主阶段改成 `--mount=type=bind,from=offline-bundles,source=/out/apt,target=/tmp/apt-offline`，
并把原来的 `du -sb bundle > 1024` 判断换成"解包目录存在"判断（占位 bundle 仍然是空目录，
回退联网的行为不变）。

⚠️ 两个坑：

- 挂载点是**只读**的，原代码里清理用的 `rm -rf /tmp/pip-wheels` 必须删掉/改成 `true`，
  否则 RUN 以 `exit 1` 失败（`rm: cannot remove … Read-only file system`）。
- 判断条件不能再依赖 tar 体积：占位 bundle 解包后是空目录，用 `-d /tmp/x/${arch}` 即可。

适用服务（**2026-11-24 起 8 个 Dockerfile 全部改造完毕，覆盖全部 10 个应用镜像**；11-20 先完成前 6 个，11-24 补齐 sandbox-script 与 sandbox-manager，后者此前仍走公网 pip）：

| Dockerfile | bundle | 对应镜像 |
| --- | --- | --- |
| `services/chat-api/Dockerfile` | apt / pip / playwright | `chat-api` |
| `services/admin-api/Dockerfile` | pip | `admin-api` |
| `services/document-parser/Dockerfile` | apt / pip / docling | `document-parser`（`document-api` + `document-worker` 共用） |
| `services/chat-api/dsh/runtime-host/Dockerfile` | pnpm / apt | `dsh-runtime-host` |
| `apps/admin-web/Dockerfile` | pnpm | `admin-web` |
| `apps/user-web/Dockerfile.prod` | pnpm | `user-web` |
| `services/chat-api/Dockerfile.sandbox-script` | pip | `sandbox-script` |
| `services/sandbox-manager/Dockerfile` | pip | `sandbox-manager`（`deployment-observer` 共用同一镜像） |

> 后两行由 `0e04e17b`（sandbox-script）与 `68df430d`（sandbox-manager）补齐。
>
> ⚠️ `sandbox-manager` 与 `deployment-observer` 在 `docker-compose.build.yml` 里是两个 build 段、共用 `MOGO_SANDBOX_MANAGER_IMAGE`，**两段都必须带 `PIP_OFFLINE_INSTALL: ${PIP_OFFLINE_INSTALL:-true}`**，否则默认 profile 下只有 observer 构建该镜像时会回公网。pip bundle 的 `SERVICE_LIST` 已含 `sandbox-manager`（`scripts/pip_wheels_bundle.sh`），bundle 约 12.4 MiB / 每架构 19 wheel。

> ⚠️ `apps/user-web/Dockerfile`（无 `.prod`）是**仅 dev** 的 `vite dev` 镜像，用 `npm install`，
> compose 构建**不引用**它。判断前端包管理器看 `pnpm-lock.yaml` 与 `Dockerfile.prod`，
> 不要被那个 dev 文件误导（2026-11-20 踩过）。

改造后重复构建实测（arm64，bundle 与代码均未变）：

| 服务 | 改造前重复构建 | 改造后 |
| --- | --- | --- |
| `chat-api` | 3m24s | 1.2s |
| `dsh-runtime-host` | 16m | 3s |
| `document-parser` | 17m23s | 2s |
| `admin-web` | 12m21s | 1s |
| `admin-api` | 2m40s | 1s |
| `user-web` | 7m57s | 0.5s |

### 架构切换后是否仍然离线（2026-11-20 实测）

切到 amd64 后**离线同样成立**，前提是 bundle 里带了 `amd64/` 子目录（构建脚本本来就双架构打包）：

| bundle | amd64 内容（2026-11-20 实测） |
| --- | --- |
| `services/admin-api/pip-wheels-bundle.tar.gz` | 73 wheels |
| `services/chat-api/pip-wheels-bundle.tar.gz` | 146 wheels |
| `services/document-parser/pip-wheels-bundle.tar.gz` | 209 wheels |
| `services/chat-api/apt-packages-bundle.tar.gz` | 124 deb |
| `services/document-parser/apt-packages-bundle.tar.gz` | 202 deb |
| 三个 `pnpm-store-bundle.tar.gz` | `pnpm-cli/amd64/pnpm` + 72,487 个 store 文件 |

验证方式（新 `offline-bundles` 结构下）：

```bash
grep -E "Installing (apt packages|pip wheels|playwright browsers) offline for amd64" /tmp/amd64.log
grep -cE "Get:[0-9]+ http|Fetched [0-9.]+ .*B in|Downloading .*\.whl" /tmp/amd64.log   # 期望 0
```

实测结果：`Installing pip wheels offline for amd64 (73 wheels)`，全文 **0** 条真实下载记录；
playwright 侧在改造前的 amd64 构建里也是 `Browsers installed from the offline bundle`。

> 两个坑：① **必须先 `switch-base-image-arch.sh amd64`**，否则 buildkit 会拿本地 arm64 基础镜像
> 去做 amd64 构建（apt 装 arm64 deb、pip 报 `No matching distribution found`）；
> ② **构建命令必须显式给 `MOGO_*_IMAGE`**，否则 compose 把 `.env` 里 arm64 的 commit tag 覆盖成 amd64。
> 前端两个镜像在 amd64 下还需宿主机预构建 `dist`（QEMU 跑 vite 会崩，见下节）。

### QEMU 下的 vite / esbuild 崩溃（与 bundle 无关，但同属 amd64 离线构建）

即便依赖全离线，`pnpm run build` 仍可能在 QEMU 下 9 秒内崩掉：

```
fatal error: lfstack.push
Error: The service was stopped
```

根因是 Go runtime 的 `runtime/lfstack.go`：把指针与计数打包进一个 uint64 时，QEMU/binfmt 会把地址高位错误地符号扩展（实测 `0xffff6e99f240` → `0xffffffff6e99f240`），于是 `lfstack.push` 直接 fatal。这是**仿真层的硬缺陷，不是资源或并发问题**。

> 已验证无效：`GOMAXPROCS=1 GODEBUG=asyncpreemptoff=1 pnpm run build` 仍在 10.6s 崩在 `lfstack.push`、19.9s 报 `The service was stopped`（`backups/amd64-push-20261108/amd64-build-retry2.log` #36）。环境变量绕不过去。

**现行解法：前端产物预置（opt-in `MOGO_PREBUILT_DIST`）**。前端 `dist` 是纯 HTML/JS/CSS，与架构无关，因此在宿主机原生 arm64 上构建，镜像只负责 COPY，彻底不在 QEMU 下跑 vite/esbuild：

```bash
# 1) 宿主机原生产出 dist（必须与 Dockerfile 的 Vite 变量一致）
(cd apps/admin-web && VITE_BASE_PATH=/admin/ VITE_ADMIN_API_BASE_URL=/admin-api pnpm run build)
(cd apps/user-web  && VITE_ADMIN_WEB_URL=/admin/ pnpm run build)

# 2) 跨架构构建时显式开启；.dockerignore 已放开 dist/ 让产物进入 context
MOGO_PREBUILT_DIST=true MOGO_VERSION=latest MOGO_PLATFORM=linux/amd64 \
  ./mogo build admin-web user-web
```

- `apps/admin-web/Dockerfile`、`apps/user-web/Dockerfile.prod` 的 build 阶段：开启时校验 `dist/index.html` 存在并直接使用；关闭时先 `rm -rf dist` 再照常 `pnpm run build`，所以本地残留 dist 不会影响常规构建。
- `docker-compose.build.yml` 把 `MOGO_PREBUILT_DIST` 透传给两个前端服务，默认 `false`（本地 arm64 dev 行为完全不变）。
- 宿主机需要 pnpm 12.14.0 与已安装的 `node_modules`；Vite 变量漏设会导致产物里的 API base 路径错误，务必按上面命令注入。

## 数据盘点（2026-11-17 实测）

`base-images/` 整目录被 `.gitignore` 排除（`/base-images/`），是宿主机本地数据，不随仓库分发；新机器需按本文脚本重新 fetch/save，或从既有宿主机整体拷贝。

| 类别 | 体量 | manifest / 内容要点 |
|---|---|---|
| `images/` | 1.8G | arm64 7 tar / amd64 6 tar；manifest 仅 3 个构建基座（2026-11-17 再生成） |
| `apt/` | 796M | chat-api 124 deb（≈123MiB/arch，浏览器/字体依赖）；document-parser 205(arm64)/202(amd64) deb（≈267–275MiB，LibreOffice/字体）；dsh-runtime-host 7 deb（≈28MiB，ca-certificates+gosu）；各含 `Packages` 索引、mirror 与 `dockerfile_sha256` |
| `pip-wheels/` | 1.7G | 三服务均 python 3.13（cp313）：document-parser arm64 205 件/608.4MiB、amd64 212 件/710.6MiB（torch 2.14.1+cpu）；chat-api 149 件/159.6+164.4MiB；admin-api 73 件/42.1+41.1MiB；源=清华 PyPI + 上交 pytorch-cpu；manifest 记 `requirements_sha256` |
| `playwright/` | 1.8G | 1.56.0；双架构 chromium-1194 / chromium_headless_shell-1194 / ffmpeg-1011 |
| `docling-models/` | 1.0G | 不分架构；`packed_inventory=56` 件 / 559,536,765 字节；含 models/、RapidOcr/、docling-project--docling-models/、docling-project--docling-layout-heron/ |
| `pnpm-store/` | 5.1G | 12.14.0；store_files=61101；双架构原生 CLI；另含 store-prev 备份 |
| `ca/` | 4K | proxy-root.crt |

构建上下文 bundle 包（`pack` 产物，gitignore，Dockerfile bind mount 引用）当前 **11 个**：

```
services/admin-api/pip-wheels-bundle.tar.gz                   82M
services/chat-api/apt-packages-bundle.tar.gz                  220M
services/chat-api/pip-wheels-bundle.tar.gz                    319M
services/chat-api/playwright-browsers-bundle.tar.gz           622M
services/chat-api/dsh/runtime-host/apt-packages-bundle.tar.gz  44M
services/chat-api/dsh/runtime-host/pnpm-store-bundle.tar.gz   769M
services/document-parser/apt-packages-bundle.tar.gz           506M
services/document-parser/pip-wheels-bundle.tar.gz             1.3G
services/document-parser/docling-models-bundle.tar.gz         496M
apps/admin-web/pnpm-store-bundle.tar.gz                       769M
apps/user-web/pnpm-store-bundle.tar.gz                        769M
```

## 已踩坑（务必注意）

1. **apt 镜像必须用 HTTP，不是 HTTPS**：fetch 容器是 `node:24-bookworm-slim` 等 slim 镜像，**没有 `ca-certificates`**，HTTPS 校验失败 → apt 把 `InRelease` 标 `Ign`（忽略）→ 索引拿不到 → 离线安装报 `Unable to locate package` / `Package … has no installation candidate`。脚本默认 `MOGO_APT_MIRROR` 是 HTTP（清华源），**不要覆盖成 HTTPS**。

2. **arm64 基础镜像要先 `docker load`**：daemon 无法从 docker.io 拉取缺失架构镜像。arm64 构建前务必先 `docker load -i base-images/images/arm64/<img>.tar`，否则 fetch 容器起不来、构建退化为 amd64 或直接失败。

3. **dsh-runtime-host 的 arm64 apt bundle 曾不完整**：原 bundle 缺 `ca-certificates`/`gosu` 的有效索引条目，离线安装失败。已用 `ARCH_LIST=arm64 scripts/apt_packages_bundle.sh save dsh-runtime-host`（HTTP 镜像）重新生成，得到完整 7 个 `.deb` + 索引并重打包。

4. **`.env` 的 `MOGO_PLATFORM` 必须是 `linux/arm64`**：原 `.env` 残留 `linux/amd64`，会让带 `platform:` 字段的服务（`dsh-runtime-host`，来自 `x-dsh-runtime-host-template`）被强制 amd64 仿真。在 Apple Silicon 上做 dev 应设为 `linux/arm64`。

5. **gateway / admin-web / user-web 的 `platform:` 字段已补到 `docker-compose.yml`**：此前这三个服务没有 `platform:` 字段，会按 daemon 默认架构构建（曾被当成 amd64），必须用临时 override 才能强制 arm64。现已为它们加上 `platform: ${MOGO_PLATFORM:-}`（与 `dsh-runtime-host` 模板一致），由 `deploy/cli/env-profiles.sh` 按 profile 推导：dev/test → `linux/arm64`，prod → `linux/amd64`。**因此不再需要 `/tmp/platform-override.yml`，未来 `build` 会确定性地走正确架构。**

   > 注：`.env` 里**不要**再硬编码 `MOGO_PLATFORM=linux/amd64`——它会作为"显式值"原样覆盖 profile 推导（见 `mogo_profile_configure_platform`）。dev 开发机直接让它从 profile 推导（或显式写 `linux/arm64`）即可。

6. **基础镜像 tar 必须是「干净名」**：`base-images/images/<arch>/*.tar` 导出时镜像内的 `repo:tag` 必须是规范干净名（如 `nginx:1.31.5-alpine3.24-slim`），不能是镜像站别名（如 `docker.m.daocloud.io/library/nginx`）。否则 `docker load` 不会覆盖干净名标签，导致离线构建/切换时架构对不上。`nginx` 的 amd64 tar 早期曾带镜像站别名，已重新 `save` 为干净名修正；若其他 tar 也出现非干净名，先 `docker tag` 改成干净名再 `save` 覆盖即可。基础镜像干净名在 arm64(dev) 与 amd64(推远端) 之间的切换见文末脚本。

## 基础镜像干净名：arm64(dev) ↔ amd64(推离线远端) 一键切换

同一个 `repo:tag` 在同一 docker daemon 里不能同时是 arm64 又是 amd64。本地 dev 全 arm64 原生，而 `deploy/production/deploy-remote-push.sh` 要求 `BASE_IMAGES`（alpine:3.21 / nginx:1.31.5-alpine3.24-slim / redis:7.4.2-alpine / semitechnologies/weaviate:1.25.7）是 amd64 才能推送离线 amd64 远端（其第 328–334 行有架构安全网，非 amd64 会被拦截）。

为免去手工 retag，提供一键脚本：

```bash
deploy/production/switch-base-image-arch.sh amd64   # 干净名切到 amd64（推远端前执行）
deploy/production/switch-base-image-arch.sh arm64   # 恢复 arm64（本地 dev 原生运行）
deploy/production/switch-base-image-arch.sh status  # 查看 4 个干净名当前架构
```

- **amd64 来源**：优先用离线 bundle 刻意保留的 `mogo-staging/<suffix>:amd64` 标签直接 `tag`；nginx 没有该 staging 标签，故从其 `base-images/images/amd64/nginx_*.tar`（已修正为干净名）`load` 后 retag。
- **arm64 来源**：统一从 `base-images/images/arm64/*.tar` `load`（arm64 无 staging 标签）。
- 脚本只改 `repo:tag` 指向的镜像 ID，被运行中容器引用的原镜像层不受影响，**对运行中的 dev 栈安全**；但切到 amd64 后请勿执行 `mogo up --build`（否则 dev 会构建出 amd64 应用），应直接跑 `deploy-remote-push.sh`。
- 切换产生的冗余镜像站别名会被脚本自动清理，`mogo-staging/*:amd64` bundle 标签始终保留（给 CI/远端用）。

## 在当前 Apple Silicon 机器上把业务镜像重建为 arm64 的步骤

（gateway / admin-web / user-web / dsh-runtime-host 原本是 amd64）：

```bash
# 1) 加载 arm64 基础镜像
docker load -i base-images/images/arm64/node_24-bookworm-slim.tar
docker load -i base-images/images/arm64/nginx_1.31.5-alpine3.24-slim.tar
docker load -i base-images/images/arm64/python_3.13-slim-bookworm.tar   # 仅在未缓存时

# 2) 重建 arm64 apt bundle（dsh-runtime-host）
ARCH_LIST=arm64 scripts/apt_packages_bundle.sh save dsh-runtime-host

# 3) 离线构建（走 bundle）。platform 已由 docker-compose.yml 的
#    `platform: ${MOGO_PLATFORM:-}` 按 profile 推导，无需临时 override。
docker compose -f docker-compose.yml -f docker-compose.build.yml \
  build gateway admin-web user-web dsh-runtime-host

# 4) 重启 dev 栈（--no-build 复用镜像；镜像 digest 变化会自动重建对应容器）
#    ./mogo CLI 会自动把 MOGO_VERSION 注入为 git HEAD 短哈希，不用显式传；
#    .env 里的 MOGO_VERSION 不参与 CLI 路径（见 dev-build-guide.md §10 FAQ）。
#    context 默认 kiri（无需显式传）；上一步 build 也要用同一个 context。
./mogo --profile dev up --no-build
```

> 注：依赖镜像 `weaviate` / `redis`（非项目构建）同样用 `base-images/images/arm64/` 下的 tar `docker load` 后重启即可切到 arm64；`mongo` 本地已是 arm64。
