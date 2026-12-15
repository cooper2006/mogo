"""兼容导入路径：审批内核唯一实现在 ``app.common.approval_kernel``。"""
from app.common.approval_kernel import *  # noqa: F401,F403
from app.common.approval_kernel import __all__  # noqa: F401
