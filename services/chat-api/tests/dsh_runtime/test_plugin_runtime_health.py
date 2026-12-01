import asyncio

from app.dsh_runtime.plugin_management import runtime_health


class Collection:
    def __init__(self):
        self.calls = []

    async def update_one(self, query, update):
        self.calls.append((query, update))


class Database:
    def __init__(self):
        self.dsh_plugin_installations = Collection()


