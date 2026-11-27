# Quickstart: 会话能力偏好（066-session-capability-preferences）

**Feature**: `specs/066-session-capability-preferences/spec.md`

## 背景

普通用户的**跨会话能力偏好层**，八段：技能、插件常用集合与插件执行模式、知识库默认范围与问答模式、记忆范围与自动沉淀开关、默认数字员工、默认模型、工具减法项、本体使用范围。三层写入语义：「本次（本轮，不落盘）/ 本会话（会话基线）/ 我的默认（偏好）」。

**合并只能收窄**：技能与插件复用既有 catalog 可见性，本体复用 `visible_ontology_ids`，工具只允许减法。

## 变更摘要

| 项 | 要点 |
|---|---|
| R-1 | `GET/PUT /api/v1/me/capability-preferences`：八段 + 能力目录 + 失效标记 + `runtimeMode`；`version` 乐观锁，冲突 409 |
| R-2 | 会话创建时物化 `capability_baseline`（含 `source_version` 与限长 `history`）；`GET/PUT /sessions/{id}/capability-baseline` + `rollback` / `from-preferences` / `promote` |
| R-3 | 创建期注入：默认模型 / 知识库与问答模式 / 默认数字员工（请求未指定时由服务端解析） |
| R-4 | user-web `/preferences` 页（入口在账号菜单），含失效标记与「平台未开启按需加载」提示 |

## 快速验证

```bash
# 单测（11 个文件 / 111 项，含 067 的轮级选择用例）
cd services/chat-api
./.venv/bin/python -m pytest tests/capability_preferences -q

# 前端类型与构建
cd ../../apps/user-web
./node_modules/.bin/vue-tsc --noEmit
./node_modules/.bin/vite build
```

```bash
# 端到端（本地栈 + 真实账号）
TOKEN=$(curl -s -X POST http://localhost:3000/askai-api/api/v1/auth/login \
  -H 'Content-Type: application/json' -d '{"username":"<user>","password":"<password>"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["data"]["token"])')
USERID=<登录返回的 profile.userId>

# 1) 读偏好：记下 version 与八段内容
curl -s http://localhost:3000/askai-api/api/v1/me/capability-preferences \
  -H "Authorization: Bearer $TOKEN"

# 2) 写偏好：PUT 整文档 + version（乐观锁），body = {"version": N, "preferences": {...}}

# 3) 新建会话并查看基线物化结果
SID=$(curl -s -X POST "http://localhost:3000/askai-api/api/v1/sessions?userId=$USERID" \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d "{\"user_id\":\"$USERID\",\"title\":\"pref-check\"}" \
  | python3 -c 'import sys,json;d=json.load(sys.stdin)["data"];print(d.get("sessionId") or d.get("id"))')

curl -s "http://localhost:3000/askai-api/api/v1/sessions/$SID/capability-baseline?userId=$USERID" \
  -H "Authorization: Bearer $TOKEN"
# → exists=true；sourceVersion 与偏好 version 一致；八段逐字段相等
```

页面侧：`http://localhost:3000/preferences` 保存后新建会话，**模型 / 数字员工 / 内部知识开关 / 技能 chip** 应按偏好预填（FR-027 客户端部分由 067 T-015 补齐，commit `504b8c7e`；实测模型由 `unsloth/LFM2.5-24B-A2B-GGUF` 变为偏好默认 `lmd/deepseek-v4.1-flash`）。

> **已知留白**：知识库与技能的权威可见性校验不在 chat-api（权威源在 admin-api / 知识库服务），口径为「客户端按可见集合过滤 + 服务端结构校验」（见 `tasks.md` T-014）。
