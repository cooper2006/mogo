"""签发票据的显式类型与受众声明。

仅签名密钥相同不代表票据可互换；所有 JWT-like 票据必须同时携带
``typ`` / ``iss`` / ``aud``，由接收端强制校验，避免 SSO 票据被当作
admin access token 或终端用户会话票据使用。
"""

ADMIN_SSO_TICKET_TYPE = "mogo-admin-sso-ticket"
ADMIN_SSO_TICKET_ISSUER = "mogo-chat-api"
ADMIN_SSO_TICKET_AUDIENCE = "mogo-admin-api"

PORTAL_SSO_TICKET_TYPE = "mogo-portal-sso-ticket"
PORTAL_SSO_TICKET_ISSUER = "mogo-chat-api"
PORTAL_SSO_TICKET_AUDIENCE = "mogo-chat-api"
