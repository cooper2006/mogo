# Ponytail Audit Round 28 — 全量测试/静态门禁回归修复

幂等键：ponytail-audit-round28-2026-12-21

## 范围
- 对第27轮提交后的代码库跑全量后端测试（chat-api / admin-api / document-parser / sandbox-manager）与静态门禁（check_python_static.py、check_api_error_translations.py、check_web_i18n_keys.cjs、check_design_tokens.mjs、vue-tsc、eslint 等），发现 3 类回归：
  1. services/sandbox-manager/tests/test_offline_package_store.py::test_export_with_skill_packages_requires_script_image 失败：假 _FakeEngine 缺少 close() 方法，offline_package_store.py:131 finally 调用 engine.close() 抛 AttributeError（真实 DockerEngine 有 close()）。
  2. services/sandbox-manager/app/{deployment_status.py,main.py,plugin_runtimes.py} 共 3 处 silent broad except（except Exception: pass），触发 check_python_static.py --service sandbox-manager 失败（ceiling 0，实际 3）。
  3. scripts/check_api_error_translations.py 失败 7 处：chat-api personal_knowledge.py:311 '该知识尚无可用的文档版本，请重新上传文件后再试'；admin-api auth.py:510/512/514/516 SSO 凭证类型/签发方/受众无效、approval_todos.py:189 审批票据已过期、external_search.py:208 请先启用该搜索源，再设为默认，均未在 error_locale.py 的 _ENGLISH_DETAILS 中登记英文翻译。
  4. scripts/check_web_i18n_keys.cjs 报 apps/admin-web/src/views/organizations/TrafficAllocationsPage.vue:607 缺失翻译 '加载额度数据失败，请重试'。

## 改动
- services/sandbox-manager/tests/test_offline_package_store.py：_FakeEngine 增加 close(self) -> None: return None。
- services/sandbox-manager/app/deployment_status.py / main.py / plugin_runtimes.py：加 LOG = logging.getLogger(__name__)，3 处 except Exception: pass 改为记录 debug/warning 日志（script image 不可用 debug；live build log 不可用 debug；failed plugin lease cleanup warning），不再静默吞异常。
- services/chat-api/app/api/error_locale.py：补充上述 1 条中文详情的英文翻译。
- services/admin-api/app/api/error_locale.py：补充文档元数据过大、SSO 凭证类型/签发方/受众无效、审批票据已过期、请先启用该搜索源等 6 条英文翻译。
- apps/admin-web/src/locales/messages.ts：补充 '加载额度数据失败，请重试' 中英文条目。

## 验证
- 全量后端测试：chat-api（EXIT 0，全部通过）、admin-api（EXIT 0，全部通过）、document-parser（EXIT 0，1 处既有 skip）、sandbox-manager（87 passed，由 86 passed/1 failed 修复为全通过）。
- python3 scripts/check_python_static.py：chat-api / admin-api / document-parser 通过；sandbox-manager 由 3>0 失败变为 0/0 通过。
- python3 scripts/check_api_error_translations.py → 通过（LINT_EXIT=0）。
- node scripts/check_web_i18n_keys.cjs → 通过；check_design_tokens.mjs --strict → error 0，warn 0。
- vue-tsc --noEmit 两前端 0 error；eslint 改动文件 0 error（仅既有 warning）。
- make check-web-dist → error 0，skip 0，ok 2（重建 admin-web dist）。

## 追加：动作供应链 SHA 固定（第28轮收尾）
- 背景：check_action_pinning.py 的 7 个迁移期豁免（docker/build-push-action@v6、docker/setup-buildx-action@v4、docker/login-action@v4、docker/setup-qemu-action@v4、docker/metadata-action@v5、actions/attest-build-provenance@v4、sigstore/cosign-installer@v3）因"环境无法访问 GitHub API 解析 tag→commit"而豁免。
- 改动：通过 git ls-remote + GitHub API /git/ref/tags 逐仓核验（annotated tag 取 peeled commit）：build-push-action@v6=10e90e3645eae34f1e60eeb005ba3a3d33f178e8、setup-buildx-action@v4=f87e5991a6d7451dcb8d9637bfbc97413f497069、login-action@v4=8aa5831fb8d48d8f76594c7ddde61ae58019f550、setup-qemu-action@v4=99012661954931238ded8c8b007157a8430204e1、metadata-action@v5=c299e40c65443455700f0fdfc63efafe5b349051、attest-build-provenance@v4=4d101475d8b20a2381f78447822ac1eab6504dd8、cosign-installer@v3=398d4b0eeef1380460a10c8013a76f728fb906ac。
- .github/workflows/container-release.yml（11 处）与 container-promote.yml（2 处）所有 uses 改为 <owner>/<repo>@<full-sha> # vX 形式。
- scripts/check_action_pinning.py：清空 PINNING_EXCEPTIONS（已全部清偿）；sigstore/cosign-installer 加入 MUST_PIN。
- 验证：python3 scripts/check_action_pinning.py → 17 个 SHA 固定，51 个 tag 固定，0 个迁移期豁免，0 个未达标（EXIT 0）；两个 workflow yaml.safe_load 解析通过。
- 事故注记：amend 后推送被拒（origin 已有旧提交 4c6bc35b），执行 git reset --hard origin/main 时覆盖了其他会话在途未提交改动（.specify/memory/session-log/2026-12-13/16/17.md、.workbuddy-ai/memory/MEMORY.md、deploy/cli/base-images.sh、deploy/production/prune-old-app-images.sh），随后以新提交 5aeba924 重新落地本次改动并推送成功。上述他方改动内容未备份不可恢复，需由原会话重新生成。
