# 2026-12-30 离线包管理 403 修复

## offline-packages-system-operator-2026-12-30 恢复租户 system_admin 的系统运维访问

- 幂等键: `offline-packages-system-operator-2026-12-30`
- 现象: admin-web 系统运维「离线包管理」页报「无法读取离线包源」，控制台 `GET /api/v1/offline-packages` 403；deployment-status 的镜像导入导出、沙箱设置的排队上限接口同样使用 `get_system_operator`，一并受影响。
- 根因: 第 46 轮审计 `864c9ae9` 将 `services/admin-api/app/api/operations_access.py` 的 `get_system_operator` 收紧为 `get_current_platform_admin` + `platform_admin` + `__platform__`；但管理端前端路由守卫、菜单与 `docs/offline-bundle-system.md` 定义的「系统运维」是租户 `system_admin`，平台超管登录管理端会被重定向到平台控制台，无法进入这些页面。结果是任何身份都无法正常使用离线包管理。
- 修复: `get_system_operator` 恢复 `Depends(get_current_admin_user)` 且要求 `group_code == "system_admin"`（保留非系统运维 403 `system_operator_required`）；同步更新 `tests/test_round46_admin_privilege_boundaries.py` 回归测试。
- 验证: admin-api `tests/test_round46_admin_privilege_boundaries.py tests/test_round11_security_fixes.py` 11 passed；重建 admin-api 后真实登录 admin 账号请求 `GET /admin-api/api/v1/offline-packages` 返回 200。
- 边界: 仅修改 `operations_access.py` 与该回归测试，不修改并行会话在途文件。
