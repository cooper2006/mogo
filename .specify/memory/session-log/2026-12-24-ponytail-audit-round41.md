# 第41轮 ponytail-audit（2026-12-24）

幂等键：ponytail-audit-round41-2026-12-24
提交：见本轮 commit（fix(audit): 修复第41次审计前端会话与租户切换竞态问题）

## 缺陷（audit39-web2 报告，5 项，全部修复）

1. **admin-web stores/menuConfig.ts** —— load() 的幂等早退只看 this.loading，A 租户加载在途时切到 B 租户会被 :92 早退拦截，且 A 的 fetchMenuPlan 响应会写回 B 的 menu nodes；force=true 时同一 loading 也会重复请求。
   修法：模块级 loadEpoch 代次，load() 每次 ++loadEpoch；早退改为 this.loading && this.tenantKey === tenantKey && !force；await 后与 catch 内校验 epoch !== loadEpoch 则丢弃；finally 仅 epoch===loadEpoch 时置 loaded/loading。
2. **admin-web stores/auth.ts** —— initializeSession 的 SSO 换票与 fetchCurrentProfile 在途期间 logout()/login() 清空会话后，旧响应返回会把旧 profile 写回并 persist，导致登出后 profile 复活（含 isPlatformAdmin 误判）；logout() 的 logoutApi 在途期间若发生 clearSession，后续 return 会跳过 clearSession。
   修法：模块级 sessionEpoch 代次；clearSession/login 各自递增；initializeSession 全程携带 epoch 校验（换票后、profile 写入、catch、finally 三处），代次变化即放弃；把 profile 字段映射/401-403 清会话/收尾抽成 applyProfile/handleProfileFailure/finishInitialization 三个 action 降复杂度（原 initializeSession complexity 19→12，消除 no-unsafe-finally）。
3. **user-web composables/useComposerCapabilities.ts** —— reset() 仅清 inflight 标记，不取消在途 hydrate；旧 hydrate 完成后仍会把 A 会话的插件/知识库/技能/本体/memoryScopes 与 prefill 写进 B 会话身份目录，且 finally 无条件 loading=false 与旧 inflight 判据（按 key 匹配）都会误清。
   修法：模块内 hydrateEpoch 代次 + isCurrentHydrate(epoch) 闭包；五个 load* 全部接受 isCurrent 回调并在每个 await 后校验；runHydrate 开头 ++hydrateEpoch，首组与次组 await 后校验，finally 仅 isCurrent() 时 loading=false；hydrate() 去掉 await inflight.promise（切会话直接让旧在途失效），.finally 改按 promise 引用判空；reset() 递增 hydrateEpoch。
4. **user-web composables/useNetworkStatus.ts** —— 每个组件实例 onMounted 注册、onBeforeUnmount 用 (online as any)._cleanup 解绑，多实例互相覆盖 _cleanup，卸载 A 会把 B 的 online/offline 监听也删掉，A 的监听器永久泄漏。
   修法：改为 ensureSingleton 首次初始化时注册一次 window 级 online/offline 监听，删除实例级 onMounted/onBeforeUnmount 与 _cleanup 挂属性。
5. **user-web composables/useChatModels.ts** —— loadChatModels 无代次校验：切租户后旧租户 fetchChatModels 响应晚到会覆盖新租户的模型列表与 selectedModelId，catch/finally 也会污染新租户状态。
   修法：loadSeq 代次 + await 后校验 seq === loadSeq && tenantId === options.getTenantId()；catch/finally 同按代次收敛（仅当前代次才清 loading）。

## 验证

- user-web：vue-tsc 0 errors；eslint 14 errors 全部为其他会话在途文件的存量/在途问题（本轮 5 文件 0 error）；test:resource-switch-race 2 passed；test:desktop-workspace-summary 通过。
- admin-web：vue-tsc 0 errors；eslint 基线 23 error → 修复后 22 error（auth.ts initializeSession complexity 与 no-unsafe-finally 两个本轮新增已消除；menuConfig load complexity 因拆分保持未超基线，其余 20 个 error 与 HEAD 基线一致，均为存量）。
