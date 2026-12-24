# 第35轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round35-2026-12-24

## 范围
第35轮审计（基线 HEAD 72991256）。三路只读审计子代理并行覆盖 chat-api、admin-api/document-parser、user-web/admin-web；本轮先修复前端 3 个确定性竞态缺陷（按 correct/safe 排序）：旧预检失败污染新一轮对话、知识详情弹窗乱序响应导致写操作发错资源、工具编辑页路由切换乱序导致保存写回错误工具。

## 改动
- apps/user-web/src/composables/useChatRuntimeStore.ts：pushSendFailure 增加 operationId 参数并在入口校验 pane.operationId === operationId，与成功路径一致；checkSendQuota / prepareSendAttachments 的 catch 均传入 operationId，阻止停止/重发后的旧额度或附件失败消息污染新轮次并清掉新轮次凭据。
- apps/user-web/src/components/knowledge/KnowledgeDetail.vue：load 捕获 item 与递增 loadSeq，await 后校验 props.item?.id 与序号再赋值；抽出 fetchCurrentKnowledge 保持 load 复杂度在 lint 阈值内；loadGrants 按 knowledge.id 与 grantsSeq 校验，watch 切换 show/item 时递增序号并清空 knowledge/grants，避免旧响应覆盖新弹窗并使替换文件/授权/重新学习写到错误知识。
- apps/admin-web/src/views/tools/ToolEditPage.vue：loadTool 递增 loadToolSeq，await fetchTool 后校验序号与 route.params.id 再 applyLoadedTool，catch/finally 同样按序号收敛，避免直接路由切换时把 A 的表单与 toolId 写回 B 页面并保存到 A。
- apps/user-web/tests/chat-cancellation-contract.test.ts：新增 pushSendFailure 的 operationId 校验契约断言。

## 验证
- apps/user-web：vue-tsc --noEmit 0；eslint 改动文件 0 errors（89 warnings 存量）；npm run test:chat-cancellation 8 passed。
- apps/admin-web：vue-tsc --noEmit 0；eslint 改动文件仅存量 no-useless-assignment（1661 行，未触及）。
- 基线 git status 仅 6 个其他会话 untracked，本轮未触碰。
