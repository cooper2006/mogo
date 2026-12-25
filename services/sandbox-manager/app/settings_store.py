"""Persistent administrator settings for the sandbox manager."""

from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4


RUNTIME_MODES = frozenset({"off", "on_demand", "forced"})


class SettingsStore:
    def __init__(self, root: Path, *, legacy_root: Path | None = None) -> None:
        self.path = root / "sandbox-settings.json"
        self.legacy_path = legacy_root / "sandbox-settings.json" if legacy_root else None

    def _read(self) -> dict[str, object]:
        source = self.path if self.path.exists() else self.legacy_path
        if source is None or not source.exists():
            return {}
        data = json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid sandbox settings document")
        return data


    def max_pending(self, default: int) -> int:
        data = self._read()
        if "max_pending" not in data:
            return default
        value = data["max_pending"]
        if not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError("Invalid sandbox pending queue setting")
        return value

    def runtime_mode(self, default: str = "off") -> str:
        """Read the runtime placement mode, failing closed to ``default``.

        An out-of-domain persisted value (older build, manual edit) is treated
        exactly like a missing one so a bad setting can never turn on deferred
        plugin placement by accident.
        """
        value = self._read().get("runtime_mode")
        return value if isinstance(value, str) and value in RUNTIME_MODES else default

    def _save(self, **changes: object) -> None:
        # Merge instead of replacing: max_pending and runtime_mode share one
        # file and updating either must never drop the other.
        data = self._read()
        data.update(changes)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as stream:
                os.chmod(temporary, 0o600)
                json.dump(data, stream)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def save_max_pending(self, value: int) -> None:
        if not isinstance(value, int) or not 0 <= value <= 100:
            raise ValueError("Invalid sandbox pending queue setting")
        self._save(max_pending=value)

    def save_runtime_mode(self, value: str) -> None:
        if value not in RUNTIME_MODES:
            raise ValueError("Invalid runtime mode setting")
        self._save(runtime_mode=value)
