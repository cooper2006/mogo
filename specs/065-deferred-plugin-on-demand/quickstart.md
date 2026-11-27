# Quickstart: 插件按需装载（065-deferred-plugin-on-demand）

**Feature**: `specs/065-deferred-plugin-on-demand/spec.md`

## 背景

升级前行为是全量 eager：所有 enabled 插件的运行时在会话首帧常驻。本特性引入运行模式 `runtime_mode = off | on_demand | forced`（`forced` 保留但按 off 处理，缺省 off，非法值 fail-closed 按 off）：

- `off`：与升级前逐字段一致（零回归硬约束）；
- `on_demand`：未显式选中的插件只发布工具契约，模型触发工具时惰性拉起，执行后回收；显式选中则该插件常驻。

## 变更摘要

| 项 | 要点 |
|---|---|
| R-1 | 控制面 `GET/PUT /v1/settings` 承载 `runtime_mode`（sandbox-manager），非法值 400 / fail-closed |
| R-2 | chat-api `execution_isolation/runtime_policy.py::uses_on_demand_runtime` —— 2s 超时 + `_confirmed` 单调缓存 + 查询失败返 `False` |
| R-3 | `dsh_runtime/profile/compiler.py::compile()` 三态分流（全 defer / 单选 eager / 关闭零回归）+ `runtime_placement` 标记 |
| R-4 | host 侧惰性编排：registry/tools + container pool + kernel + `/deferred-tool` 路由（仅 child 可用，宿主侧 404） |

## 快速验证

```bash
# 1) 控制面 + 策略 + 编译（chat-api）
cd services/chat-api
./.venv/bin/python -m pytest tests/dsh_runtime/test_runtime_policy.py tests/dsh_runtime/test_deferred_plugin_profile.py -q

# 2) 控制面 API（sandbox-manager；本地无 venv 时改用容器内执行）
cd ../sandbox-manager
python -m pytest tests/test_settings_api.py -q

# 3) host 惰性编排（Node 内建 test runner）
cd ../chat-api/dsh/runtime-host
node --test tests/deferred-plugin.test.mjs tests/dsh-version-lock.test.mjs
```

```bash
# 4) 本地栈：确认平台已开启按需模式（宿主根目录）
TOKEN=$(curl -s -X POST http://localhost:3000/askai-api/api/v1/auth/login \
  -H 'Content-Type: application/json' -d '{"username":"<user>","password":"<password>"}' \
  | python3 -c 'import sys,json;print(json.load(sys.stdin)["data"]["token"])')

curl -s "http://localhost:3000/askai-api/api/v1/me/capability-preferences" \
  -H "Authorization: Bearer $TOKEN" \
  | python3 -c 'import sys,json;print("runtimeMode =", json.load(sys.stdin)["data"]["catalog"]["runtimeMode"])'
# → runtimeMode = on_demand（2026-11-27 实测）
```

> **已知留白**：真实带 `toolContracts` 的插件惰性执行 / 复用 / 回收需已安装的契约插件，当前环境 5 个 enabled 插件均为旧安装（无契约数据），由 host 单测覆盖。sandbox-manager 在本地 compose 中没有宿主端口映射，控制面读写需经容器内或从 chat-api 侧（`catalog.runtimeMode`）观察。
