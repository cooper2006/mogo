"""管理端令牌的显式类型与受众声明。

``decode_access_token`` 与 SSO 票据校验必须使用互不兼容的 claims 组合；
仅凭 HMAC 签名相同不得跨用途使用。
"""

ADMIN_ACCESS_TOKEN_TYPE = "mogo-admin-access"
ADMIN_ACCESS_TOKEN_ISSUER = "mogo-admin-api"
ADMIN_ACCESS_TOKEN_AUDIENCE = "mogo-admin-api"

ADMIN_SSO_TICKET_TYPE = "mogo-admin-sso-ticket"
ADMIN_SSO_TICKET_ISSUER = "mogo-chat-api"
ADMIN_SSO_TICKET_AUDIENCE = "mogo-admin-api"

PORTAL_SSO_TICKET_TYPE = "mogo-portal-sso-ticket"
PORTAL_SSO_TICKET_ISSUER = "mogo-chat-api"
PORTAL_SSO_TICKET_AUDIENCE = "mogo-chat-api"

REFRESH_TOKEN_TYPE = "refresh"
REFRESH_TOKEN_ISSUER = "mogo-admin-api"
REFRESH_TOKEN_AUDIENCE = "mogo-admin-refresh"
MFA_PENDING_TOKEN_TYPE = "mogo-admin-mfa-pending"
MFA_PENDING_TOKEN_ISSUER = "mogo-admin-api"
MFA_PENDING_TOKEN_AUDIENCE = "mogo-admin-mfa"
