# Quickstart: 离线包自动收集与导出解堵（062）

## 前置

- 运行栈当前 tag：`ba636c34`（2026-11-17 并行会话 redeploy 后）；以实测 `docker inspect` 为准。
- dev profile；mongo 后端；所有命令在仓库根执行。
- **并行会话风险**：执行前先记录当前各服务 tag，重建只动本特性服务，不跑全栈 `up`。

## 0. 记录基线

```bash
git rev-parse --short HEAD
for c in admin-api sandbox-manager sandbox-script dsh-runtime-host; do
  printf "%-20s " "$c"; docker inspect mogo-$c-1 --format '{{.Config.Image}}' 2>/dev/null
done
```

## 1. Phase A — 导出解堵

```bash
# 构建（基于工作区，tag 取 HEAD）
./mogo build sandbox-manager admin-api

# 取当前实际 tag（本例 ba636c34）
TAG=$(git rev-parse --short HEAD)

# 定向 recreate（显式 tag，不动他人服务）
MOGO_SANDBOX_MANAGER_IMAGE=127.0.0.1:8080/movo/sandbox-manager:$TAG \
MOGO_ADMIN_API_IMAGE=127.0.0.1:8080/movo/admin-api:$TAG \
MOGO_PULL_POLICY=never docker compose -f docker-compose.yml up -d \
  --pull never --no-build --force-recreate sandbox-manager admin-api

# 验收 A：空 store 导出 200 + zip
TOKEN=<admin登录token>
curl -s -o /tmp/offline.zip -w "%{http_code}\n" \
  -H "Authorization: Bearer $TOKEN" \
  http://localhost:3000/admin-api/api/v1/offline-packages/export
unzip -l /tmp/offline.zip | grep manifest.json   # 应存在

# 验收 A：非法 records 透传 400 + detail
curl -s -w "\nHTTP:%{http_code}\n" -H "Authorization: Bearer $TOKEN" \
  'http://localhost:3000/admin-api/api/v1/offline-packages/export?records=bad'
# 期望 400 且 detail 为 "Invalid preparation record selection"，非 503
```

## 2. Phase B — 收集接线

```bash
# compose 新增离线包卷后，按 profile 重建相关服务
TAG=$(git rev-parse --short HEAD)
./mogo build sandbox-script sandbox-manager dsh-runtime-host

# 注意：sandbox-script 是 profile 镜像服务（entrypoint true），先确保镜像存在
MOGO_SANDBOX_SCRIPT_IMAGE=127.0.0.1:8080/movo/sandbox-script:$TAG \
MOGO_SANDBOX_MANAGER_IMAGE=127.0.0.1:8080/movo/sandbox-manager:$TAG \
MOGO_DSH_RUNTIME_HOST_IMAGE=127.0.0.1:8080/movo/dsh-runtime-host:$TAG \
MOGO_PULL_POLICY=never docker compose -f docker-compose.yml up -d \
  --pull never --no-build --force-recreate sandbox-manager dsh-runtime-host

# 验收 B：卷挂载可见
docker inspect mogo-dsh-runtime-host-1 --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{"\n"}}{{end}}' | grep offline-packages
docker inspect mogo-sandbox-manager-1 --format '{{range .Mounts}}{{.Source}} -> {{.Destination}}{{"\n"}}{{end}}' | grep offline-packages

# 验收 B：构造 Skill 准备（通过 admin-web「技能环境准备」或对应 API）
# 成功后检查卷内缓存与记录：
docker run --rm -v mogo_offline-packages:/offline-packages alpine \
  sh -c 'find /offline-packages -type f | grep -E "/(pip|npm|apt-archives|apt-lists)/" | head; ls /offline-packages/collections/'
```

## 3. Phase C — 环境对齐

```bash
# 机检：env tag == 运行 tag
docker exec mogo-sandbox-manager-1 sh -c 'env | grep -E "MOGO_SANDBOX_(RUNTIME|SCRIPT)_IMAGE"'
for c in dsh-runtime-host sandbox-script; do
  printf "%-20s " "$c"; docker inspect mogo-$c-1 --format '{{.Config.Image}}' 2>/dev/null
done
# 两者 tag 必须一致；不一致则按 Phase B 的显式变量命令重建 sandbox-manager
```

## 4. 回滚

- 代码回滚：`git revert <commit>`（按用户指令执行）。
- 镜像回滚：用上一 tag（如 `8ecaf61e`）按上述显式变量命令 recreate 对应服务。
- 卷数据：离线包卷只增不删；回滚不改卷内容（旧格式 store 可被旧代码忽略/读取，dev 全空无兼容负担）。

## 5. 注意事项

- 不跑 `./mogo up`（会按 .env 的 `*:latest` 拉错/覆盖全部服务）；始终显式 `*_IMAGE` + 单服务 `up -d --force-recreate`。
- 不 push；推送需用户显式指令（constitution）。
- 其他会话在途改动（observability / docs / session-log / QA 文档）不在本特性范围。

## 6. 实测经验（2026-11-17 实施回填）

### 6.1 定向 recreate 必须传**完整 IMAGE 变量集**
只给目标服务传 tag 不够：`docker compose up` 会沿依赖链检查 document-api /
sandbox-egress，若它们的 tag 仍取 `.env` 的 `*:latest`（本地无该镜像）会报
`No such image` 并中断（虽不破坏已运行容器，但目标服务也没起来）。
正确做法——目标服务用新 tag，其余依赖钉在运行中的实际 tag：

```bash
NEW=8e714c75; OLD=ba636c34; EGRESS=8ecaf61e; REG=127.0.0.1:8080/movo
MOGO_SANDBOX_MANAGER_IMAGE=$REG/sandbox-manager:$NEW \
MOGO_ADMIN_API_IMAGE=$REG/admin-api:$NEW \
MOGO_DSH_RUNTIME_HOST_IMAGE=$REG/dsh-runtime-host:$NEW \
MOGO_SANDBOX_SCRIPT_IMAGE=$REG/sandbox-script:$NEW \
MOGO_CHAT_API_IMAGE=$REG/chat-api:$OLD \
MOGO_DOCUMENT_API_IMAGE=$REG/document-parser:$OLD \
MOGO_DOCUMENT_WORKER_IMAGE=$REG/document-parser:$OLD \
MOGO_SANDBOX_EGRESS_IMAGE=$REG/sandbox-egress:$EGRESS \
MOGO_USER_WEB_IMAGE=$REG/user-web:$OLD \
MOGO_ADMIN_WEB_IMAGE=$REG/admin-web:$OLD \
MOGO_GATEWAY_IMAGE=$REG/gateway:$OLD \
MOGO_PULL_POLICY=never docker compose -f docker-compose.yml up -d \
  --pull never --no-build --force-recreate sandbox-manager admin-api dsh-runtime-host
```

### 6.2 卷首次创建为空——符合 SC-001 预期
`mogo_offline-packages` 卷首次挂载时无内容，`OfflinePackageStore()` 在首次 API
调用时才 mkdir 8 类子目录。空 store 导出应返回 200 + 仅含 manifest.json 的 zip。

### 6.3 验收结果（本轮实测）
- SC-001：空 store 导出 HTTP 200、`application/zip`、manifest.json 存在 ✅
- SC-002：`records=bad` → 400 + `Invalid preparation record selection`；不存在的
  32hex → 400 + `Preparation record was not found`（均非 503）✅
- SC-005：dsh-runtime 内 `packageManagerEnvironment()` 返回
  `store=/offline-packages/pnpm`、`cache=/offline-packages/pnpm-cache` ✅
- 单测：admin-api 导出代理 3/3、sandbox-manager 导出+收集 19/19、
  prepare_skill collect 3/3 ✅

### 6.4 端到端补强轮（2026-11-18 实测回填）

真实 Skill 准备（pip six==1.17.0 / apt hello / npm ms@2.1.3 三类声明，测试
bundle 置于 skill-cache 卷后经 `POST /v1/skill-environments` 真实 API 触发）
暴露并修复五处缺口：

1. **apt .deb 被 docker-clean 钩子删除**：基础镜像 `/etc/apt/apt.conf.d/docker-clean`
   装后即删 `/var/cache/apt/archives/*.deb`，原"副本落卷"逻辑恒为 no-op。
   修复：`prepare_skill.py` 用命令行 `-o Dir::Cache::archives=<卷>/apt-archives`
   （钩子只删默认路径，卷内不受影响；不写 apt.conf.d，commit 层不含配置）。
2. **npm TLS 信任**：egress 为纯 CONNECT 隧道（无 MITM）；Node 24 内置 Mozilla
   CA 库对 npmjs 与 npmmirror 证书链均报 `UNABLE_TO_VERIFY_LEAF_SIGNATURE`，
   而 pip（系统 CA 库）同主机正常。修复：准备容器 env 注入
   `NODE_OPTIONS=--use-system-ca`（镜像内实测 fetch 200）。
3. **TLS 错误不回退镜像源**：`retryable_failure` 增补证书校验类片段，
   cn 回退可达（修复前 global 失败即判死）。
4. **npm `_logs` 混入包源**：env `npm_config_logs_dir=/tmp/mogo-npm-logs`；
   `cache_files`/`export_to` 排除 `_logs`（记录与 zip 均不再含调试日志）。
5. **收集记录 baseImageId 口径**：原误用 commit 派生镜像 ID，改为基础脚本
   镜像 ID（与导出 manifest/import 身份校验一致）。

验收证据（tag：sandbox-manager=`b0bba2dc-062rec`、sandbox-script=`b0bba2dc-062apt`、
dsh-runtime-host=`1e5ac454`；均含未提交工作区改动，tag≠commit，提交后需按新
HEAD 重建对齐）：
- SC-003：两次真实准备均 ready（第二次 16s，缓存命中）；卷内 pip 10 / npm 4 /
  apt-archives 2 / apt-lists 13；kind=skill 记录 files=26、declared=
  {pip:[six==1.17.0], npm:[ms@2.1.3], apt:[hello]}；二次准备 apt
  `Need to get 0 B`、pip `Using cached`（离线复用生效）。
- SC-004：skill-deps 436MB vs 基础 432MB（差≈安装本体），≈40MB 缓存全在卷。
- 导出：`?records=<rid>` 与全量均 200 + zip（27 文件，30MB）；manifest
  baseImageId 嵌入、runtimeImageId 不要求（无插件包，条件校验对称）。
- 记录身份：r2 记录 baseImageId == `docker image inspect sandbox-script:b0bba2dc-062apt .Id`。
- 单测：sandbox-manager 64 passed / 4 failed（失败均为 mogo→movo 改名基线遗留，
  涉 test_deployment_status / test_docker_cleanup / test_docker_networks /
  test_skill_build_records 的 `movo.role` 断言，与本轮 diff 无交集）；
  prepare_skill collect 5/5。
- 测试数据留痕：skill-cache 两个验证 bundle（digest 492155f2… / e6ff02ff…）、
  对应 mogo-skill-deps 镜像与两条 kind=skill 记录为 dev 验证数据，未删除。
