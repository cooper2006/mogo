# mogo 生产环境部署：本机构建 → 远端推送（离线远端 / docker context 路线）

> 本手册固化「生产环境（离线远端服务器）镜像生成、推送、启动」的完整流程，
> 下次执行直接照本手册跑，无需重新摸索。
>
> ⚠️ **与 `README.md`（Portainer Stack 离线 tar 路线）是两套独立流程**，不要混用。
> 本路线适用：镜像在**本地 Kiri（kiri context）已构建好**，通过 **docker context over SSH**
> 把镜像直接 push 到离线远端并 `up -d`。无需走 `prepare-release.sh` 打包 tar，
> 也无需 Portainer。

---

## 0. 拓扑与适用场景

```
┌────────────────────┐         docker context over SSH        ┌───────────────────────────┐
│  本地 Mac (Kiri)     │  save | load  (镜像流)  +  scp 配置     │  生产远端 172.17.5.96:22    │
│  arm64 宿主          │ ─────────────────────────────────────▶ │  amd64 / Docker 26.1.3     │
│  构建源 = amd64 镜像 │                                         │  离线（无外网出口）          │
└────────────────────┘                                         └───────────────────────────┘
                                                                       │
                                                          ┌────────────┴────────────┐
                                                          │ 栈内：redis / weaviate   │
                                                          │      + sandbox 三件套    │
                                                          │ 外部：PanWeiDB           │
                                                          │   172.17.5.145:17700    │
                                                          │   (mogo / public)        │
                                                          └─────────────────────────┘
```

**何时用本路线**：远端是离线 amd64 Linux 服务器，镜像已（或将在）本地 Mac 上以
amd64 构建完成，希望一条命令把镜像推上去并拉起服务。

**不适用**：需要 Portainer 统一管理、或希望运维用 tar 包手动导入的场景 —— 那种走 `README.md`。

---

## 1. 关键连接信息（速查表）

> 凭据**不在此重复明文**。SSH 密码在 `deploy/production/remote.env`（已 `chmod 600`），
> PanWeiDB 密码在仓库根 `.env`；`deploy-remote-push.sh` 也已内置默认值，通常无需改动。

| 项 | 值 | 来源 |
| --- | --- | --- |
| 远端主机 | `172.17.5.96:22` | `remote.env` → `REMOTE_HOST` / `REMOTE_PORT` |
| 远端用户 | `bonc` | `remote.env` → `REMOTE_USER` |
| docker context 名 | `mogo-remote` | 脚本自动创建（`ssh://bonc@172.17.5.96:22`） |
| 远端部署目录（网关配置） | `/home/bonc/mogo-deploy/{docker,canary,tls}` | 脚本 `scp` 写入 |
| 外部 PanWeiDB | `172.17.5.145:17700` / user `boncuser` / db `mogo` / schema `public` | `.env` → `PANWEIDB_*` |
| 数据后端 | `panweidb`（外部），栈内 redis/weaviate/sandbox 保留，mongo/panweidb 容器停用 | `docker-compose.prod-external-panweidb.yml` |
| 应用镜像（10 个） | `${REMOTE_IMAGE_REGISTRY}/{chat-api,admin-api,document-parser,dsh-runtime-host,user-web,admin-web,gateway}` + `{sandbox-manager,sandbox-egress,sandbox-script}` `:<版本>`；默认 `127.0.0.1:8080/movo`（本地 Harbor） | 本地构建 + 推 Harbor |
| secrets 卷 | 两端 `deployment-secrets` 卷的 `runtime.env` **必须一致**（脚本每次比对） | `--sync-secrets` 同步 |
| 版本标签 | 默认 `latest`（`.env` → `MOGO_VERSION`） | — |

> 注：`document-parser` 一个镜像被 `document-api` 与 `document-worker` 两个容器共用
> （不同启动命令）；`sandbox-manager` 镜像同时被 `deployment-observer` 使用。
> sandbox 三件套缺一个，远端 `up -d` 就会失败（离线环境拉不到 registry 镜像）。

---

## 2. 前置条件（checklist）

- [ ] **本地 docker + compose 插件** 已安装（`docker compose version` 可用）。
- [ ] **sshpass** 已安装（`brew install hudochenkov/sshpass/sshpass` 或等价源），用于密码方式 SSH 登录远端。
- [ ] **本地构建源 context**：2026-11-23 已从 OrbStack 全量迁回 **Kiri**（完全开源；容器 / 卷 / 镜像均已迁移）。
      本地侧命令用 `docker --context kiri`，推送/切换脚本的默认值也已是 **`kiri`**
      （`LOCAL_CONTEXT` / `MOGO_DOCKER_CONTEXT`），一般无需传参；要换引擎再显式覆盖。
- [ ] **`base-images/` 离线依赖包已缓存**（见步骤 A），build 时离线取 apt/pip/playwright/docling。
- [ ] **`deploy/production/remote.env` 存在且 `chmod 600`**（含远端 SSH 密码）；已加 `.gitignore`，**禁止提交**。
      ⚠️ 密码含 `$` `#` 等特殊字符时**必须用单引号**（脚本用 `. file` source 本文件，
      裸写 `PASS=Db$a#c` 会在 `set -u` 下报 `unbound variable`，2026-11-20 实测）。
- [ ] 仓库根 **`.env`** 关键变量就位：`MOGO_VERSION=latest`、`MOGO_DATA_BACKEND=panweidb`、`PANWEIDB_*`（见 `.env`）。
      `MOGO_PROFILE / MOGO_PLATFORM / MOGO_PULL_POLICY` **不需要预先改**——推送脚本会自动
      注入 prod 值；但它**只改不还原**，部署完成后需手工把 `.env` 改回本地 test 语义（见步骤 E）。
- [ ] 两端 **secrets 一致**（仅当两端共享同一数据后端时需要）：脚本每次运行都会比对并告警，
      不一致就补 `--sync-secrets`（见步骤 B 的 🔑 说明）。

> 远端 daemon 连通性、context 创建、`.env` 部署变量注入、镜像架构校验等，
> 均由 `deploy-remote-push.sh` 在运行时自动完成，无需手动预处理。

---

## 3. 步骤 A：镜像构建（本地交叉构建 / 远端原生构建）

> **何时需要**：① 代码有改动要上线；② 本地缺某个 `:latest` 应用镜像；③ 镜像被清掉。
> 若 10 个 `:latest` 应用镜像都已在本地（default context）且为 amd64，**跳过本步，直接进步骤 B**。

### 3.1 离线依赖包（base-images/）

`base-images/` 里缓存的是**构建用离线包**（不是成品镜像）：
`apt/`（.deb + 索引）、`pip-wheels/`（wheel）、`playwright/`（chromium）、`docling-models/`（模型）、
`pnpm-store/`（三个 Node 服务的 pnpm store + 各架构 pnpm 原生 CLI）。
由 `scripts/*_bundle.sh` 生成，build 时通过 `APT_OFFLINE_INSTALL=true` / `PIP_OFFLINE_INSTALL=true` /
`PNPM_OFFLINE_INSTALL=true`（默认开）引用，fallback 到国内镜像站。

> ⚠️ **pnpm bundle 不入库**：`apps/admin-web/`、`apps/user-web/`、
> `services/chat-api/dsh/runtime-host/` 三个目录里的 `pnpm-store-bundle.tar.gz` 被 Dockerfile
> 用 bind mount 直接引用，文件缺失会在计算缓存键时报 "not found"。构建前先跑
> `scripts/pnpm_store_bundle.sh save && scripts/pnpm_store_bundle.sh pack`（详见
> `docs/offline-bundle-system.md` 的「pnpm bundle」一节）。

> ⚠️ **易错点**：`base-images/` 不是现成镜像，应用镜像必须**从源码 build** 生成。
> 之前踩过坑：误以为 base-images 里是成品镜像直接 load 即可，结果缺失应用层、跑不起来。

### 3.2 构建命令（必须 amd64）

> ⚠️ **必须显式指定 `MOGO_*_IMAGE`**：compose 会按 `.env` 解析镜像名，而 `.env` 里是**本地 arm64 的
> commit tag**。漏传就会把那个 arm64 tag 覆盖成 amd64，导致本地栈下次 `up` 拿不到 arm64 镜像。
> 下面命令已为 10 个服务显式指定 `:latest`；只做单服务验证时把镜像名改成 `:amd64check` 之类的一次性 tag。
>
> 已发生过的恢复办法：`docker image tag $(docker inspect <运行中容器> --format '{{.Image}}') <registry>/<svc>:<原 tag>`。

**前置（缺一不可）**：

1. 基础镜像干净名切到 amd64：`bash deploy/production/switch-base-image-arch.sh amd64`
   （context 默认 `kiri`，无需传参）。不切的话 QEMU 构建会报
   `InvalidBaseImagePlatform: node:24-bookworm-slim was pulled with platform "linux/arm64"`。
   构建完成后本地 dev 需切回 `... arm64`（见步骤 E）。
2. 生成 pnpm 离线包（见 3.1），否则三个 Node 服务的 `offline-bundles` 阶段 `COPY` 会报 "not found"。
3. **在宿主机原生预构建两个前端 `dist`**。QEMU 下 vite/esbuild 的 Go runtime 会崩在
   `runtime/lfstack.go`（`fatal error: lfstack.push` / `The service was stopped`），
   `GOMAXPROCS=1 GODEBUG=asyncpreemptoff=1` 实测无效。`dist` 是架构无关的纯静态产物，
   因此在宿主机 arm64 上构建、镜像只负责 COPY：

```bash
(cd apps/admin-web && VITE_BASE_PATH=/admin/ VITE_ADMIN_API_BASE_URL=/admin-api pnpm run build)
(cd apps/user-web  && VITE_ADMIN_WEB_URL=/admin/ pnpm run build)
```

`docker compose build` **不支持 `--platform`** 参数，架构要靠 compose 文件里的 `platform:` 插值来定：

> ⚠️ **旧写法 `DOCKER_DEFAULT_PLATFORM=linux/amd64` 在 compose v5.5.0 上已失效**（2026-11-20 实测）：
> 现在会直接报 `service "admin-web" build.platforms does not support value set by DOCKER_DEFAULT_PLATFORM: linux/amd64`
> 并终止整个构建。改用 **`MOGO_PLATFORM=linux/amd64`**
> （见 `docker-compose.yml` 各服务的 `platform: ${MOGO_PLATFORM:-}`），语义等价且被支持。

跨架构构建还必须带 `MOGO_PREBUILT_DIST=true`。`.env` 里的 `MOGO_*_IMAGE` 会污染产物名
（见 README「两个必须屏蔽的坑」#1），构建前显式导出干净名覆盖：

```bash
cd /Users/cooper/Github/mogo
export MOGO_VERSION=latest MOGO_IMAGE_REGISTRY=127.0.0.1:8080/movo \
  MOGO_PLATFORM=linux/amd64 MOGO_PREBUILT_DIST=true \
  MOGO_CHAT_API_IMAGE=127.0.0.1:8080/movo/chat-api:latest \
  MOGO_ADMIN_API_IMAGE=127.0.0.1:8080/movo/admin-api:latest \
  MOGO_DOCUMENT_API_IMAGE=127.0.0.1:8080/movo/document-parser:latest \
  MOGO_DSH_RUNTIME_HOST_IMAGE=127.0.0.1:8080/movo/dsh-runtime-host:latest \
  MOGO_USER_WEB_IMAGE=127.0.0.1:8080/movo/user-web:latest \
  MOGO_ADMIN_WEB_IMAGE=127.0.0.1:8080/movo/admin-web:latest \
  MOGO_GATEWAY_IMAGE=127.0.0.1:8080/movo/gateway:latest \
  MOGO_SANDBOX_MANAGER_IMAGE=127.0.0.1:8080/movo/sandbox-manager:latest \
  MOGO_SANDBOX_EGRESS_IMAGE=127.0.0.1:8080/movo/sandbox-egress:latest \
  MOGO_SANDBOX_SCRIPT_IMAGE=127.0.0.1:8080/movo/sandbox-script:latest
unset DOCKER_DEFAULT_PLATFORM
docker --context default compose \
  -f docker-compose.yml -f docker-compose.build.yml \
  --profile single-host --profile sandbox --profile sandbox-image \
  build dsh-runtime-host chat-api admin-api document-api user-web admin-web gateway \
        sandbox-manager sandbox-egress sandbox-script
```

**要点**：
- `MOGO_PLATFORM=linux/amd64`：服务级 platform（新版 compose 唯一有效路径），取代已失效的 `DOCKER_DEFAULT_PLATFORM`。
- `MOGO_PREBUILT_DIST=true`：两个前端跳过容器内 `pnpm run build`，直接使用宿主机 `dist`
  （`apps/*/.dockerignore` 已放开 `dist/`）。默认 `false`，本地 arm64 dev 行为完全不变。
- `--context kiri`：构建发生在本地 Kiri（务必显式指定，避免误用远端 context）。
- `--profile single-host`：`dsh-runtime-host` 默认带 `single-host` profile，需显式启用。
- **`--profile sandbox` / `--profile sandbox-image`**：`sandbox-egress` / `sandbox-script` 带 profile，
  不加会跳过构建 → 远端 up 时报缺镜像。`sandbox-manager` 无 profile 但 `deployment-observer` 必须用它。
- 构建 **10 个服务**才够：7 个核心 + sandbox 三件套（`document-api` 构建后 `document-worker` 复用同一镜像）。
- 架构**硬约束**：远端是 amd64，本地 Mac 是 arm64。若架构没生效，产物是 arm64，灌入远端**无法运行**。务必校验（见 3.3）。
- **耗时预期**：QEMU 交叉构建 10 个镜像约 **40 分钟**（瓶颈是仿真编译，不是网络）。
  前台命令易被超时打断（实测 exit 137），建议分批后台跑：先小镜像，再单独构建
  chat-api / document-parser / dsh-runtime-host 三个大的。

### 3.3 校验架构（推送前必做）

```bash
for s in chat-api admin-api document-parser dsh-runtime-host user-web admin-web gateway \
         sandbox-manager sandbox-egress sandbox-script; do
  printf "%-22s %s\n" "$s" \
    "$(docker --context default image inspect "${MOGO_IMAGE_REGISTRY:-127.0.0.1:8080/movo}/${s}:latest" --format '{{.Architecture}}' 2>/dev/null || echo MISSING)"
done
```

输出必须全是 `amd64`。`MISSING` 表示没构建，回去跑 3.2；`arm64` 表示架构错，重跑 3.2。

> ⚠️ 在 zsh 下循环拼 tag 必须写 `${s}`（`"$s:latest"` 会被 zsh 的参数扩展吃掉 `:l`
> 修饰符，产出 `chat-apiatest` 这类怪名字，导致校验假 MISSING，2026-11-20 实测踩过）。

> 基础镜像（`alpine:3.21` / `nginx:...` / `redis:...` / `semitechnologies/weaviate:1.25.7`）
> 也需是 amd64 且为**规范名**存在于本地 daemon。脚本 `push_image` 会在推送时校验架构，
> 非 amd64 会跳过并告警。切换用 `bash deploy/production/switch-base-image-arch.sh amd64`（context 默认 kiri）
> （见 3.2 前置 1）；缺失时该脚本会从 `base-images/images/amd64/*.tar` load 补齐。


### 3.4 本机无法交叉构建时：远端原生离线构建

3.1–3.3 的前提是**本机引擎能跑 amd64 构建**。若引擎跑在页大小 16 KiB 的 VM 里
（Dory 0.4.x 实测），QEMU 仿真的 amd64 进程在启动阶段就直接 SIGSEGV，
`switch-base-image-arch.sh amd64` 只能准备基础镜像，救不了构建本身：

```text
$ docker run --rm --platform linux/amd64 alpine cat /proc/version
<jemalloc>: Unsupported system page size
<jemalloc>: Unsupported system page size
<jemalloc>: Unsupported system page size
exit=139
```

这类环境改用**远端 amd64 主机原生构建**：产物直接留在远端 daemon，不跨机搬运镜像。

```bash
# 1) 先看将执行的命令（会自检 context 架构 + 3 个基础镜像是否在远端）
bash deploy/production/build-remote-offline.sh --list
bash deploy/production/build-remote-offline.sh --dry-run

# 2) 全部 10 个服务逐个串行构建；也可只挑几个
bash deploy/production/build-remote-offline.sh
bash deploy/production/build-remote-offline.sh chat-api document-api

# 3) 接步骤 B：校验镜像引用 / up 命令 / secrets 一致性
bash deploy/production/deploy-remote-push.sh --check
```

原理与三条铁律（细节见脚本头注释）：

- 基础镜像用 `--build-context <name>=docker-image://<ref>` 作为**本地 image store
  context** 传入，并把 Dockerfile 的 `FROM` 改写成该 context 名（`-f -` 走 stdin，
  不落仓库文件）——实测解析 0.2s、零网络。
- **绝不要 `docker builder prune -af`**：离线远端的基础镜像 metadata 被清掉后，
  所有 `FROM` 都回源 `registry-1.docker.io` 并 i/o timeout，`--build-context`
  也救不回已删的解析结果。只清 build cache（`builder prune --keep-storage`）也够慎用。
- 必须**串行**：BuildKit v0.13.2 并发 resolve 同一基础镜像时会绕过 context 回源，
  并行的第二、三个服务就卡死。远端 `docker load` 灌入的镜像 `RepoDigests` 恒为 `[]`，
  正是这个回源的诱因。

构建完可直接进入步骤 B：`deploy-remote-push.sh` 按层指纹判定内容一致后会跳过推送。
---

> 📌 只想要「照抄的命令 + 排障速查」看一页版：
> [`docs/runbooks/build-release-cheatsheet.md`](../../docs/runbooks/build-release-cheatsheet.md)。

## 4. 步骤 B：远端推送 + 启动（一条命令）

```bash
cd /Users/cooper/Github/mogo
# 常规重部署（镜像内容未变时跳过推送；内容变了只告警）
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --check

# 代码有更新、需要把本地新镜像覆盖到远端同名 tag 时（关键！）
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --force-push --check

# 两端 secrets 不一致（脚本会告警）时，把本地 runtime.env 同步到远端
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --sync-secrets
```

> `LOCAL_CONTEXT` 指定**本地构建源** context，默认 **`kiri`**（2026-11-23 起；
> 此前默认 `kiri`，引擎下线后不传会直接失败）。要指向别的引擎（如 `default`）再显式传。
> 远端 context 由 `remote.env` 的 `DOCKER_CONTEXT=mogo-remote` 决定，两者不要混淆。

> 🔑 **secrets 一致性（2026-11-20 远端实测后加）**：脚本每次都会比对两端
> `deployment-secrets` 卷的 `runtime.env`（md5），不一致时告警。本路线两端
> **共享同一个外部 PanWeiDB**，模型 API Key 等凭文用 `MODEL_CONFIG_SECRET`
> 加密入库——两端 secret 不同就意味着「在任一侧重录的凭文，另一侧必然解不开」
> （表现为用户端对话报 `模型 API Key 解密失败`）。
> 加 `--sync-secrets` 才真正覆盖远端：会先备份到
> `~/runtime.env.pre-sync-<时间戳>.bak`、覆盖后校验 md5、再重启相关应用容器
> （登录 token 全部失效，属预期）。**需要交互确认**，非交互场景加 `--yes`；
> 远端存在本地没有的键时会额外告警（覆盖会丢掉这些键）。

> ⚠️ **代码更新只跑不带 `--force-push` 的命令，代码不会上线**：用 `MOGO_VERSION=latest`
> 时远端早就存在同名 tag，旧版脚本直接跳过；现在改为按**内容指纹（`RootFS.Layers` 层摘要序列）**
> 比对后**只告警不推送**，并打印「远端与本地内容不同但本次未推送」的镜像清单。看到该告警必须
> 重跑 `--force-push`，或改用版本化 tag（见 4.2）。2026-11-05 的时区修复部署就踩过这个坑。

### 脚本内部做了什么（按顺序）

1. **载入连接信息**：读 `remote.env`（远端 SSH 凭据、context 名）。
2. **创建/复用 docker context** `mogo-remote` → `ssh://bonc@172.17.5.96:22`；`context use` 切过去。
3. **连通性校验**：`docker --context mogo-remote ps` 探活，失败直接报错退出。
4. **注入 `.env` 部署变量**：`MOGO_PROFILE=prod`、`MOGO_PLATFORM=linux/amd64`、
   `MOGO_PULL_POLICY=never`、`MOGO_DATA_BACKEND=panweidb`、`MOGO_VERSION`、`PANWEIDB_*`、
   `MOGO_REDIS_URL` 等。这样 `up -d` 不会去 registry 拉取（离线安全）。
   ⚠️ 这些值写进 `.env` 后脚本**不会自动还原**，部署完成后要按步骤 E 改回本地语义。
   另有两类变量**只对本次 compose 调用 export、不写回 `.env`**：
   ① 远端绝对路径的网关配置（`MOGO_NGINX_CONF` 等）；
   ② **全部 `MOGO_*_IMAGE` 引用**——远端 up 实际是在**本机仓库目录**执行
   `docker --context mogo-remote compose ...`，compose 读的是**本机 `.env`**，
   里面每个服务的镜像覆盖（本地 Harbor `127.0.0.1:8080/movo/...`、dev 固定 tag 等）
   都会被原样带到远端，而远端 daemon 只有推送的 `${REMOTE_IMAGE_REGISTRY}/<svc>:${MOGO_VERSION}`，
   `up -d` 直接报拉取失败（2026-11-07 先踩 dsh-runtime-host，2026-11-20 又踩
   `MOGO_SANDBOX_MANAGER_IMAGE` 指向 Harbor → 远端去 ghcr.io 拉 sandbox-manager 报
   `denied`）。脚本现显式对齐 7 个应用镜像 + sandbox 三件套 + redis/weaviate/mongo/panweidb。
5. **secrets 一致性校验（可选同步）**：比对两端 `deployment-secrets` 卷的
   `runtime.env` md5，不一致时告警（说明共享数据后端时凭文会互相解不开）；
   加 `--sync-secrets` 才覆盖远端（备份 → 写入 → md5 校验 → 重启应用容器）。
6. **推送镜像**（按镜像层指纹比对，不再只看 tag 是否存在）：
   - 基础镜像 4 个（alpine/nginx/redis/weaviate）、应用镜像 **10 个**（7 核心 + sandbox 三件套）`:${MOGO_VERSION}`，均带**架构安全网**（非 amd64 跳过）。
   - `本地指纹 == 远端指纹` → 跳过；`本地无镜像` → 告警并保留远端；`仅远端缺失` → 直接推送。
   - `两端都有但指纹不同` → **默认只告警**（记入 stale 清单，不推送）；加 `--force-push` 才覆盖远端 tag。
   - 传输方式：≤ `PUSH_STREAM_MAX_MB`（默认 200）走 `save|load` 管道；更大的镜像走
     **本地导出 tar → scp → 远端本地 `docker load`**，并校验远端镜像**层指纹（RootFS.Layers）**
     与本地一致（注意：Kiri 与远端 daemon 的存储引擎不同，**镜像 ID 天然不等**，
     比对必须看层指纹而不是 ID）。
7. **同步网关配置到远端**：把 `deploy/docker/nginx.conf`、`deploy/canary/nginx-canary.conf`、
   `deploy/tls/*.pem` **scp** 到远端 `/home/bonc/mogo-deploy/`，并以**远端绝对路径**
   注入 `MOGO_NGINX_CONF` 等变量（覆盖 `.env` 里的相对路径，仅本次 compose 调用生效，**不污染 `.env`**）。
8. **远端启动**：`COMPOSE_PROFILES=...,sandbox docker --context mogo-remote compose -f docker-compose.yml -f docker-compose.prod-external-panweidb.yml up -d`
   （停用 mongo/panweidb 容器，保留栈内 redis/weaviate，连外部 PanWeiDB；
   **sandbox profile 必须启用**——admin-api 的离线包管理代理到 `sandbox-manager:8300`，
   不起该容器页面就报「无法读取离线包源」，并连带把同进程其它请求拖到前端 10s 超时）。
9. **`--check` 模式**：`up -d` 后轮询 `compose ps`，等待容器就绪（约 120s 上限），打印最终状态，
   并逐个校验**运行容器绑定的镜像**是否等于远端当前 tag 的镜像（防止 `up -d` 没换镜像）。
10. **部署后清理**：自动调用 `prune-old-app-images.sh` 清理远端旧版本应用镜像，只留 `:${MOGO_VERSION}`。

> **不带 `--check`**：跳过第 9 步的等待与镜像校验，推送+启动后立即返回。日常重部署建议带 `--check`。
> **`--dry-run`**：打印将执行的操作但不真正执行（不推送、不 scp、不写 `.env`、不启动、不清理、
> 不改 secrets），用于预演；除 `--dry-run --check` 会做只读的 `compose ps` 查询外，不访问远端。
> 密码等敏感值在 dry-run 日志里以 `<hidden>` 显示。

### 4.1 镜像推送的可调参数

| 环境变量 | 默认 | 说明 |
| --- | --- | --- |
| `PUSH_STREAM_MAX_MB` | `200` | 镜像大于该值就改用 tar + scp + 远端 load，避免 `save|load` 长管道断裂 |
| `PUSH_TMP_DIR` | 自动 `mktemp -d` | 本地 tar 存放目录；显式指定后可跨次复用 |
| `PUSH_KEEP_TARS` | `0` | 设为 `1` 保留已导出的 tar，传输中断后重跑可直接复用（tar 文件名含镜像 ID，不会误用旧内容） |

慢链路断点续传示例（实测 VPN 仅约 0.8MB/s，4GB 镜像全量传输不现实）：

```bash
PUSH_KEEP_TARS=1 PUSH_TMP_DIR=/Users/cooper/.workbuddy/tmp/mogo-push-images \
  LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --force-push --check
```

> ⚠️ **scp 中断会在远端 `/home/bonc/mogo-deploy/images/` 残留 tar，脚本退出时只清
> 【本地】`PUSH_TMP_DIR`，不会清远端残留**。实测 2026-11-20：历次失败在远端堆了
> **12 个 tar 共 11GB，直接把 30GB 的根分区顶到 100%**，后续所有 scp 全部
> `Failure`，连 docker load 都跑不动。每次大镜像推送失败后必须清远端：
>
> ```bash
> # 远端残留检查 + 清理（确认无进行中传输后执行）
> ssh bonc@172.17.5.96 'ls -l /home/bonc/mogo-deploy/images/; df -h /'
> ssh bonc@172.17.5.96 'rm -f /home/bonc/mogo-deploy/images/*.tar'
> ssh bonc@172.17.5.96 'docker image prune -f'   # 顺手回收 load 失败留下的悬空层
> ```
>
> scp 反复 `Broken pipe / Can't assign requested address` 时（1GB+ 镜像常见），
> 不必和脚本管道较劲，直接手动三段式（rsync --partial 抗断流实测远好于 scp）：
>
> ```bash
> docker --context default save ${MOGO_IMAGE_REGISTRY}/<svc>:latest -o /tmp/<svc>.tar
> SSHPASS='<密码>' sshpass -e rsync -e "ssh -o ServerAliveInterval=30" \
>   --partial --progress /tmp/<svc>.tar bonc@172.17.5.96:/home/bonc/mogo-deploy/images/
> sshpass -e ssh bonc@172.17.5.96 'docker load -i /home/bonc/mogo-deploy/images/<svc>.tar && rm -f /home/bonc/mogo-deploy/images/<svc>.tar'
> # 然后重跑部署（脚本按层指纹比对会判定"内容一致"直接跳过该镜像）
> ```

若链路实在太慢，可走**增量层发布**：只把改动过的文件 scp 到远端，基于远端现有镜像
`FROM ${MOGO_IMAGE_REGISTRY}/<svc>:latest` + `COPY` 一层重建同名 tag，再跑不带 `--force-push` 的
`--check`（此时远端 tag 与容器一致、无需推全量镜像）。此为非标准应急路径，
网络恢复后应重灌本地标准镜像，避免远端 `:latest` 长期由补丁层构成。

> ⚠️ 采用增量层发布后，远端 `:latest` 与本地标准镜像的 **ID 会长期不一致**（功能等价但层不同），
> 每次不带 `--force-push` 的部署都会打印 stale 告警。这是**预期**行为，不要为此误跑
> `--force-push`（会触发数小时的全量传输）；链路条件好时重灌标准镜像即可消除告警。
> 可先用 `--check` 的容器镜像 ID 校验确认线上跑的就是远端当前 tag 的镜像。

### 4.3 镜像命名：统一走本地 registry（2026-11-20 起）

原先两侧用的是 `ghcr.io/mogoai/*` —— 那是个永远拉不到的远端命名空间，只当"分发名"用。
问题在于它让人**误判**：`docker images` 里一堆 ghcr 名，看着像能拉、实际全靠 `save|load`。
现改为统一使用本地 registry：

```bash
# 本地 Harbor（127.0.0.1:8080，项目 movo）
REMOTE_IMAGE_REGISTRY=127.0.0.1:8080/movo   # 默认值，取 MOGO_IMAGE_REGISTRY
```

| 环节 | 镜像名 |
| --- | --- |
| 本地开发栈（arm64） | `${MOGO_IMAGE_REGISTRY}/<svc>:<commit>`（如 `:999527c2`） |
| 发布 / 远端（amd64） | `${REMOTE_IMAGE_REGISTRY}/<svc>:${MOGO_VERSION}`（`:latest` = 发布版 amd64） |
| 远端容器 | 同上 —— 名字与 Harbor 里的 tag 一一对应，可互相对照 |

> ⚠️ **同一 repo 的 `:latest` 只放一种架构**：本机 `:latest` 指发布版 amd64，
> 本地 arm64 栈用**版本化 tag**（`:999527c2` 这种）区分。千万别把 arm64 镜像打上
> `:latest` 再推 —— 会把发布版覆盖掉。

**切换时的省事做法（0 传输）**：远端本地已经存在同内容镜像时，不必重灌 10GB，
在远端 `docker tag` 换名即可：

```bash
# 远端：把旧的 ghcr 名原地改名成 registry 名（内容不变，瞬间完成）
ssh bonc@172.17.5.96 'for s in chat-api admin-api document-parser dsh-runtime-host gateway \
  admin-web user-web sandbox-manager sandbox-egress sandbox-script; do
  docker tag "ghcr.io/mogoai/$s:latest" "127.0.0.1:8080/movo/$s:latest"; done'
# 然后正常跑部署脚本，push_image 按层指纹判断内容一致 → 跳过推送，up -d 换名生效
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --check
```

脚本末尾的 prune 会顺带删掉远端遗留的 `ghcr.io/mogoai/*` 旧 tag（2026-11-20 实测清掉 10 个）。

**Harbor 自查**（本地 registry 一旦挂了，`docker push/pull` 与 `compose up` 都会卡）：

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8080/v2/   # 401 = 正常（需鉴权）
docker login 127.0.0.1:8080 -u admin      # 密码见 ~/harbor/harbor.yml 的 harbor_admin_password
cd ~/harbor && docker compose up -d       # nginx 退出 / jobservice 重启循环时用它恢复
```

### 4.2 版本化 tag（根治同名 tag 问题）

生产建议把 `.env` 的 `MOGO_VERSION` 从 `latest` 改成具体 commit tag（如 `8e17ab15`）：
每次构建新 tag → 远端本来就没有该 tag → 脚本必然推送，`up -d` 必然换镜像，不再依赖
`--force-push`，回滚也只需改回旧 tag。注意同步更新各服务的 `MOGO_*_IMAGE` 覆盖变量
与 `prune-old-app-images.sh` 的保留版本。

---

## 5. 步骤 C：验证 & 日常运维命令

所有远端命令都显式带 `--context mogo-remote`（本机 `kiri` context 可能被脚本切到 `mogo-remote`，显式指定最稳）；涉及服务清单的 `compose` 子命令还要带 `COMPOSE_PROFILES=sandbox`，否则看不到 sandbox 三个服务：

```bash
# 服务状态（含依赖顺序）
COMPOSE_PROFILES=sandbox docker --context mogo-remote compose -f docker-compose.yml -f docker-compose.prod-external-panweidb.yml ps

# 应用镜像（应只剩 :latest）
docker --context mogo-remote images --format '{{.Repository}}:{{.Tag}}' | grep 'mogoai'

# 日志
docker --context mogo-remote logs -f mogo-chat-api-1
COMPOSE_PROFILES=sandbox docker --context mogo-remote compose -f docker-compose.yml -f docker-compose.prod-external-panweidb.yml logs -f

# 重启某个服务（用新镜像）
COMPOSE_PROFILES=sandbox docker --context mogo-remote compose -f docker-compose.yml -f docker-compose.prod-external-panweidb.yml up -d --force-recreate chat-api

# 改了 secrets 卷之后：必须重启这些（进程启动时把 token/密钥读进内存）
for c in chat-api admin-api document-api document-worker sandbox-manager dsh-runtime-host deployment-observer; do
  docker --context mogo-remote restart mogo-$c-1
done

# 完整重建（改了网关配置或网络异常时用；会重建所有容器+网络，不删 volume）
COMPOSE_PROFILES=sandbox docker --context mogo-remote compose -f docker-compose.yml -f docker-compose.prod-external-panweidb.yml down
MOGO_NGINX_CONF=/home/bonc/mogo-deploy/docker/nginx.conf \
MOGO_CANARY_NGINX_CONF=/home/bonc/mogo-deploy/canary/nginx-canary.conf \
MOGO_TLS_CERTS_DIR=/home/bonc/mogo-deploy/tls \
COMPOSE_PROFILES=sandbox \
docker --context mogo-remote compose -f docker-compose.yml -f docker-compose.prod-external-panweidb.yml up -d
```

> ⚠️ **`down` 会删 compose 网络**，导致尚在运行的同栈其他容器短暂掉网。
> 若要重建，务必 `down` 紧接着 `up`，不要只 `down` 一半。

---

## 6. 步骤 D：清理旧镜像（只留最新一份）

**自动**：`deploy-remote-push.sh` 末尾已自动调用清理（远端），每次部署后只留 `:latest`。

**手动**（需要时）：

```bash
# 清理远端旧版本应用镜像（默认行为）
bash deploy/production/prune-old-app-images.sh

# 预览将删除哪些（不真正删）
bash deploy/production/prune-old-app-images.sh --dry-run

# 同时清理本地（Kiri）旧 commit tag（⚠️ 见下方注意）
bash deploy/production/prune-old-app-images.sh --local
```

`prune-old-app-images.sh` 只清理 `${APP_IMAGE_REGISTRY}/<10 应用>` 下 tag ≠ 当前 `MOGO_VERSION`（默认 `latest`）
的镜像（10 = 7 核心 + sandbox-manager/egress/script，与 push 脚本的 `APP_IMAGES` 必须保持一致，
2026-11-20 曾因两边都缺 sandbox 三件套，prune 把刚推上去、刚启动的镜像当旧版本删掉并移除了容器）；
**绝不动**基础镜像、`mesc-*`、其他命名空间。被运行中容器引用的会**跳过并告警**，
被已停止容器引用的先移除容器再删 —— 不会破坏在跑服务。

> ⚠️ **`--local` 注意**：本机若正跑着 dev 栈且引用了旧 tag（如 `:8e17ab15`），
> `--local` 会因"被运行容器引用"而跳过删除，实际清不掉。需先停本机 dev 栈
> （`docker compose down`）再清，或先把本机栈改用 `:latest` 重启释放引用。

---

## 6.5 步骤 E：部署完成后恢复本地开发环境

推送脚本把 `MOGO_PROFILE=prod`、`MOGO_PLATFORM=linux/amd64`、`MOGO_PULL_POLICY=never` 等
prod 值写进了本机 `.env`，且**不会自动还原**；基础镜像也被切到了 amd64。本地要继续
test/arm64 开发，必须手动复位（2026-11-20 固化）：

```bash
# 1) 基础镜像切回 arm64
#    MOGO_DOCKER_CONTEXT 指本机引擎的 context；脚本默认 kiri，这台开发机实测是 dory
MOGO_DOCKER_CONTEXT=dory bash deploy/production/switch-base-image-arch.sh arm64

# 2) .env 改回 test 语义（把脚本注入的 prod 值还原）
sed -i.bak \
  -e 's/^MOGO_PROFILE=prod/MOGO_PROFILE=test/' \
  -e 's|^MOGO_PLATFORM=linux/amd64|MOGO_PLATFORM=linux/arm64|' \
  -e '/^MOGO_PULL_POLICY=never$/d' \
  .env && rm -f .env.bak

# 3) context 切回本地引擎，重启本地 test 栈
docker context ls                      # 先确认本机引擎的 context 名（这台实测是 dory，不是 default）
docker context use dory
./mogo --lang zh-CN --profile test up
```

> 若本机原本没设过 `MOGO_USE_EXTERNAL_DB` / `MOGO_PULL_POLICY`，第 2 步的删除行按实际
> 情况增减；最稳妥的做法是**部署前先备份 `.env`**（`cp .env /tmp/mogo-env.bak.$$`），
> 部署后 diff 确认再还原。

---

## 7. 排错 / 踩坑记录（最重要：避免下次重蹈覆辙）

| # | 现象 | 根因 | 处理 / 现状 |
| --- | --- | --- | --- |
| 1 | 远端容器起不来，gateway 报 `failed to mount ... not a directory: directory onto file` | gateway 的 nginx 配置用**本机相对路径** `./deploy/docker/nginx.conf` 做 bind mount；远端 Linux 不存在该 Mac 路径，docker 自动建成**目录**，于是"目录挂文件"失败 | **已固化进脚本**：先 `scp` 配置到远端 `/home/bonc/mogo-deploy/`，再用**远端绝对路径**注入 `MOGO_NGINX_CONF` 覆盖 `.env` 的相对路径。不要再改回相对路径。 |
| 2 | 应用镜像灌入远端后跑不起来 / 架构不匹配 | 本地 Mac 是 arm64，未强制 amd64 构建，产物为 arm64，远端 amd64 无法运行 | **必须**用 `MOGO_PLATFORM=linux/amd64` 构建（compose v5.5.0 起 `DOCKER_DEFAULT_PLATFORM` 已失效，见 #4）；脚本推送前校验架构，非 amd64 跳过。 |
| 3 | `up -d` 离线环境仍去拉镜像失败 | 未注入 `MOGO_PULL_POLICY=never` / `MOGO_PLATFORM` | 脚本已注入 `.env`；主 compose 用 `${MOGO_PULL_POLICY:-missing}` 和 `${MOGO_PLATFORM:-}` 接收。 |
| 4 | `docker compose build --platform` 报错不支持 / `DOCKER_DEFAULT_PLATFORM` 报 `build.platforms does not support` | compose build 不支持 `--platform`；compose v5.5.0 起更连 `DOCKER_DEFAULT_PLATFORM=linux/amd64` 都直接拒绝（`service admin-web build.platforms does not support …`） | 改用服务级 platform 变量 **`MOGO_PLATFORM=linux/amd64`**（`docker-compose.yml` 里 `platform: ${MOGO_PLATFORM:-}`）。旧手册这里写的是 `DOCKER_DEFAULT_PLATFORM`，已作废。 |
| 5 | 误以为 `base-images/` 是成品镜像可直接 load | 实际是离线依赖包（apt/pip/playwright/docling），应用镜像需从源码 build | 见步骤 A.1。 |
| 6 | `down` 后同栈其他容器掉网 | `down` 删除 compose 网络，引用旧网络 ID 的容器失联 | 重建必须 `down` 紧接着 `up` 一起做（见步骤 C）。 |
| 7 | 早期 `deploy-remote.sh` 报 `ref: unbound variable` | bash `set -u` 在命令替换+失败 if 后误报局部变量未绑定 | 已用 `${var:-}` 兜底修复（脚本已稳定）。 |
| 8 | `no such service: document-parser` | build 服务名是 `document-api`（`document-worker` 复用其镜像） | 构建用 `document-api`，见步骤 A.2。 |
| 9 | 部署脚本一路 `✓`、容器也 healthy，但**新代码没上线** | 旧版 `push_image` 只看远端有没有同名 tag；`:latest` 一直存在就永远跳过，本地重构建的镜像从未推送，`up -d` 自然换不了镜像 | **已修**：改为按层指纹（`RootFS.Layers`）比对，内容不同默认醒目告警并列出 stale 清单；上线改动必须加 `--force-push`（或改版本化 tag，见 4.2）。`--check` 还会校验运行容器绑定的镜像。回归测试见 `deploy/tests/test_deploy_push_guard.py`。 |
| 10 | 大镜像 `save\|load` 推送到一半 `broken pipe`，甚至打断 VPN | 4GB 镜像经 SSH 管道长时间传输，链路抖动即断；实测该 VPN 仅约 0.8MB/s，全量 9.6GB 需数小时 | **已修**：超过 `PUSH_STREAM_MAX_MB` 自动改 tar + scp + 远端本地 `docker load`，并校验层指纹；配合 `PUSH_KEEP_TARS=1` 可断点续传，或用 4.1 的增量层发布。 |
| 11 | 远端 up 报镜像 `denied`（离线拉不到；当时前缀为 ghcr.io/mogoai）；或 prune 后刚推的镜像/刚起的容器消失 | push 脚本 `APP_IMAGES` 与 prune 脚本保留清单**都只列了 7 个核心应用**，缺 sandbox 三件套；而 `deployment-observer` 无 profile、up 必起，用的正是 sandbox-manager 镜像。prune 又把不在保留清单里的 `:latest` 当旧版本删、并移除引用它的容器 | **已修（2ac8a55d）**：两边清单都补 sandbox-manager/egress/script；push 脚本显式对齐全部 `MOGO_*_IMAGE`（远端 up 读本机 `.env`，任何 Harbor/dev-tag 覆盖都会被带到远端）；prune 补「被运行中容器引用→跳过」的实现（此前只是注释承诺）。 |
| 12 | scp 反复 `Failure` / `Can't assign requested address`，且远端 `df -h /` 显示 100% | 历次 scp 中断在远端 `/home/bonc/mogo-deploy/images/` 残留 tar（脚本只清本地临时目录），11GB 堆满 30GB 根分区 | 清远端残留 `rm -f .../images/*.tar` + `docker image prune -f`（实测回收 25.68GB）；大镜像改手动 rsync `--partial` 三段式（见 4.1）。 |
| 13 | 校验架构循环输出全 `MISSING`，或 inspect 报 `chat-apiatest: No such image` | zsh 下 `"$s:latest"` 的 `:l` 被当作历史/参数修饰符吃掉，拼出 `chat-apiatest` | 循环里用 `${s}` 花括号写法 `"${MOGO_IMAGE_REGISTRY}/${s}:latest"`。**2026-11-20 又踩一次**（重打 tag 时产出 `movo/chat-apiatest:latest`），已改为带花括号。 |
| 14 | 部署完成后本地 `./mogo up` 起不来 / 拉到 prod 拓扑 | 推送脚本把 `MOGO_PROFILE=prod` 等写进本机 `.env` 且**不还原**；基础镜像也停在 amd64；context 会被切到 mogo-remote | 按步骤 E 复位：切回 arm64、`.env` 改回 test、`docker context use <本机引擎 context>`（这台是 `dory`，不是 `default`）。 |
| 15 | 远端用户端对话报 `模型 API Key 解密失败`，但本地同一账号正常 | 两端共享同一 PanWeiDB，但 `deployment-secrets` 卷各自独立（两端 bootstrap 各生成一份随机密钥）。本地重录的模型 Key 用本地 `MODEL_CONFIG_SECRET` 加密，远端解不开 | 脚本已内置比对（不一致即告警）；加 `--sync-secrets` 同步（备份 + md5 校验 + 重启应用容器）。2026-11-20 实测修复。 |
| 16 | 同步 secrets 后 `deployment-observer` 转 unhealthy，日志满屏 `401 Unauthorized` | observer 进程启动时把 token 读进内存，健康检查却每次重读 `runtime.env`：secrets 变了但容器没重启，两边对不上 | 同步后的重启清单必须含 `deployment-observer`（已加入 `SECRETS_RESTART_SERVICES` 默认值）；手动补 `docker restart mogo-deployment-observer-1` 即可恢复。 |
| 17 | 管理端「离线包管理」报 **无法读取离线包源**；「审批中心」报 `AxiosError: timeout of 10000ms exceeded` | 离线包页是 admin-api 代理 `http://sandbox-manager:8300`，而远端 up 未启用 sandbox profile → 没有 sandbox-manager 容器，代理挂 30s 才 503；审批中心的 10s 超时是同一阻塞的连带症状（服务端本接口实测 0.02s） | **已修**：远端 up 显式带 `COMPOSE_PROFILES=...sandbox`；手工补 `COMPOSE_PROFILES=sandbox docker --context mogo-remote compose ... up -d`。修复后 offline-packages 200/0.07s，两页均正常。 |
| 18 | 本地 `docker push` 报 `connection refused`，`./mogo up` 卡在拉取 | 本地 Harbor 挂了（`nginx` 容器退出、`jobservice` 重启循环，端口 8080 无监听） | `cd ~/harbor && docker compose up -d`；`curl http://127.0.0.1:8080/v2/` 返回 401 即恢复。2026-11-20 实测 nginx 已退出 6 小时。 |
| 19 | 重打 tag 后出现 `movo/chat-apiatest:latest` 这类怪名 | zsh 把 `"$s:latest"` 的 `:l` 当参数修饰符（同 #13） | 一律写 `"${s}:latest"`；已产生的怪 tag 用 `docker rmi` 清掉。 |
| 20 | 本地 `docker run --platform linux/amd64` 打印三行 `<jemalloc>: Unsupported system page size` 后 `exit=139` | 本机 Docker 引擎跑在 16 KiB 页的 VM 内（Dory 0.4.x 实测 `PAGESIZE=16384`），amd64 用户态与 QEMU 仿真都假定 4 KiB 页 | 本地交叉构建整条路断，改用 §3.4 远端原生构建。要恢复本地路径只能换 4 KiB 页引擎（OrbStack / 独立 Linux 主机）。**别再试 `switch-base-image-arch.sh amd64` + 本地 build**，那只解决基础镜像。 |
| 21 | 远端 `docker compose build` 全部 `failed to resolve source metadata for docker.io/library/python:3.13-slim-bookworm: dial tcp … i/o timeout`，串行也一样 | 之前跑过 `docker builder prune -af`，BuildKit 的基础镜像 metadata/解析缓存被清空；远端离线无法回源 | 唯一解法是 §3.4 的 `--build-context <name>=docker-image://<ref>` + 改写 `FROM`（实测 0.2s、零网络）。**离线远端永久禁止 `builder prune -af`**。 |
| 22 | 远端 `up -d` 报 `Pool overlaps with other one on this address space`；`network rm` 报 `has active endpoints` | 仓库把 public/backend 钉死 172.19/172.18（不钉兜底会漂到 172.17，与内网 PanWeiDB 整段重叠），而生产宿主默认 bridge 已占 172.18、`nexus3_nexus-net` 占 172.19；且删网络前仍有非 compose 容器挂在上面 | 换段三选一：① 设 `MOGO_PUBLIC_SUBNET`/`MOGO_BACKEND_SUBNET`（如 172.30/172.31）——`docker-compose.yml` 已参数化，无需额外文件；② 传 `deploy/production/docker-compose.remote-net-override.yml` 作第三份 `-f`（等价，免记变量名）；③ 写进 `.env` 同名键。删网络前先对每个 endpoint `network disconnect`，再 `network rm`。 |
| 23 | 远端 gateway 起来后 443 握手失败、80 反而 200 | `deploy-remote-push.sh` 默认只 scp 只 `listen 80` 的 `deploy/docker/nginx.conf`；生产 TLS 需要 `deploy/docker/nginx-https.conf` + `MOGO_TLS=1` + `MOGO_HTTPS_PORT=443` | 手工 scp `nginx-https.conf` 并注入这两个变量后重建 gateway。正确口径：443 返回 200，80/3000/8080 全部 301。 |
| 24 | 远端 `docker ps` 看不到占用 8080 的容器，但端口确实被占 | 端口由同机**其他业务**容器映射（实测 `mesc-web: 80 => 8080`），`docker ps` 默认只列运行中容器，名字也不带 mogo 前缀 | `docker ps -a` 逐个 `inspect .NetworkSettings.Ports` 定位。顺带纠正：远端 8080 不是 Harbor，是 mesc-web，别再当镜像仓库用。 |
| 25 | 批量 `docker -c mogo-remote` 并发调用后 SSH 全部 `kex_exchange_identification: Connection reset by peer` | 远端 sshd 对短时间大量新连接限流 | 降并发 + sleep 重试即可，不是凭据或网络故障，别去改 `remote.env`。 |
| 26 | `scp -p 22 file host:` 报 `stat local "22": No such file or directory` | `-p` 是「保留时间戳」开关，端口必须大写 `-P` | 用 `scp -P 22 …`，或省略端口走默认 22。报错时目标文件通常已由前一次成功上传。 |

---

## 8. 关键文件清单

| 文件 | 作用 |
| --- | --- |
| `deploy/production/deploy-remote-push.sh` | **主脚本**：建 context → secrets 一致性校验（可选 `--sync-secrets`）→ 按层指纹比对推送（架构校验 + `--force-push` + 大镜像稳定传输）→ 同步网关配置 → 远端 `up -d`（带 sandbox profile）→ 自动清理。 |
| `deploy/tests/test_deploy_push_guard.py` | 推送守卫回归测试（24 例）：`bash -n`、`--help`、静态契约、mock 分支行为、`--dry-run` 无副作用、secrets 同步契约。 |
| `deploy/production/prune-old-app-images.sh` | 旧版本清理（远端默认；`--local` 清本机；`--dry-run` 预览）；保留清单必须与 push 脚本 `APP_IMAGES` 一致。 |
| `deploy/production/remote.env` | 远端 SSH 连接信息（密码含特殊字符须单引号，`chmod 600`，已 gitignore）。 |
| `deploy/production/remote.env.example` | 上面那份的模板（不含真实密码）；复制成 `remote.env` 后填值即可。 |
| `deploy/production/build-remote-offline.sh` | **本机无法交叉构建时**的替代主脚本：远端原生 amd64 离线构建 10 个应用镜像（改写 `FROM` + `--build-context docker-image://`，零回源）。`--list` / `--dry-run` / `--tag`。 |
| `deploy/production/docker-compose.remote-net-override.yml` | 生产宿主网段覆盖（`public`/`backend` → 172.30/172.31），解决与宿主默认 bridge、nexus3 网段的冲突。作为第三份 `-f` 传入。**非必需**：`docker-compose.yml` 本体已参数化（`MOGO_HOST_SUBNET` / `MOGO_PUBLIC_SUBNET` / `MOGO_BACKEND_SUBNET`），直接设环境变量即可达到同样效果。 |
| `deploy/production/switch-base-image-arch.sh` | 基础镜像干净名在 arm64 ↔ amd64 间切换（`MOGO_DOCKER_CONTEXT=default` 指定 daemon）。 |
| `docker-compose.prod-external-panweidb.yml` | 覆盖文件（仓库根）：停用 mongo/panweidb，保留栈内 redis/weaviate，钉 `platform/pull_policy`。 |
| `docker-compose.build.yml` | 10 个应用的 build 上下文定义（与 `docker-compose.yml` 组合使用）。 |
| `docker-compose.yml` | 主 compose（服务定义、`pull_policy`/`platform` 变量接收、sandbox profile）。 |
| `base-images/` | 离线依赖包缓存（apt/pip/playwright/docling）；build 时离线取用。 |
| `.env` | 仓库根部署变量（含 `PANWEIDB_*`、`MOGO_VERSION`、`MOGO_PLATFORM` 等）；已被 gitignore。 |

---

## 9. 回滚 / 完全重来

- **回滚应用版本**：把 `.env` 的 `MOGO_VERSION` 改回旧 tag，重跑步骤 B（脚本会推送旧镜像并 `up -d` 替换）。
  > ⚠️ `.env` 当前用 `latest`：同名 tag 无法区分版本，**回滚/上线都必须显式 `--force-push`**，
  > 否则远端旧镜像会一直被保留（见排错 #9）。生产强烈建议改为具体 commit tag，见 4.2。
- **完全重来**：远端 `docker --context mogo-remote compose ... down -v`（⚠️ `-v` 删 volume，会丢数据，确认备份后再用），
  再重跑步骤 B。
- **数据备份**：详见 `docs/backup-recovery.md` 与 `./mogo backup`（本路线未封装备份，需运维另配）。

---

## 10. 安全 & 注意事项

- `remote.env` 含远端 SSH 密码、`.env` 含 PanWeiDB 密码，二者均已 gitignore，**禁止提交**到仓库。
- 脚本自动把网关配置 scp 到远端 `bonc` HOME 下的 `mogo-deploy/`，请确保该目录权限合理。
- 远端是离线环境，所有镜像必须来自本地推送；不要指望 `up -d` 时联网拉取。
- 本机 Kiri（kiri context；2026-11-23 从 OrbStack 迁回）作为构建源，可能同时跑着 dev 栈（用旧 commit tag）。清理本机旧镜像前先确认不影响本地开发（见步骤 D 注意）。
- Docker daemon 访问等同于宿主机 root，远端 `bonc` 用户需有 docker 执行权限。

---

## 附录 A：架构说明 (amd64 vs arm64)

### 当前环境架构

| 环境 | 架构 | Docker Context | 用途 |
|------|------|----------------|------|
| **Kiri**（本地开发；2026-11-23 从 OrbStack 迁回） | arm64 | `kiri` | 本地开发、测试、amd64 交叉构建源 |
| **172.17.5.96**（远程生产） | amd64 | `mogo-remote` | 生产部署 |

> 2026-11-23：本地引擎已从 OrbStack（闭源）全量迁回 Kiri（完全开源），
> 容器 / 卷 / 镜像均已迁移。本手册的本地侧命令用 `docker --context kiri`，三个脚本的
> 默认 context 均为 `kiri`，无需传参；如指向别的引擎再用 `LOCAL_CONTEXT`（push）与
> `MOGO_DOCKER_CONTEXT`。

### 关键注意

1. **本指南针对 amd64 架构**：
   - 远端服务器 172.17.5.96 是 x86_64/amd64 平台
   - 本地构建用 `MOGO_PLATFORM=linux/amd64`（compose v5.5.0 起不再接受 `DOCKER_DEFAULT_PLATFORM`，
     也不支持 `build --platform`，见 3.2 与排错 #4）
   - 镜像会推送到远端并在那里运行

2. **基础镜像**：
   - amd64 使用 `base-images/images/amd64/` 下的 tar
   - 加载命令：`docker load -i base-images/images/amd64/python_3.13-slim-bookworm.tar`

3. **Bundle 架构**：
   - `pip-wheels-bundle.tar.gz` 包含 `arm64/` 和 `amd64/` 两个目录
   - 生产构建必须使用 amd64 bundle
   - 确认 bundle 与目标架构一致

4. **Context 切换**：
   ```bash
   # 切换到 arm64 本地开发（2026-11-23 起本地引擎为 Kiri）
   docker context use kiri
   
   # 切换到 amd64 远程生产
   docker context use mogo-remote
   ```

5. **文档对应**：
   - `docs/dev-build-guide.md` → arm64 本地开发**现行**指南（2026-11-08 起，原名 `docs/dory-dev-build-guide.md`；当前运行端为 **Kiri（kiri context；2026-11-23 从 OrbStack 迁回）**，dory 已停用）
   - `docs/kiri-dev-build-guide.md` → Kiri 时代 arm64 指南（已停用，仅历史）
   - `deploy/production/REMOTE-PUSH-DEPLOY.md` → amd64 架构部署指南（本文档）
   - 注：2026-11-23 起本地构建源从 OrbStack **迁回 Kiri**（Kiri 开源 / OrbStack 闭源），
     容器 / 卷 / 镜像已全量迁移；原先「固定在 kiri 以复用 buildx 缓存与 mogo-local-reg」
     的口径恢复有效。命令用 `docker --context kiri`，三个脚本默认 context 已回到 `kiri`。
