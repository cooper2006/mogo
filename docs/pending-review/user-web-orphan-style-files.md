# user-web 孤儿样式文件归档说明（零引用）

- **归档时间**：2026-12-10
- **来源**：`apps/user-web/src/components/`
- **归档原因**：全仓零引用，从未被加载，属死代码；按 `AGENTS.md`「禁止删除文件，需移除时移入待确认清单」处置，不删除（`git mv` 保留历史）。

## 零引用证据

```bash
grep -rn "MySkillConfigPageShell\|MyToolsPageStyles1\|MyToolsPageStyles2" apps/user-web/ --include=* -l \
  | grep -v node_modules
# → 无输出

grep -n '@import' apps/user-web/src/styles.css apps/user-web/src/main.ts
# → 无输出（也没有被任何 <style src="..."> 或 @import 引入）
```

三个文件既没有被 `<style src="...">` 引用，也没有被 `main.ts` / `styles.css` 以 `@import` 引入，因此其中的规则从未参与渲染。

## 为什么值得归档

它们长期承载与 `styles/base.css` 重复的卡面定义，是「同一张卡片三套外观」的直接来源：

- `MySkillConfigPageShell.css`：`.shell-card` / `.shell-panel` 用 `border: 1px solid #e4eaf5`、`background: #fff`（硬编码），在深色主题下会是白底。
- `MyToolsPageStyles1.css`：`.shell-card` 用 `border-radius: 14px`、`#e6ebf5`、`var(--mg-shadow-raised)`。
- `MyToolsPageStyles2.css`：`.metric-card` 用 `#fff`、`#e6ebf5`、`var(--mg-shadow-raised)`。

`2026-12-10` 的收敛已把卡面统一到 `styles/base.css` 的 `.shell-card` / `.list-card` / `.metric-card`。由于这些文件从未加载，归档它们不影响任何页面视觉；同时消除了「改卡片要改三处」的误判风险。

## 如果确认不再需要

可直接删除。若某个样式块其实仍需要，正确落点是 `styles/base.css`（用 `--mg-*` 令牌）或对应 `.vue` 的 scoped 样式，而不是恢复独立 CSS 文件。
