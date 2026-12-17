# 2026-12-17 双端复测收尾：三条深链路由修复 + 模型配置修正 + admin-api SSE 死锁修复部署

- 幂等键: admin-web-route-redirect-model-config-adminapi-sse-fix-2026-12-17
- 日期: 2026-12-17

## 背景

用户要求用 admin/zhujunfeng 复测 admin-web/user-web 两端找问题（m02359），随后要求修三条深链路由、处理模型加载配置（m02745）。用户就模型处理范围选择「只改 MOGO 配置，不手动在 Unsloth 加载」（m02944）。

## 发现与处理

1. 三条 admin-web 深链空壳（/assets/skills、/assets/tools、/assets/connectors）：routes.ts 中 /assets children 写成绝对路径，被 Vue Router4 提升到根级。
   - 修复：apps/admin-web/src/router/routes.ts 加三条根级 redirect（/assets/skills→/skills 等，meta.hideInMenu），不改相对路径以保留菜单 key/push 与 LOCKED_KEYS。
   - 复测：三条深链均跳到正确页面（len 287/320/145），0 pageerror。
2. 对话报 "No model loaded"：根因 zhujunfeng 偏好 modelInstanceId 指向无 base_url 的伪模型，primary 超时后 fallback 到 Unsloth（模型未加载）。
   - 修复（仅改 MongoDB 配置，mogo_dev，非代码）：偏好 modelInstanceId 改指向真实 LFM2.5（01a210d9...1ffe1），version 7→8；8 个伪模型 status→inactive；真实 LFM2.5 is_default=True。
   - 复测：user-web 发对话正常返回，会话版本显示 unsloth/LFM2.5-24B-A2B-GGUF，无死锁。
3. admin-api SSE 死锁（本轮复测暴露）：复测时 admin-api 跳 /admin/setup「MongoDB 未就绪」，实为 CPU 99%——PayloadLimitMiddleware SSE 死锁，触发源为模型连通性测试 POST .../test/stream。上一轮 commit d49fa0ac 已修源码，但只重建了 chat-api 镜像，admin-api 仍跑旧镜像。
   - 处理：紧急 restart 恢复；构建 admin-api:59b09ff0-cpufix（源码含 body_sent/await receive/http.disconnect），force-recreate 替换容器。
   - 严谨验证：正确 token + 正确路径 POST /api/v1/models/instances/.../test/stream，SSE 返回真实输出，客户端断开后 CPU 从瞬时 18% 回落到 0.2~1.3%，health 200，死锁根除。

## 部署状态

- 运行镜像：chat-api:59b09ff0-cpufix / admin-api:59b09ff0-cpufix / admin-web:59b09ff0-routefix（均 healthy）。
- .env（gitignored）已对齐上述三个 tag，防下次 ./mogo up 回退。
- 数据库配置改动留在运行环境，未进 git。

## 观察项（未改，留待确认）

- .env 的 MOGO_EVAL_GATE_MODEL_INSTANCE_ID 指向本轮停用的伪模型 01a1e789...5cad4；eval gate 网关仅字符串透传该 ID、不查 status，且该伪模型本就 base_url 为空无法真正推理，属既有配置遗留，本轮不扩大范围。
- user-web 对话 CPU 采样有间歇峰值（66%/52%/49%），但对话完整返回且迅速回落，非死锁（死锁是持续 99% + 事件循环饿死）。

## 改动文件

- apps/admin-web/src/router/routes.ts（本轮唯一进 git 的代码改动）
- 本 session-log（新增独立文件，当日主 log 为他人未提交改动不碰）