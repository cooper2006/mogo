# Tasks: user-web 会话级「对话 / 轨迹」双 tab（路线 C）

**Input**: Design documents from `specs/028-user-web-trajectory-tab/`
**Prerequisites**: plan.md, spec.md

## Phase 1: 状态层

- [x] T001 [US1] 在 `apps/user-web/src/composables/useChatRuntimeStore.ts` 的 `ChatRuntimePane` 类型新增 `activeView: 'chat' | 'trajectory'`；`createPane()` 初始化 `activeView: 'chat'`；新增 `setPaneView(key: string, view: 'chat' | 'trajectory')` 并在 `return` 中导出（`useChatRuntimeStore.ts:784-803`）

## Phase 2: 组件层

- [x] T002 [P] [US1] 新建 `apps/user-web/src/components/chat/ChatViewTabs.vue`：props `view`，emit `update:view`；两个 tab 按钮 + 选中态；文案 `t('chat.view.chat')` / `t('chat.view.trajectory')`
- [x] T003 [P] [US1] 新建 `apps/user-web/src/features/execution-v3/components/SessionTrajectoryView.vue`：props `messages`；过滤 assistant 消息，逐条 `ensureMessageExecutionV3(msg)` 渲染 `ExecutionViewV3`（纵向堆叠，标注轮次）；空态兜底；不绑定 `resolve-permission`
- [x] T004 [P] [US1] 在 `apps/user-web/src/locales/messages.ts` 新增 `'chat.view.chat'` 与 `'chat.view.trajectory'`（zh/en）

## Phase 3: 接线

- [x] T005 [US1] 修改 `apps/user-web/src/App.vue:2557-2562`：pane 容器改 `flex h-full w-full flex-col`；顶部挂 `<ChatViewTabs>`；内容区 `relative min-h-0 flex-1` 内用 `v-show` 切换 `ChatWindow` / `SessionTrajectoryView`；引入两个新组件
- [x] T006 [US3] 确认用 `v-show`（非 `v-if`）保持 ChatWindow 挂载，避免切换中断流式生成（FR-007）

## Phase 4: 测试与验证

- [x] T007 [P] 新建 `apps/user-web/tests/trajectory-view-tabs.test.ts`：覆盖 ① 默认视图为 chat；② `setPaneView` 按 pane 独立；③ 轨迹视图消息过滤与空态
- [x] T008 运行 `apps/user-web` 的类型检查与单测（`pnpm -C apps/user-web test` / `typecheck`），确认零回归（SC-002）
- [x] T009 目视验证：切 tab 不丢滚动、生成中切换不中断、多会话各自保持（quickstart.md）
- [x] T010 更新 `docs/WORK_LOG.md`（日期 + 做了什么 + 改了哪些文件 + 验证方式）

## 依赖

- T002/T003/T004 可并行（[P]）
- T005 依赖 T001、T002、T003
- T007 依赖 T001；T008 依赖全部实现项

## 提交纪律

- 只 `git add` 本特性文件（T001–T007 列出的路径），**不**用 `git add -A`
- 工作区存在其他会话在途改动（`apps/user-web/pnpm-lock.yaml`、`apps/user-web/tests/code-platform-contract.test.ts` 等），一律不碰

## Phase 5: 2026-12-09 增量——实时轨迹侧栏化（提交 `559defad` / `669bef2d`）

> 背景：用户反馈互斥 tab 下「边看回复边核对执行步骤」需来回切换；原型验证后确认改为常驻侧栏，保留 `--mg-*` 视觉语言与 `activeView` 契约。

- [x] T011 [US1] `App.vue` slot 渲染路径：对话 div 去掉 `v-show` 常驻挂载；轨迹改为 `.mg-trajectory-sidecar`（`absolute inset-0 z-10`，`lg:` 起 320px 右侧并排、对话让宽 `lg:w-[calc(100%-320px)]`），加侧栏头 + 关闭按钮 + token 化全局样式
- [x] T012 [US1] `AppChatPane.vue`（`AppChatPanes` 默认实现）同步 T011 结构，避免两条渲染路径漂移
- [x] T013 [US1] `ChatViewTabs.vue` 轨迹按钮改 toggle（再点 emit `'chat'`）；仅轨迹按钮按展开态切换 `trajectory_open/close` aria-label；保留 tablist / aria-selected 契约
- [x] T014 [FR-008] `messages.ts` 新增 `chat.view.trajectory_open/close` 双语；`tests/trajectory-view-tabs.test.ts` 更新为 sidecar 契约（对话常驻、轨迹 v-show 在外层 div、保留 async 组件无 v-show 保护），9/9 通过
- [x] T015 [SC-005] 滚动条优化（`669bef2d`）：侧栏 `max-width/padding` 用 `!important` 覆写 Tailwind `md:p-6`、`overflow-x: hidden` 消除横向溢出；`ChatWindow.vue` 消息容器加 `mg-thread-scroll`（默认透明、hover 显现）
- [x] T016 验证：`check_design_tokens.mjs --strict` 0 error/warn；`vue-tsc` exit 0；`test:trajectory-tabs` 9/9；`npm run build` 成功；Edge headless 真实账号（zhujunfeng / admin）实测开→合→再开、同屏布局、横向溢出 0

**增量纪律**：只暂存本轮 6 个文件（`App.vue` / `AppChatPane.vue` / `ChatViewTabs.vue` / `messages.ts` / `trajectory-view-tabs.test.ts` / `ChatWindow.vue`）；`docs/design-proposals/` 两份原型另行归档提交（`65c6528c`），不混入本特性。
