# 024 T033 — 统一研发/发布门禁入口。
#
# 把零散的 deploy/cli/* 与 scripts/* 收敛成一个入口，让 qa 门禁和发布前校验
# 不再靠人记住命令清单。本 Makefile 只做编排，不引入新检查逻辑。
#
# 常用入口：
#   make qa              # 配置漂移门禁（config-lint + config-drift）
#   make release-verify   # 发布前校验（镜像 digest + 运行态漂移）
#   make drift           # 运行态漂移检查（需要 docker）
#   make check-common    # common.py vendored 一致性
#   make clean-old-images # 删除旧 tag 的应用镜像（保留 .env 当前 tag）
#   make lint            # config-lint 单独跑
#
# 约定：所有目标退出码即门禁结论；-j 并行只在安全时开启。

PYTHON ?= python3
NODE   ?= node
SHELL  ?= /bin/bash
.SHELLFLAGS := -eo pipefail -c

.PHONY: help qa release-verify drift lint check-common check-web-parity check-web-dist compose-config clean clean-old-images

help: ## 打印可用目标
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk -F ':.*?## ' '{printf "  %-16s %s\n", $$1, $$2}'

qa: ## 配置漂移门禁：清单×代码双向一致性 + 深度漂移扫描
	bash deploy/cli/config-lint.sh --env all
	$(PYTHON) scripts/config_drift.py --strict

release-verify: ## 发布前校验：镜像 digest 固定 + 运行态漂移
	$(PYTHON) scripts/verify_release_artifact.py
	bash deploy/cli/drift-check.sh

drift: ## 运行态漂移检查（依赖 docker；compose 栈停机时按 SKIP 处理）
	bash deploy/cli/drift-check.sh

lint: ## 清单键×代码读取点双向一致性
	bash deploy/cli/config-lint.sh --env all

check-common: ## common.py vendored 一致性校验
	$(PYTHON) scripts/check_common_sync.py

check-pg-compat: ## 057 兼容层能力清单：聚合阶段 + cursor 方法双维度扫描
	$(PYTHON) scripts/check_pg_compat_pipeline_stages.py
	$(PYTHON) scripts/check_pg_compat_cursor_methods.py

check-sandbox-images: ## 062 T021：sandbox-manager 镜像 tag 与运行栈对齐机检
	$(PYTHON) scripts/check_sandbox_image_alignment.py

check-web-parity: ## 两前端同源文件一致性（分页/动作按钮/图标映射等 8 组必须逐字节相同）
	$(NODE) scripts/check_web_shared_parity.mjs --strict

check-web-dist: ## 前端产物新鲜度：dist 落后于源码时失败（PREBUILT_DIST 会打进旧前端）
	$(NODE) scripts/check_web_dist_fresh.mjs

env-sync-tag: ## 把 .env 的 MOGO_*_IMAGE tag 对齐到运行栈（默认）或 git HEAD
	bash scripts/sync_env_image_tags.sh --from-running

clean-old-images: ## 删除旧 tag 的应用镜像（保留 .env 指向的那一套）
	bash scripts/clean_old_images.sh

compose-config: ## compose 语法校验
	docker compose -f docker-compose.yml config --quiet

clean: ## 清理脚本 __pycache__
	rm -rf scripts/__pycache__
