from __future__ import annotations

import asyncio

from app.dsh_runtime.events.repository import KernelEventRepository


class Inbox:
    def __init__(self, row):
        self.row = row
        self.query = None

    async def find_one(self, query, projection, *, sort):
        self.query = query
        assert projection == {"cursor": 1}
        assert sort == [("cursor", -1)]
        return self.row


