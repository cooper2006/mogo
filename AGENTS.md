# AGENTS.md — 代理操作规约

本文件是所有在本仓库（movo）内工作的编码代理（含 WorkBuddy、Claude Code、Copilot 等）必须遵守的操作规约。与 `.specify/memory/constitution.md` 的 "Agent Operating Rules" 节一致；如两者冲突，以本文件为准。

## 语言
- 默认使用简体中文回复；思考过程与反馈也用中文。
- 代码、命令、文件路径、标识符与技术术语保持原文，不翻译。

## 操作边界
- 只允许操作当前项目文件夹（movo 工作区内），不越出工作区。
- 禁止删除任何文件；需要移除时移入"待确认清单"而非删除。
- 需要确认的操作（不可逆、影响面大、涉及远端仓库）先问用户，不擅自执行。
- 无法判断归属/用途的文件放入"待确认清单"（`docs/pending-review/` 或等价位置），不要强行处理。

## 工作记录
- 每次实际修改后写入项目记忆库当日 session-log（带幂等键）；跨轮次仍有价值的结论按类型分流到 Pitfalls / Decisions / Conventions。
- 每轮只读取 `AGENTS.md`、项目记忆库的当日 session-log 和本轮相关文件。
- 不重复扫描整个项目，不重复读取无关文档。

## 改动纪律
- 只修改当前任务必要文件，不顺手重构、格式化、升级依赖或扩展功能。
- 已明确的低风险任务一次完成，减少重复确认和拆轮次。
- 测试只做本轮必要范围，未受影响模块不重复全量测试。
- 出错先定位原因，再做最小修改，不盲目重写。

## 并行会话与提交边界
同一工作区可能有多个代理会话（WorkBuddy、Claude Code、其他终端）同时在改代码，`git status` 里出现不属于本轮的改动是常态，不要把"工作区有改动"直接等同于"本轮的改动"。
- **开工前**：先 `git status --porcelain` 记下基线。若存在与本轮无关的未提交改动，默认视为其他会话的在途工作，不要回滚、不要覆盖、不要顺手格式化。
- **提交前**：再次 `git status`，只暂存本轮确认改过的文件（`git add <具体路径>`），不要用 `git add -A` / `git add .` 批量暂存——那会把其他会话未完成的改动一起提交。
- **不确定归属时**：不要提交也不要删除，先向用户确认。可用 `git log -S<符号>`、`git log -- <路径>` 判断某改动是否已有提交记录。
- **判断"某文件属于谁"不要只靠一次 grep**：按标题/关键词检索时，命中第一条就下结论容易漏掉同名条目（例如同一文档中出现两个同名轮次小节）。用行号定位并读上下文，必要时用 `grep -n` 列出全部命中再判断。
- **推荐**：长任务或需要隔离时，用 `git worktree add <路径> -b <分支>` 为每个会话开独立工作树，从根上避免互相污染；用完 `git worktree remove`。
- **提交范围有歧义时**：优先拆成多个提交（本轮改动一个、其他会话在途工作留待其自行提交），而不是合成一个说不清边界的大提交。

## 设计门禁
- 跨端（user-web / admin-web）新增共享组件必须同步登记到 `check_web_shared_parity.mjs` 的 `SHARED_PAIRS`，并跑 `check_web_shared_parity.mjs --strict` 确认双端一致。
- 新增设计令牌必须同时补齐浅/深两套取值（`tokens.css`），跑 `check_design_tokens.mjs --strict` 确认 0 error。
- 页面样式禁止硬编码十六进制色值（`#xxxxxx`）；使用 `var(--mg-*)` 语义类或 `.mg-*` 语义类。`check_design_tokens.mjs --strict` 已覆盖存量检查。
- 新增 `.vue` 文件在 user-web 中禁止使用 Tailwind 颜色类（`text-gray-*` / `bg-white` / `border-slate-*` 等），存量文件豁免；走 `src/styles/base.css` 的语义类或 `var(--mg-*)`。
- Naive UI 主题覆盖统一走 `theme/naive.ts` 的运行时 token 读取路径，禁止静态硬编码 hex 色值（参照已废弃的 `theme/naive-overrides.ts` 教训）。

## 远端仓库边界
- 只推送到 `cnb.cool/boncmogo/mogo`（`origin` remote；2026-11-16 由 `github.com/himovo/movo` 切换而来）。对 origin 的写操作必须显式征得用户同意。
