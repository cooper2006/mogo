# 构建与发布要诀（Build / Release Cheatsheet）

> **性质**：运维**操作**手册（非故障处置）。构建、打标签、推 Harbor、推远端的固定动作与本仓
> 「必须这样、别那样」的硬约束都在这里。故障处置见 [README.md](README.md) 的告警映射表。
>
> 详细版：[`deploy/production/REMOTE-PUSH-DEPLOY.md`](../../deploy/production/REMOTE-PUSH-DEPLOY.md)（远端路线全文）、
> [`docs/offline-bundle-system.md`](../offline-bundle-system.md)（离线包机制全文）。

---

## 1. 三条不变式（改了就出事）

| # | 不变式 | 违反后果 |
|---|---|---|
| 1 | **离线 bundle 必须走前置解包阶段**：Dockerfile 里 `FROM ... AS offline-bundles` + `COPY`/`tar -xzf` → `/out/<kind>`，主阶段用 `--mount=type=bind,from=offline-bundles`（6 个 Dockerfile 已全覆盖 10 个应用镜像，含 `apps/user-web/Dockerfile.prod`） | 主阶段直接 `--mount=type=bind,source=*bundle.tar.gz` 会让该 RUN **每次构建都 cache miss**：重复构建从 1~3 秒退化到 3~17 分钟（2026-11-20 实测） |
| 2 | **镜像名只用本地 registry**：`127.0.0.1:8080/movo/<svc>:<tag>` | 用 `ghcr.io/mogoai/*` 只会误导（那是永远拉不到的分发名）；脚本已统一取 `REMOTE_IMAGE_REGISTRY` / `APP_IMAGE_REGISTRY`，默认来自 `.env` 的 `MOGO_IMAGE_REGISTRY` |
| 3 | **远端 `up` 必须带 sandbox profile**：`COMPOSE_PROFILES=...,sandbox` | `sandbox-manager` 不起 → 「离线包管理」读不到源（30s 超时）、审批中心连带 10s 超时 |

补充两条相关硬约束：

- **内容比对看层指纹**（`RootFS.Layers`），不是镜像 ID —— Kiri 与远端存储引擎不同，ID 天然不等。
- **两端共享外部 PanWeiDB 时 `deployment-secrets` 必须一致**，否则模型 API Key 解密失败（`--sync-secrets` 修复）。

---

## 2. 标准动作（照抄）

### 2.1 本地构建（arm64 test / amd64 发布）

```bash
cd /Users/cooper/Github/mogo
# 本地 test 构建（arm64）：context 默认 kiri（2026-11-23 从 OrbStack 迁回），无需传参
./mogo build

# 发布版（amd64，给远端）：显式覆盖平台 + 用宿主机预构建的前端 dist
MOGO_PLATFORM=linux/amd64 MOGO_PREBUILT_DIST=true \
  docker --context kiri compose -f docker-compose.yml -f docker-compose.build.yml \
  --profile single-host --profile sandbox --profile sandbox-image build
```

- **本地 test = `linux/arm64`**（默认），**只有发布构建才用 `linux/amd64`**。写反了会在 arm64 宿主机上跑 amd64 镜像，或远端跑不动 arm64 镜像。
- context 默认 `kiri`（2026-11-23 起；Kiri 开源）；要换引擎显式传 `LOCAL_CONTEXT` / `MOGO_DOCKER_CONTEXT`。

- 应用镜像 **10 个** = 7 核心 + `sandbox-manager` / `sandbox-egress` / `sandbox-script`。缺 sandbox 三件套 → 远端 up 失败、prune 误删在跑镜像。
- 前端 `dist` 必须在宿主机预构建（QEMU 下 vite/esbuild 崩）。
- 离线 bundle 缺失先补：`scripts/*_bundle.sh save && pack`；pnpm 用 `scripts/pnpm_store_bundle.sh`。

### 2.2 推 Harbor

```bash
# 发布版（amd64）→ :latest；本地 arm64 用 commit tag 区分（同一 repo 的 :latest 不混架构）
docker tag ghcr.io/mogoai/<svc>:latest 127.0.0.1:8080/movo/<svc>:latest   # 若还残留旧名
docker push 127.0.0.1:8080/movo/<svc>:latest
docker push 127.0.0.1:8080/movo/<svc>:<commit>          # 本地开发用的 arm64 tag
```

### 2.2.1 tag 与 `.env` 的关系（每次 build 都会变）

- `./mogo up` / `build` 用 **`git rev-parse --short HEAD`** 派生镜像 tag，**不读 `.env`**；
  所以每次 `git pull` / 提交后构建，tag 都会变。
- `.env` 里的 11 个 `MOGO_*_IMAGE` 只在「绕过 CLI 直接 `docker compose`」「drift / verify 比对」时生效。
  两边不维护就会脏成「`.env` 指向本地不存在的 tag」（2026-11-20 实测：`.env` 是 `d40a5f93`、
  运行栈是 `999527c2`，其中 `user-web:d40a5f93` 本地根本没有）。

```bash
scripts/sync_env_image_tags.sh                  # 对齐到 git HEAD（构建完之后做）
scripts/sync_env_image_tags.sh --from-running    # 或对齐到运行栈实际用的 tag
scripts/sync_env_image_tags.sh --check          # 只检查（CI/脚本可用，不一致 exit 1）
make env-sync-tag                               # 等价于 --from-running
```

### 2.3 推远端（离线 amd64）

```bash
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --check   # 日常
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --force-push --check  # 覆盖同名 tag
LOCAL_CONTEXT=default bash deploy/production/deploy-remote-push.sh --sync-secrets        # 两端密钥不一致时
```

### 2.3.1 只验证「amd64 能否离线构建」时（不部署）

```bash
bash deploy/production/switch-base-image-arch.sh amd64     # 6 个干净名基础镜像切 amd64
# ⚠️ 必须显式指定镜像名，否则 compose 会用 .env 里 arm64 的 commit tag，把它覆盖成 amd64
APT_OFFLINE_INSTALL=true PIP_OFFLINE_INSTALL=true INSTALL_SYSTEM_DEPS_AT_BUILD=true \
MOGO_PLATFORM=linux/amd64 MOGO_ADMIN_API_IMAGE=127.0.0.1:8080/movo/admin-api:amd64check \
  docker --context kiri compose -f docker-compose.yml -f docker-compose.build.yml \
  --profile single-host build --progress=plain admin-api 2>&1 | tee /tmp/amd64.log

grep -E "offline for amd64|falling back to the network" /tmp/amd64.log   # 离线标志
bash deploy/production/switch-base-image-arch.sh arm64      # 验完切回
```

> 2026-11-20 实测（新结构）：`Installing pip wheels offline for amd64 (73 wheels)`，
> 全文零 `Get:`/`Fetched`/`Downloading` 记录 —— amd64 走的是 bundle 里的 `amd64/` 子目录。
>
> **踩过的坑**：漏传 `MOGO_ADMIN_API_IMAGE` 时 compose 按 `.env` 命名，把本地 arm64 的
> `admin-api:d40a5f93` 覆盖成 amd64。恢复办法：用运行中容器的镜像 ID 重新打 tag
> （`docker image tag $(docker inspect <容器> --format '{{.Image}}') <registry>/<svc>:<tag>`）。

**收尾必做**（脚本会把 `.env` 改成 prod 值且不还原）：

```bash
sed -i.bak -e 's/^MOGO_PROFILE=prod/MOGO_PROFILE=test/' \
  -e 's|^MOGO_PLATFORM=linux/amd64|MOGO_PLATFORM=linux/arm64|' \
  -e '/^MOGO_PULL_POLICY=never$/d' .env && rm -f .env.bak
docker context use default
```

### 2.4 换镜像名但内容没变 → 零传输

```bash
# 远端已有同内容镜像时，原地改名即可（不要重灌 GB 级 tar）
ssh bonc@172.17.5.96 'for s in chat-api admin-api document-parser dsh-runtime-host gateway \
  admin-web user-web sandbox-manager sandbox-egress sandbox-script; do
  docker tag "ghcr.io/mogoai/${s}:latest" "127.0.0.1:8080/movo/${s}:latest"; done'
```

---

## 3. 排障速查

| 症状 | 先查什么 | 处置 |
|---|---|---|
| 构建很慢（几分钟到十几分钟） | `docker buildx history ls` 看 `cached%`；`docker buildx history logs <id>` 找是否 `Installing apt packages offline` / `Using offline pnpm store` | cached% 低 = 层缓存没命中（多半是主阶段 bind 了 bundle tar，见不变式 1）；日志没出现 offline 字样 = bundle 缺失/架构不匹配，补 bundle |
| `docker push` 报 `connection refused`，`up` 卡在拉取 | `curl http://127.0.0.1:8080/v2/`（401 = 正常）、`docker ps \| grep harbor` | `cd ~/harbor && docker compose up -d`（nginx 退出 / jobservice 重启循环是常见形态） |
| 远端 `up` 报拉取 `denied` / `No such image` | 远端是否真有该 tag：`docker --context mogo-remote images \| grep movo` | 缺镜像就用脚本重推；`.env` 里的 `MOGO_*_IMAGE` 覆盖会被带到远端，脚本已显式对齐 |
| 用户端对话报「模型 API Key 解密失败」 | 两端 `deployment-secrets` 的 `runtime.env` md5 是否一致（脚本每次会比对并告警） | `--sync-secrets`（备份 + md5 校验 + 重启；重启清单含 `deployment-observer`） |
| 管理端「离线包管理」读不到源 + 审批中心 10s 超时 | `docker ps \| grep sandbox-manager` | 远端 up 没带 sandbox profile（不变式 3） |
| 切架构验证后本地栈起不来 / 镜像架构变成 amd64 | `docker image inspect <registry>/<svc>:<tag> --format '{{.Architecture}}'` | amd64 构建误用了 `.env` 的 arm64 commit tag（未显式指定 `MOGO_*_IMAGE`）→ 用运行中容器的镜像 ID 重新 tag 回 arm64；以后验证构建一律显式 `MOGO_<SVC>_IMAGE=...:amd64check` |
| 出现 `chat-apiatest:latest` 这类怪 tag | 命令里是否写了 `"$s:latest"` | zsh 把 `:l` 当参数修饰符（**已复发两次**）：一律写 `"${s}:latest"`，怪 tag 用 `docker rmi` 清 |
| 远端根分区打满 / scp 全 `Failure` | `ls ~/mogo-deploy/images/` | 清残留 tar + `docker image prune -f`（曾堆 11GB 打满 30GB） |

---

## 4. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-11-20 | 离线 bundle 改为前置解包阶段（重复构建 3~17min → 0.5~3s，含 user-web 的 `Dockerfile.prod`）；镜像名从 `ghcr.io/mogoai` 统一到本地 Harbor；远端 `up` 固化 sandbox profile；新增 secrets 一致性校验与 `--sync-secrets` |
