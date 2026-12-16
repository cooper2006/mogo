from __future__ import annotations

import json
import urllib.request
from typing import Any

from app.common.http_limits import open_no_redirect_url, read_bounded
from app.domain.jobs import validate_callback_url


def post_callback(callback_url: str, callback_token: str, payload: dict[str, Any]) -> None:
    validate_callback_url(callback_url)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        callback_url,
        data=data,
        headers={
            "Authorization": f"Bearer {callback_token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with open_no_redirect_url(request, timeout=30) as response:
        read_bounded(response)
