# 管理端「知识文档」菜单迁移到「知识库」分组（2026-12-25）

幂等键：admin-knowledge-documents-menu-migration-2026-12-25

## 需求

- 用户：把资源中心下的「知识文档」菜单迁移到「知识库」菜单下。
- 调整后 admin-web 侧栏「知识库」分组顺序为：知识文档、Wiki、知识图谱；资源中心不再展示知识文档。

## 改动

- `apps/admin-web/src/router/routes.ts`
  - 原 `/resources` 子路由 `knowledge/documents`（name `ResourceKnowledgeDocuments`）与 `knowledge/documents/:id`（name `ResourceKnowledgeDocumentDetail`）移除。
  - 规范路径回到 `/knowledge/documents`（name `KnowledgeDocuments`，`meta.menuGroup: 'knowledge'`）与 `/knowledge/documents/:id`（name `KnowledgeDocumentDetail`），与既有的 `/knowledge/wiki`、`/knowledge/graph` 同组同前缀。
  - 旧 `/resources/knowledge/documents` 保留重定向到 `/knowledge/documents`；旧详情 `/resources/knowledge/documents/:id` 用函数式重定向透传 params/query/hash。
  - 原因：Vue Router 4 的字符串 redirect 不替换 `:id` 占位符，会把字面量 `:id` 当作文档 id（实测 resolve 得到 `params.id === ":id"`），所以详情改用函数式 redirect。
  - 同时修复既有 bug：`KnowledgeDocumentPreviewPage.vue:845` 的返回列表按钮 `router.push({ name: 'KnowledgeDocuments' })` 在 054 改名后失效，路由名恢复后重新可用。
- `apps/admin-web/src/views/knowledge/KnowledgeDocumentsPage.vue`：`openDetail` 的路由名改为 `KnowledgeDocumentDetail`。
- `scripts/dev/adminweb_visual_probe.py`：VIEWS 中 knowledge 项从 ("资源中心", "知识文档") 改为 ("知识库", "知识文档")。
- 注：`specs/054-resource-center/spec.md`、`tasks.md` 为 054 的历史记录，未改。

## 验证

- 用 vite `createServer(...).ssrLoadModule` 载入 `src/router/routes.ts` + `menuCatalog.ts`，`vue-router` `createMemoryHistory` 实测 12 项断言全 PASS（`node --input-type=module` 临时脚本，无落盘）：
  - `/knowledge/documents` resolve name = KnowledgeDocuments、meta.menuGroup = knowledge。
  - 旧列表 URL 重定向到 `/knowledge/documents` 且保留 query（`?page=2`）。
  - 旧详情 `/resources/knowledge/documents/doc-123?chunkId=c1&pageNo=2#sec` 重定向到 `/knowledge/documents/doc-123?chunkId=c1&pageNo=2#sec`，name=KnowledgeDocumentDetail，params.id=doc-123。
  - 新详情 `/knowledge/documents/doc-9?chunkId=c9` 的 params.id=doc-9、query.chunkId=c9。
  - menuCatalog 的 `/knowledge/documents` 节点 parentKey=/knowledge-group；knowledge 组 children 顺序 ["/knowledge/documents","/knowledge/wiki","/knowledge/graph"]；/resources 下无 knowledge 子项。
- `apps/admin-web` 下 `./node_modules/.bin/vue-tsc --noEmit`：exit 0。
- `eslint src/router/routes.ts src/views/knowledge/KnowledgeDocumentsPage.vue`：0 新增问题；仅剩 1 个既有 error（KnowledgeDocumentsPage.vue:1710 reload complexity 16），`git show HEAD:` 同文件 lint 基线同样 1 error，非本轮引入。
- `python3 -m py_compile scripts/dev/adminweb_visual_probe.py`：通过。
- 全局 grep 确认旧路由名 `ResourceKnowledgeDocument*` 除历史 specs 文档外无代码引用。
