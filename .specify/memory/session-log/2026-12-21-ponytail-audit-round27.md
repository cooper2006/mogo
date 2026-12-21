# Ponytail Audit Round 27 — 配置清单 codeRef 行号漂移 + dist 门禁对齐

幂等键：ponytail-audit-round27-2026-12-21

## 范围
- 第26轮提交后跑全量门禁（make qa/check-common/check-pg-compat/check-web-parity/check-web-dist/check-sandbox-images）发现两类回归：
  1. make qa → deploy/cli/config-lint.sh --env all 失败 39 处（dev/staging/prod 各 13 处）：deploy/config/{dev,staging,prod}.yml 中 services.chat-api 的 13 条 codeRef 行号相对 services/chat-api/app/core/config.py 落后 2 行（此前 config.py 增加注释导致漂移），涉及 OPENAI_API_KEY/BASE_URL/MODEL、USE_AZURE/AZURE_OPENAI_ENDPOINT/AZURE_OPENAI_API_VERSION/AZURE_DEPLOYMENT_NAME、USE_QWEN/QWEN_API_KEY/QWEN_BASE_URL、USE_MULTIMODAL、MONGODB_URI/MONGODB_DB。
  2. make check-web-dist 失败：admin-web/user-web 的 dist 产物早于本轮修改的源码（gitignored 产物），构建镜像时会打进旧前端。

## 改动
- deploy/config/{dev,staging,prod}.yml：按 config.py 实际声明行校正上述 13 个 codeRef 行号（每个环境 13 处，共 39 处；仅行号，不改 key/env/默认值/必填等语义）。
- 重新 vite build apps/admin-web 与 apps/user-web 的 dist（不入库）。

## 验证
- bash deploy/cli/config-lint.sh --env all → OK（共校验 210 条配置条目，3 环境一致）。
- make qa → config-lint OK + config_drift.py --strict OK（210 条，3 环境无漂移）。
- make check-web-dist → error 0，skip 0，ok 2。
- make check-common → 38 groups OK；make check-pg-compat → OK；make check-web-parity → error 0 warn 0。
- make check-sandbox-images 仍 FAIL：runtime-image-matches-running（manager_env 59b09ff0 vs running 14f2f7d8）属另一会话 dsh-runtime-host rc.4 升级路线（见 2026-12-21-dsh-runtime-host-0.3.0-rc.4.md），非本轮代码问题，未擅自重建镜像/容器，留待该会话或运维按其 quickstart 处置。
