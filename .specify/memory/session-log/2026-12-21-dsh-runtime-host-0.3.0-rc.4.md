# 2026-12-21 dsh-runtime-host 升级到 0.3.0-rc.4

- 幂等键: dsh-runtime-host-0.3.0-rc.4-2026-12-21
- 日期: 2026-12-21

## 背景

用户要求把 dsh-runtime-host 的内核列车从 0.3.0-rc.3 升级到 0.3.0-rc.4。按 2026-12-17 rc.3 升级范式同步版本声明、锁文件、SBOM、兼容矩阵和离线 store，并做构建与 health 验证；随后按用户授权同步刷新介绍页、提交推送 origin main 并部署本地运行栈。

## 改动

- 版本声明（11 个受版本控制文件，含介绍页）：
  - `README.md`、`README.zh-CN.md`、`docker-compose.yml`：release train 改为 0.3.0-rc.4。
  - `services/chat-api/dsh/runtime-host/package.json`：40 个 `@deepseek-ai/dsh*` 包钉版改为 0.3.0-rc.4；cordis 4.2.1、group 1.2.1、timer 1.3.1 不变。
  - `services/chat-api/dsh/runtime-host/pnpm-workspace.yaml`：380 条白名单在保留 rc.2/rc.3 的同时追加 rc.4；2 条注释同步。
  - `services/chat-api/dsh/runtime-host/src/host-protocol.mjs`：握手字面量改为 0.3.0-rc.4。
  - `services/chat-api/dsh/runtime-host/pnpm-lock.yaml`：按 npmmirror 重新解析，rc.4 3737 处、rc.3 0 处；供应链策略校验通过。
  - `services/chat-api/dsh/sbom.cdx.json`：重新生成，rc.4 1137 处、rc.3 0 处。
  - `services/chat-api/dsh/versions.lock`：release_train/policy/artifact 同步；rc.4 tarball integrity=`sha512-oFCpk2UMNSwwVECCq7HIbOD7zwg7z9CXkaDKXhUd00AdsE7fG6WFd4P32AN+qmO+uwvloK5QqHMReu1823p37Q==`，shasum=`d8f8a28fb7d7534d44f9ef921933a0e2c9f68b28`。
  - `services/chat-api/dsh/compatibility-matrix.yaml`：rc.4 置为 production/active，rc.3 降为 rollback 并把 `source_ref` 固定到不可变升级 commit `59b09ff0980ae98a6f3c0877554681b4166b4ff0`，rc.2 仍为 approved_rollback_target。
  - `docs/intro-v4.html`：两处 DSH 0.3.0-rc.3 改为 0.3.0-rc.4（S6 批次说明、S12 v0.2.13 条目）。
- 离线 store：
  - `services/chat-api/dsh/runtime-host/pnpm-store-bundle.tar.gz` 已单包重打，sha256=`6178071b250be026f3d748ef70e8ef6dc05c15ef015feafc90bb6256e2f3b877`。
  - 该文件被 `.gitignore:447` 忽略且不在 HEAD，仅本地构建产物；admin/user bundle 未动。
- 提交与推送：
  - 代码与介绍页提交 `14f2f7d8 chore(dsh): 升级 runtime-host 到 0.3.0-rc.4`，已推送 `origin main`（`62b631c2..14f2f7d8`）。
  - 本会话日志单独提交推送。
- 运行栈部署：
  - `.env:21` 由 `localhost:5001/dsh-runtime-host:900d8dcc` 改为 `localhost:5000/dsh-runtime-host:14f2f7d8`（仅 sed 单行替换）。
  - 镜像用 `docker --context=kiri buildx build --builder kiri-build --network=none --platform linux/arm64 --load` 构建，tag `localhost:5000/dsh-runtime-host:14f2f7d8`。
  - 仅重建 `dsh-runtime-host`：`COMPOSE_PROFILES=dev,sandbox docker --context=kiri compose -f docker-compose.yml up -d --no-deps --no-build dsh-runtime-host`。

## 验证

- npm 镜像查询：43 个 `@deepseek-ai` 直接依赖全部存在 0.3.0-rc.4。
- `pnpm install --lockfile-only`：lockfile 通过 798 条供应链策略校验。
- 静态门禁：`check_dsh_upgrade_contract.py`、`check_dsh_supply_chain.py`、`check_dsh_native_code_boundary.py`、`check_dsh_legacy_runtime_boundary.py` 全通过。
- `tests/dsh_runtime/test_dsh_upgrade_contract.py`：4 passed。
- runtime-host `pnpm test`：202 passed / 9 failed，失败数与既有基线一致；本轮未改测试或业务源码，仅版本字面量与依赖图变更。
- 离线构建：`DSH Runtime installed version: 0.3.0-rc.4`，`dsh-web-frontend dist` 与 `dsh CLI` 均校验通过。
- health smoke：`/health` 返回 `ok:true`、`version=0.3.0-rc.4`、`lockedVersion=0.3.0-rc.4`、`state=ready`；临时容器已移除。
- 部署后验证：`mogo-dsh-runtime-host-1` healthy，镜像 `localhost:5000/dsh-runtime-host:14f2f7d8`；带 bearer token 的 `/health` 返回 200 与 `version/lockedVersion=0.3.0-rc.4`。`mogo-chat-api-1`（`900d8dcc`）与 `mogo-admin-api-1`（`62b631c2`）仍 healthy，未被重建。

## 未做

- 未改 `CHANGELOG.md`；未打 tag；未推送 bonc/mogo 等其他远端。
- 未触碰其他会话未提交改动（含 `.aider-desk/`、`.rpi/`、2026-12-13/16/17/18 session-log、`.workbuddy-ai/memory/MEMORY.md`、`deploy/cli/base-images.sh`、`deploy/production/prune-old-app-images.sh`）。
- 未清理本地 `rc4-smoke` 临时镜像；不影响运行栈。
