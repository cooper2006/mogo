"""Preserve immutable profile wire shapes across optional schema additions."""

from __future__ import annotations

from .models import RuntimeProfileSnapshot


def snapshot_document(snapshot: RuntimeProfileSnapshot) -> dict:
    exclude: set[str] = set()
    if not snapshot.plugins:
        exclude.update({"plugins", "plugin_versions"})
    if not snapshot.deferred_plugins:
        # Legacy snapshots have no deferred section; omitting the empty value
        # keeps the persisted shape (and content hash) field-for-field stable.
        exclude.update({"deferred_plugins", "runtime_placement"})
    document = snapshot.model_dump(mode="json", exclude=exclude or None)
    if not snapshot.agent_name:
        from .compiler import ModelProfileCompiler

        candidate = {key: value for key, value in document.items() if key not in {"agent_name", "content_hash", "profile_version"}}
        if ModelProfileCompiler.content_hash(candidate) == snapshot.content_hash:
            document.pop("agent_name", None)
    return document
