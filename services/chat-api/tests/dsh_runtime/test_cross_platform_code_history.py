from __future__ import annotations

import asyncio

import pytest

from app.dsh_runtime.chat_service import DshChatService


class _Conversations:
    async def owned(self, conversation_id, **_scope):
        return {"_id": conversation_id}


class _Bindings:
    async def current(self, conversation_id, **_scope):
        return {
            "conversation_id": conversation_id,
            "execution_location": "desktop",
            "preset_id": "code",
        }


class _Coordinator:
    def __init__(self):
        self.restored = False

    async def restore(self, _binding):
        self.restored = True
        raise AssertionError("server must not restore a desktop Code binding")


