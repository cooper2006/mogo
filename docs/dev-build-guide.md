# 本地开发环境：离线加速构建与重启服务

> **状态**：现行指南（本地开发栈 = **Kiri** 上的 Docker Compose）。
> **引擎**：本地 Docker 引擎为 **Kiri**（完全开源；2026-11-23 已从闭源的 OrbStack 全量迁回，
> 容器 / 卷 / 镜像均已迁移）。`deploy/production/` 下三个脚本的默认 context 亦是 `kiri`，
> 日常**无需传任何 context 参数**。
> **镜像仓库**：镜像统一用本地 Harbor `127.0.0.1:8080/movo`（见 §1.2）。
> **版本基线**：`./mogo` CLI 自动取 `git rev-parse --short HEAD` 作为 tag，**不必显式传 `MOGO_VERSION`**（§7 / §10）。
> **相关**：离线 bundle 体系见 [`docs/offline-bundle-system.md`](offline-bundle-system.md)；
> 构建/发布一页版要诀见 [`docs/runbooks/build-release-cheatsheet.md`](runbooks/build-release-cheatsheet.md)。

本文档覆盖「离线 bundle → 加载基础镜像 → 启动 / 离线构建 → 健康确认 → 排障」的完整流程，
面向内网 / 离线环境下跑 mogo 自托管开发环境的工程师。

**2026-11-20 实测基线**（arm64；2026-11-23 迁回 Kiri 后口径不变）：

| 场景 | 结果 |
|---|---|
| `./mogo up`（不构建） | 13 个容器 healthy，`http://localhost:3000/admin/setup` 200 |
| 单服务重复构建（bundle 与代码均未变） | **1~3 秒**（层缓存全命中） |
| 单服务冷构建（改了代码或 bundle） | 1~17 分钟（见 §7.2 分服务表），四类 bundle 全命中、零联网回退 |

---

## 1. 环境与约定

### 1.1 Context 与平台

| 项 | 值 | 说明 |
|---|---|---|
| Docker context | `kiri`（全局默认已切到 kiri） | 三个脚本默认值均为 `kiri`；要换引擎再传 `LOCAL_CONTEXT` / `MOGO_DOCKER_CONTEXT` |
| 宿主架构 | arm64（Apple Silicon） | 本地开发 / 演练一律 `linux/arm64` |
| 发布架构 | `linux/amd64` | **仅**给离线远端服务器构建时使用（`MOGO_PLATFORM=linux/amd64`） |

> ⚠️ compose v5.5.0 起**不再接受** `DOCKER_DEFAULT_PLATFORM`，也不支持 `compose build --platform`；
> 架构只能靠服务级 `MOGO_PLATFORM` 插值（`docker-compose.yml` 的 `platform: ${MOGO_PLATFORM:-}`）。

### 1.2 镜像命名（本地 Harbor）

```env
MOGO_IMAGE_REGISTRY=127.0.0.1:8080/movo
```

| 用途 | tag 口径 |
|---|---|
| 本地开发 / 演练 | 版本化：`:999527c2` 这类 commit tag（由 CLI 从 git HEAD 注入） |
| 发布 / 远端 | `:latest` = 发布版 **amd64**；同一 repo 的 `:latest` 不要混架构 |

Harbor 自检与恢复：

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/v2/   # 401 = 正常（需鉴权）
cd ~/harbor && docker compose up -d                                  # nginx 退出 / jobservice 循环时
```

### 1.3 服务与镜像

| 类别 | 服务 | 镜像（`${MOGO_IMAGE_REGISTRY}/...`） | 端口 |
|---|---|---|---|
| API | `admin-api` | `admin-api:<tag>` | 内部 |
| API | `chat-api` | `chat-api:<tag>` | 内部 |
| API | `document-api` / `document-worker` | `document-parser:<tag>`（同镜像不同 CMD） | 内部 |
| Runtime | `dsh-runtime-host` | `dsh-runtime-host:<tag>` | 内部 |
| Web | `admin-web` / `user-web` | `admin-web:<tag>` / `user-web:<tag>` | 内部 |
| Gateway | `gateway` | `gateway:<tag>` | `localhost:3000` / `8443` |
| Sandbox | `sandbox-manager` / `sandbox-egress` / `sandbox-script` | 各自镜像 | 内部（manager 暴露 8300） |
| DB (dev) | `mongo` | `mongo:8.3.13` | 栈内（仅 dev profile） |
| DB (test/prod) | 外部 PanWeiDB | 无栈内容器 | 外部 |
| Cache | `redis` | `redis:7.4.2-alpine` | 栈内 |
| Vector | `weaviate` | `semitechnologies/weaviate:1.25.7` | 栈内 |

共 **10 个应用镜像** = 7 核心 + sandbox 三件套。缺 sandbox 三件套会导致：远端 / 本地
`up` 报缺镜像、「离线包管理」页读不到源（`sandbox-manager` 未起）、审批中心连带超时。

### 1.4 镜像体积（2026-11-20 实测，arm64）

| 镜像 | 大小 | 主要构成 |
|---|---|---|
| `chat-api` | 4.19 GB | playwright 浏览器 ~622 MB + pip wheels ~319 MB + apt 系统库 |
| `document-parser` | 5.06 GB | torch + docling 模型 ~1.0 GB + pip ~858 MB + apt ~506 MB |
| `dsh-runtime-host` | 1.39 GB | node + pnpm store |
| `admin-api` | 449 MB | python + pip wheels |
| `sandbox-script` | 422 MB | 准备容器基础镜像（pip/npm/apt 工具链） |
| `sandbox-manager` | 243 MB | |
| `sandbox-egress` | 207 MB | |
| `admin-web` / `user-web` | 45 / 46 MB | 静态产物 + nginx |
| `gateway` | 29 MB | nginx 配置 |

---

## 2. Profile 体系

`deploy/cli/env-profiles.sh` 维护三套 profile，由 `./mogo --profile <name>` 或
`MOGO_DATA_BACKEND` / `MOGO_USE_EXTERNAL_DB` 推断。

| Profile | 平台 | 数据后端 | 数据库容器 | 用途 |
|---|---|---|---|---|
| `dev` | `linux/arm64` | `mongo` | 栈内 mongo | 纯本地开发（无需外部依赖） |
| `test` | `linux/arm64` | `panweidb`（**栈外**） | 不启 | 本地演练；强制 `MOGO_USE_EXTERNAL_DB=1` |
| `prod` | `linux/amd64` | `panweidb`（栈外） | 不启 | 离线远端生产 |

推断优先级（无 `--profile`）：`MOGO_USE_EXTERNAL_DB=1` → prod；`MOGO_DATA_BACKEND=panweidb` → test；其余 → dev。

当前 `.env`（2026-11-20）：

```env
MOGO_PROFILE=test
MOGO_DATA_BACKEND=panweidb
MOGO_PLATFORM=linux/arm64
MOGO_IMAGE_REGISTRY=127.0.0.1:8080/movo
MOGO_VERSION=latest          # 仅「绕过 CLI 直接用 docker compose」时生效，见 §10
```

**常见坑**：`.env` 若被写成 `MOGO_USE_EXTERNAL_DB=1` + `panweidb`，profile 被推断成 prod
→ 连外部 PanWeiDB（本机无实例）→ 界面表现为「数据全没了」。跑纯本地栈时用
`./mogo --profile dev up`。另：`MOGO_MONGODB_URI` 要写服务名 `mongodb://mongo:27017`，
不要用 `host.docker.internal`。

---

## 3. 前置检查清单

```bash
cd /Users/cooper/Github/mogo

# 1) context 与引擎（默认已是 kiri，无需传参）
docker context show                       # → kiri
docker info --format '{{.ServerVersion}} {{.Architecture}}'   # → ... arm64

# 2) 版本基线：CLI 自动注入 git HEAD，无需显式带 MOGO_VERSION
git rev-parse --short HEAD
docker images --format '{{.Repository}}:{{.Tag}}' | grep 'movo/admin-api' | head
#   → 应能看到与上面同 tag 的镜像；不一致就先 ./mogo up --build

# 3) 离线 bundle 就绪
ls base-images/images/arm64/*.tar | wc -l  # 期望 7
du -sh base-images                        # 约 19 GB（含 pnpm store 6.4G / playwright 1.8G）

# 4) 端口空闲
lsof -nP -iTCP:3000 -iTCP:8443 -sTCP:LISTEN || echo "端口空闲"
```

---

## 4. 离线 bundle 体系

完整说明（目录、生成脚本、已踩坑、arm64↔amd64 切换）见
[`docs/offline-bundle-system.md`](offline-bundle-system.md)。此处只列本地侧要点。

```
base-images/
├── images/{arm64,amd64}/*.tar       # 基础镜像（干净名）
├── apt/<service>/<arch>/            # .deb + Packages 索引
├── pip-wheels/<service>/<arch>/     # pip wheel 缓存
├── playwright/browsers/<arch>/      # playwright 浏览器
├── docling-models/                  # docling 模型（不分架构）
├── pnpm-store/                      # pnpm store + 各架构原生 CLI
└── ca/proxy-root.crt                # 代理根 CA
```

服务层 bundle（宿主机工作区文件，Dockerfile 直接引用，**不入库**）：

```
services/admin-api/pip-wheels-bundle.tar.gz
services/chat-api/{apt-packages,pip-wheels,playwright-browsers}-bundle.tar.gz
services/chat-api/dsh/runtime-host/{apt-packages,pnpm-store}-bundle.tar.gz
services/document-parser/{apt-packages,pip-wheels,docling-models}-bundle.tar.gz
apps/admin-web/pnpm-store-bundle.tar.gz
apps/user-web/pnpm-store-bundle.tar.gz
```

缺失时重新生成：

```bash
scripts/apt_packages_bundle.sh save && scripts/apt_packages_bundle.sh pack
scripts/pip_wheels_bundle.sh save && scripts/pip_wheels_bundle.sh pack
scripts/playwright_browsers_bundle.sh save
scripts/docling_models_bundle.sh save
scripts/pnpm_store_bundle.sh save && scripts/pnpm_store_bundle.sh pack
```

### 4.1 必须走「前置解包阶段」（2026-11-20 定型）

每个用到 bundle 的 Dockerfile 顶部有：

```dockerfile
FROM ${BASE_IMAGE} AS offline-bundles
COPY apt-packages-bundle.tar.gz pip-wheels-bundle.tar.gz /tmp/bundles/
RUN set -eux; \
    mkdir -p /out/apt /out/pip; \
    tar -xzf /tmp/bundles/apt-packages-bundle.tar.gz -C /out/apt 2>/dev/null || true; \
    ...; rm -rf /tmp/bundles
```

主阶段用 `--mount=type=bind,from=offline-bundles,source=/out/apt,target=/tmp/apt-offline` 只读挂载。

> **覆盖范围**：6 个 Dockerfile（chat-api / admin-api / document-parser / dsh-runtime-host /
> admin-web / **user-web 的 `Dockerfile.prod`**）已全部改造，对应全部 10 个应用镜像。
> 逐文件对应表见 [`docs/offline-bundle-system.md`](offline-bundle-system.md)「为什么解包要单独一个阶段」。
> 注意 `apps/user-web/Dockerfile`（无 `.prod`）是仅 dev 的 `vite dev` 镜像、用 `npm install`，
> 不是 compose 构建入口。

> **不要改回** `--mount=type=bind,source=*bundle.tar.gz`：那会让所在 RUN 每次构建都
> cache miss，重复构建从 1~3 秒退化到 3~17 分钟。守卫测试：
> `deploy/tests/test_offline_bundle_cache.py`。
>
> 两个配套约束：挂载是**只读**的，RUN 里不能 `rm` 解包目录（会 exit 1）；占位 bundle
> 靠 `tar ... || true` + 「目录存在」判断回退联网。

---

## 5. 加载基础镜像到本地 daemon

```bash
for tar in base-images/images/arm64/*.tar; do
  echo ">>> docker load -i $tar"
  docker load -i "$tar"
done
```

`MOGO_BASE_IMAGE_POLICY=local` 会校验构建所需的 3 个基础镜像（由 `deploy/cli/base-images.sh`
从各 Dockerfile 的 `FROM` / `ARG` 解析）：

```
python:3.13-slim-bookworm
node:24-bookworm-slim
nginx:1.31.5-alpine3.24-slim
```

运行栈另需 `mongo:8.3.13`、`redis:7.4.2-alpine`、`semitechnologies/weaviate:1.25.7`、`alpine:3.21`。

验证架构必须是 arm64：

```bash
docker image inspect --format '{{index .RepoTags 0}} {{.Architecture}}' \
  python:3.13-slim-bookworm node:24-bookworm-slim nginx:1.31.5-alpine3.24-slim
```

> 若 `.env` 出现 `MOGO_PLATFORM=linux/amd64`，带 `platform:` 的服务会走 amd64 仿真，
> 本地开发应保持 `linux/arm64`。

---

## 6. 启动服务（不构建）

```bash
cd /Users/cooper/Github/mogo
MOGO_BASE_IMAGE_POLICY=local ./mogo up
```

参数说明：

1. **不用传 context** —— 默认 `kiri`；要指向别的引擎才传 `LOCAL_CONTEXT` / `MOGO_DOCKER_CONTEXT`。
2. `MOGO_BASE_IMAGE_POLICY=local` —— **推荐**。禁用联网拉基础镜像，缺任一个会在创建容器**之前**
   失败并报出镜像名。不设则用默认 `reuse`：本地有就复用，缺了会尝试联网，国内网络下容易挂住。
3. **`MOGO_VERSION` 不用传** —— CLI 先 `export MOGO_VERSION="${MOGO_VERSION:-$(git rev-parse --short HEAD)}"`，
   之后 `mogo_configure_images` 的 `${MOGO_VERSION:-$(dotenv_value MOGO_VERSION)}` 短路，**不读 `.env`**。

启动后确认：

```bash
docker ps --format '{{.Names}}\t{{.Status}}'
curl -sS -o /dev/null -w '%{http_code}\n' --max-time 10 http://localhost:3000/admin/setup   # 200
```

`bootstrap` 容器跑完 `Exited(0)` 属正常；它用 `if [ ! -s runtime.env ]` 保护，
**不会覆盖**已有的 `deployment-secrets/runtime.env`。

---

## 7. 离线构建（`--build`）

### 7.1 全量构建

```bash
cd /Users/cooper/Github/mogo
set -o pipefail
MOGO_BASE_IMAGE_POLICY=local \
APT_OFFLINE_INSTALL=true PIP_OFFLINE_INSTALL=true PNPM_OFFLINE_INSTALL=true \
  ./mogo up --build 2>&1 | tee /tmp/mogo-up-build.log
# 要固定 tag 时才加 MOGO_VERSION=<tag>；日常由 CLI 注入 git HEAD
```

只重建镜像不启动：`./mogo build`（会自动带上 sandbox 两个 profile，产出全部 10 个镜像）。

> **务必保留 `set -o pipefail`**：否则管道退出码被 `tee` / `tail` 掩盖，构建失败也返回 0。

### 7.2 分服务耗时（2026-11-20 实测，arm64）

| 服务 | 冷构建（代码/bundle 有变） | 重复构建（无变化） |
|---|---|---|
| `chat-api` | 11m17s（apt 134s + pip 172s + playwright 100s） | 1.2s |
| `document-parser` | 17m23s | 2s |
| `dsh-runtime-host` | 16m | 3s |
| `admin-web` | 12m21s | 1s |
| `admin-api` | 2m40s | 1s |
| `sandbox-manager` | ~1m | <1s |
| `user-web` | ~8m（改造前）/ 1m13s（改造后首发） | 0.5s |

**为什么冷构建要十几分钟**：pip 装 ~200 个 wheel、apt 装 124 个 deb（含 debconf）、
playwright 解包 622 MB 并做真实启动校验 —— 这些都是真实工作量，离线只消除了**下载**时间。
`user-web` / `admin-web` 两个前端都走 pnpm + `pnpm-store-bundle.tar.gz`（compose 用的是
`apps/user-web/Dockerfile.prod`；同目录下的 `Dockerfile` 是仅用于 `vite dev` 的开发镜像，不参与构建）。

**判断离线是否生效**（看构建日志，不是看回显的脚本文本）：

| 环节 | 生效标志 |
|---|---|
| apt | `Installing apt packages offline for arm64 (124 deb files)` |
| pip | `--no-index --find-links=/tmp/pip-wheels/arm64` |
| pnpm | `Using offline pnpm store from bundle (arm64)` + `reused N, downloaded 0` |
| playwright | `Installing playwright browsers for arm64 from the offline bundle` |

> buildkit 会回显整段 RUN 脚本，里面含 `falling back to the network` 字样 —— 那是**脚本文本**，
> 不是执行结果，别据此误判。

### 7.3 构建缓存与回滚

- 每层都按内容寻址缓存；代码层变化只重跑 `COPY app` 之后的几步，所以**改代码后的构建通常只有几十秒**。
- 排查构建慢：`docker buildx history ls`（看 `Duration` / `cached%`）→
  `docker buildx history logs <id>`。
- 增量构建成功后 CLI 会执行 `prune_previous_release_images` + `prune_dangling_images`，
  **会连同额外 tag 一起清掉旧镜像**。要留回滚锚点，构建前先导出：
  `docker save ${MOGO_IMAGE_REGISTRY}/<svc>:<旧tag> -o /tmp/<svc>-<旧tag>.tar`。
- 只想重建单个服务可用 `docker compose build <svc>`，但它绕过 CLI 的基础镜像预解析、
  自动 prune 与健康检查，不作为常规路径。

### 7.4 标准更新流程（.env / 运行栈 / HEAD 三者一致）

提交代码后 HEAD 变化，CLI 派生的镜像 tag（`git rev-parse --short HEAD`）随之变化。
日常更新按四步走，两种等价写法：

```bash
# 方案 A（推荐）：sync 放 up 之后 —— 此时运行栈已在新 tag，--from-running 把 .env 对齐到新 tag
git pull && ./mogo build && ./mogo up && make env-sync-tag

# 方案 B：sync 放 up 之前 —— 用脚本默认模式（对齐 git HEAD 短哈希，而非运行栈）
git pull && ./mogo build && bash scripts/sync_env_image_tags.sh && ./mogo up
```

- 热缓存下 `./mogo build` 每服务约 1–3 s；冷缓存全量约 9 分钟（2026-11-23 Kiri 实测 8m58s），属正常。
- **`make env-sync-tag` 不能放在 `./mogo up` 之前**：它执行 `--from-running`，对齐的是**运行栈** tag；
  up 之前运行栈还是旧 tag，会把旧 tag 写回 `.env`，up 后 `.env` 落后一个提交
  （2026-11-20 实测出现过的「.env 与运行栈不一致」脏状态，见 §9.1）。
- 验证：`up` 后跑 `make check-sandbox-images`——Kiri 下 `./mogo up` 有已知怪癖：
  `sandbox-manager` / `sandbox-egress` 可能残留旧 tag（2026-11-23 两次复现）；
  失败即 `./mogo up --force-recreate sandbox-manager sandbox-egress` 归位，再复跑一次机检。
- 验证（可选）：`bash scripts/sync_env_image_tags.sh --check` rc=0 即 `.env` 与运行栈一致。
---

## 8. 旧镜像清理

```bash
# 本地：只清 10 个应用仓库里 tag ≠ 当前版本的镜像（基础镜像绝不动）
bash deploy/production/prune-old-app-images.sh --local --dry-run   # 先看清单
bash deploy/production/prune-old-app-images.sh --local

# 远端
bash deploy/production/prune-old-app-images.sh --dry-run
bash deploy/production/prune-old-app-images.sh
```

保留 tag 由 `MOGO_VERSION` 决定（默认 `latest`）。被运行中容器引用的镜像会**跳过并告警**。

---

## 9. 故障排查

**9.1 `manifest unknown` / 本地找不到业务镜像**
tag 与本地实际镜像不一致。最常见是新提交后还没重建（CLI 已把 tag 切到新 HEAD），
或**绕过 CLI 直接用 `docker compose`**（此时读 `.env` 的 `MOGO_VERSION=latest`）。

```bash
git rev-parse --short HEAD                                    # 期望的 tag
docker images --format '{{.Repository}}:{{.Tag}}' | grep 'movo/admin-api'
./mogo up --build                                             # 重建当前 HEAD
MOGO_VERSION=<已有 tag> ./mogo up                              # 或复用现有 tag
```

**9.2 `base_image_missing: python:3.13-slim-bookworm`**
`MOGO_BASE_IMAGE_POLICY=local` 下基础镜像不在本地 daemon：

```bash
docker load -i base-images/images/arm64/python_3.13-slim-bookworm.tar
```

**9.3 端口 3000 / 8443 被占用**

```bash
lsof -nP -iTCP:3000 -iTCP:8443 -sTCP:LISTEN
for n in $(docker ps --filter 'label=com.docker.compose.project=mogo' --format '{{.Names}}'); do
  docker stop --timeout 20 "$n"
done
```

**9.4 构建极慢（几分钟到十几分钟）**
按 §7.3 看 `cached%`。若几乎全 miss，检查是否有人把 bundle 改回了主阶段 bind 挂载
（§4.1 的禁忌），或 bundle 内容变了（改回 bundle 后首次构建必然重跑）。

**9.5 BuildKit 仍尝试联网拉基础镜像**
见 [`docs/offline-bundle-system.md`](offline-bundle-system.md) 的「已踩坑」：基础镜像必须先
`docker load`、tar 必须是规范干净名（`python:3.13-slim-bookworm` 这种），旧别名要 `docker tag` 成干净名。

**9.6 `MOGO_DATA_BACKEND=panweidb` 提示镜像缺失**
test/prod profile 用栈外 PanWeiDB，栈内不需要该镜像；本机想跑纯本地栈用
`./mogo --profile dev up`（栈内 mongo）。

**9.7 `.env` 被部署脚本改成 prod 值**
`deploy/production/deploy-remote-push.sh` 会写 `MOGO_PROFILE=prod`、`MOGO_PLATFORM=linux/amd64`、
`MOGO_PULL_POLICY=never` 且**不自动还原**。恢复：

```bash
sed -i.bak -e 's/^MOGO_PROFILE=prod/MOGO_PROFILE=test/' \
  -e 's|^MOGO_PLATFORM=linux/amd64|MOGO_PLATFORM=linux/arm64|' \
  -e '/^MOGO_PULL_POLICY=never$/d' .env && rm -f .env.bak
docker context use default
```

**9.8 推拉镜像报 `connection refused`**
本地 Harbor 挂了（`nginx` 退出 / `jobservice` 重启循环）：`cd ~/harbor && docker compose up -d`，
`curl http://127.0.0.1:8080/v2/` 返回 401 即恢复。

---

## 10. FAQ

**Q：每次 `./mogo up` 都要带 `MOGO_VERSION="$(git rev-parse --short HEAD)"` 吗？**
A：**不用**。CLI 的 `mogo_default_version()` 就是 `git rev-parse --short HEAD`，
`command_up()` / `command_build()` 都会先 export；之后 `mogo_configure_images` 的
`${MOGO_VERSION:-$(dotenv_value MOGO_VERSION)}` 因变量非空而短路，**不读 `.env`**。
显式传 `MOGO_VERSION` 优先级最高，用于固定发布 tag 或复现某个 ref。

> ⚠️ **提交代码后 HEAD 会变**：裸 `./mogo up`（不带 `--build`）会找**新 HEAD** 的 tag，
> 而本地只有旧 tag → 报「找不到业务镜像」。这是设计使然：要么 `--build` 重建，
> 要么显式 `MOGO_VERSION=<已有 tag>` 复用现有镜像。

**Q：构建完 `.env` 里的 `MOGO_*_IMAGE` tag 就过期了，要手工改吗？**
A：不用手工。CLI 走的是 `git HEAD` 派生的 tag，**根本不读 `.env`**；`.env` 只影响
「直接 `docker compose`」和 drift 比对。要对齐时跑：

```bash
scripts/sync_env_image_tags.sh --from-running   # 或 make env-sync-tag（须在 ./mogo up 之后）
scripts/sync_env_image_tags.sh                 # 默认：对齐 git HEAD 短哈希（up 前用这个）
scripts/sync_env_image_tags.sh --check          # 只检查
```

> ⚠️ `--from-running` 对齐的是**运行栈**的 tag：`./mogo up` 之前跑会把旧 tag 写回 `.env`，
> 导致 up 后 `.env` 落后一个提交。标准流程：`git pull → ./mogo build → ./mogo up → make env-sync-tag`，
> 或 up 前用不带参数的默认模式（git HEAD），详见 §7.4。

**Q：`.env` 里的 `MOGO_VERSION=latest` 要跟每次提交同步吗？**
A：不用。它只在「绕过 CLI 直接 `docker compose`」时生效；走 CLI 时会被导出的 git HEAD 覆盖。

**Q：离线 bundle 要迁到哪个 context？**
A：不用迁。`base-images/` 与服务目录下的 `*-bundle.tar.gz` 都是**宿主机工作区文件**，
各 context 通过 CLI 读同一份；只有镜像需要 `docker load` 进目标 daemon。

**Q：本地镜像为什么要推 Harbor？**
A：统一命名与来源 —— 本地栈、远端发布都对应 `127.0.0.1:8080/movo/<svc>:<tag>`，
`docker images` 里不再出现永远拉不到的 `ghcr.io/mogoai/*`。命名口径与发布流程见
[`docs/runbooks/build-release-cheatsheet.md`](runbooks/build-release-cheatsheet.md)。

**Q：`./mogo build` 会不会漏建 sandbox 三件套？**
A：不会（2026-11-20 起 CLI 自动追加 `sandbox` / `sandbox-image` profile）。若手工
`docker compose build`，需自己带这两个 profile，否则会跳过 `sandbox-egress` / `sandbox-script`。

---

## 11. 附录：CLI 速查

```bash
./mogo up                          # 启动（不构建）
./mogo up --build                  # 离线构建 + 启动（§7）
./mogo build                       # 只构建镜像（10 个，含 sandbox）
./mogo --profile dev up            # 纯本地栈（栈内 mongo）
./mogo restart
./mogo logs admin-api -f
./mogo verify                      # 运行镜像与发布记录一致性校验
./mogo --help | head -30

docker ps --format '{{.Names}}\t{{.Image}}\t{{.Status}}'
docker images --format '{{.Repository}}:{{.Tag}}\t{{.Size}}' | grep movo/
docker volume ls --format '{{.Name}}' | grep '^mogo_'
```

---

## 12. 相关文档

| 文档 | 说明 |
|---|---|
| [`docs/offline-bundle-system.md`](offline-bundle-system.md) | 离线 bundle 体系：目录结构、生成脚本、已踩坑、arm64↔amd64 切换 |
| [`docs/runbooks/build-release-cheatsheet.md`](runbooks/build-release-cheatsheet.md) | 构建/发布一页版要诀（三条不变式 + 标准动作 + 排障速查） |
| [`deploy/production/REMOTE-PUSH-DEPLOY.md`](../deploy/production/REMOTE-PUSH-DEPLOY.md) | 离线远端（amd64）推送部署全流程 |
| [`docs/environments.md`](environments.md) | dev / test / prod 三环境变量与 profile 对照 |

*最后更新：2026-11-23（本地引擎从 OrbStack 迁回 Kiri —— Kiri 完全开源；三个脚本默认 context 回到 `kiri`。
2026-11-20 的 Harbor 命名、离线 bundle 前置解包、实测耗时与排障口径保留）*
