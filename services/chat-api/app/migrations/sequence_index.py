"""Shared MongoDB contract for the per-session message sequence index."""

# 索引名保留历史拼写 ``main``：它是对外可见的稳定标识（运维脚本与既有
# 夹具按名字引用），改名会让存量环境与工具链同时失配。字段契约早已从
# ``main_id`` 迁到 ``tenant_id``，但名字保持不动。
UNIQUE_MESSAGE_SEQ_INDEX_NAME = "unique_main_session_seq"

# D7 审计修复：``session_id`` 随 hex32 ID 统一迁移（docs/id-unification-hex32-runbook.md）
# 从 ObjectId 变为 32 位十六进制**字符串**。生产库 mogo_dev 实查 6/6 条
# chat_messages 的 session_id 均为 string。过滤器若仍写 ``objectId``，
# partialFilterExpression 将匹配不到任何文档：唯一索引覆盖 0 条记录，
# 且 ``migrations/sequence_repair.py`` 的受影响会话查询恒为空 —— 重复序号
# 的运维修复工具在生产数据上彻底失效。
MESSAGE_SEQ_INDEX_FILTER = {
    "tenant_id": {"$type": "string"},
    "session_id": {"$type": "string"},
    "seq": {"$type": "int"},
}
MESSAGE_SEQ_INDEX_KEYS = [("tenant_id", 1), ("session_id", 1), ("seq", 1)]
