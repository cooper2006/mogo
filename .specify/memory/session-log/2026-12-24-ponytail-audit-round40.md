# 第40轮 ponytail-audit 审计修复 session-log

## 幂等键
ponytail-audit-round40-2026-12-24

## 范围
第40轮审计（基线 HEAD 160a778b）。修复 audit35-web 报告遗留的 2 个前端资源/记录切换竞态：SkillFeedbackPanel.vue 的旧资源讨论与点赞响应覆盖新资源，MemoryDetailDrawer.vue 的旧记忆详情响应覆盖新记忆全文。

## 改动
- apps/user-web/src/components/skills/SkillFeedbackPanel.vue：引入 loadSeq，load() 在 await fetchFeedback 后校验序号与 resourceType/resourceId 未变才更新 thread 与通知；catch/finally 按序号收敛；send()/likeSkill()/likeComment()/remove() 在 await 后校验 resourceId（及 resourceType）未变；watch([resourceType, resourceId]) 递增 loadSeq 并重置 loading/loadingMore/sending/thread/高亮与未读计数后重新加载。
- apps/admin-web/src/views/memories/MemoryDetailDrawer.vue：引入 requestSeq，watch 回调递增序号并在 await fetchAdminMemory 后校验 seq === requestSeq && props.show && props.record?.memory_id === id 才写入 full/loadError。
- apps/user-web/tests/resource-switch-race.test.ts：新增 2 个源码契约回归测试，防止序号与资源校验被移除。
- apps/user-web/package.json：新增 test:resource-switch-race script。

## 验证
- apps/user-web：npm run typecheck 0、npm run lint 0 errors、npm run test:resource-switch-race 2 passed、npm run test:desktop-workspace-summary 通过。
- apps/admin-web：npm run typecheck 0、npm run lint 7 errors 均为存量。
- 基线 git status 仅 6 个其他会话 untracked，本轮未触碰。

## 下一轮待修输入（audit39-web2 只读报告，5 个确定性缺陷）
1) apps/admin-web/src/stores/menuConfig.ts:91-115 + composables/useMenuOptions.ts:143-156：loading 时 load(B) 直接 return，A 的 fetchMenuPlan 响应写回导致跨租户菜单覆盖且永久不重载；加 requestedTenantKey/loadEpoch 或 pending 重载。
2) apps/admin-web/src/stores/auth.ts:81-150：initializeSession await fetchCurrentProfile 期间并发 logout 时旧 profile 复活并污染 localStorage（含 isPlatformAdmin 误判）；加 sessionEpoch 并在 await 后校验 token/代次。
3) apps/user-web/src/composables/useComposerCapabilities.ts:303-378：reset() 不取消在途 runHydrate，切换用户/租户后旧身份目录与 prefill 污染新身份；加 hydrateEpoch 并在各 await 后校验。
4) apps/user-web/src/composables/useNetworkStatus.ts:9-39：多实例挂载覆盖共享 _cleanup，卸载 A 移除 B 的监听器且 A 监听器泄漏；模块级只注册一次监听。
5) apps/user-web/src/composables/useChatModels.ts:27-52：切换租户时旧租户模型列表与 selectedModelId 覆盖新租户；加 loadSeq 与 tenantId 校验。
