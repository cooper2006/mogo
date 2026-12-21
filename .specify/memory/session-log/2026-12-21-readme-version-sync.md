# 2026-12-21 README 版本行同步到 0.2.13

- 幂等键: readme-version-sync-0.2.13-2026-12-21
- 日期: 2026-12-21

## 背景

上一轮 DSH rc.4 升级按要求未改版本行；用户指出 `README.zh-CN.md:36` 仍写 `0.2.12`，并要求同步。核对后发现 `README.md:54` 同样陈旧，用户确认两个 README 一并同步。

## 改动

- `README.md:54`：`currently at release **0.2.12**` → `**0.2.13**`。
- `README.zh-CN.md:36`：`当前版本 **0.2.12**` → `**0.2.13**`。
- 两文件各仅 1 处 `0.2.12`，各改 1 行；未动其他内容。

## 依据

- `CHANGELOG.md` 最新发布节为 `v0.2.13 - 2026-12-18`。
- 代码版本常量均为 `0.2.13`：`services/admin-api/app/main.py:152`、`services/admin-api/pyproject.toml:3`、`services/chat-api/app/main.py:69`、`services/chat-api/pyproject.toml:3`、`services/chat-api/app/services/mcp_streamable_http.py:24`、`services/document-parser/app/main.py:31`。

## 验证

- 编辑前 `grep -c '0\.2\.12'` 两文件各 1；编辑后复核应各 0。
- 未触碰 `.env`、运行栈或其他会话未提交改动。

## 未做

- 未改 `CHANGELOG.md`；未打 tag；未推送 bonc/mogo 等其他远端。
