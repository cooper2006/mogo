# MetricCard.vue 归档说明（零引用）

- **归档时间**：2026-12-10
- **原路径**：`apps/admin-web/src/components/MetricCard.vue`（现位于本目录，`git mv` 保留历史）
- **归档原因**：全仓零引用，属死代码；按 `AGENTS.md`「禁止删除文件，需移除时移入待确认清单」处置，不删除。

## 零引用证据

```bash
grep -rn "MetricCard" apps/admin-web/src apps/user-web/src --include=*.vue --include=*.ts \
  | grep -E "import|from '@/components|<MetricCard"
# → 无输出（NO_IMPORT）
```

唯一同名命中是 `views/organizations/TrafficAllocationsPage.vue` 内的 TS 接口 `MetricCard`，与组件无关。

## 与 user-web 的关系

`apps/user-web` 从来没有 `MetricCard` 组件；user 端的指标卡一律是裸 `div.metric-card`（样式由 `styles/base.css` 提供，见下）。

## 如果以后要真正落地指标卡组件

2026-12-10 的收敛已经把指标卡外观统一到 `styles/base.css`：

```css
.metric-card {
  background: var(--mg-bg-surface);
  border: 1px solid var(--mg-border);
  border-radius: var(--mg-radius-md);
  box-shadow: var(--mg-shadow-xs);
}
```

页面只保留布局（`padding` / `min-height` / `display: grid` / `gap`）。因此若要组件化，正确做法是基于这套卡面新建一个**两端共用且真正被引用**的组件，而不是复活本文件（本文件自带一份独立的 scoped 样式，会与 base.css 形成第二个来源）。
