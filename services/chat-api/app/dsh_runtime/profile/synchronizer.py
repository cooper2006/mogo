"""Turn-boundary Runtime Profile synchronization for long-lived Conversations."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from app.capability_preferences.placement import plugin_placement
from app.capability_preferences.effective import disabled_tools
from app.dsh_runtime.profile.service import RuntimeProfilePublisher
from app.dsh_runtime.runtime_coordinator import RuntimeCoordinator
from app.dsh_runtime.errors import DshSessionMissingError, DshTransportError

from .catalog import UnavailableModel
from .continuity import can_defer_profile_change
from .selected_plugin_scope import selected_plugin_scope


logger = logging.getLogger("app.dsh_runtime.profile_sync")


@dataclass(frozen=True)
class ProfileSyncResult:
    binding: dict[str, Any]
    changed: bool
    previous_profile_version: str
    profile_version: str
    previous_model_instance_id: str
    model_instance_id: str


class ConversationProfileSynchronizer:
    """Keep a Conversation stable while its immutable kernel snapshot evolves."""

    def __init__(
        self,
        profiles: RuntimeProfilePublisher,
        coordinator: RuntimeCoordinator,
    ) -> None:
        self._profiles = profiles
        self._coordinator = coordinator

    async def synchronize(
        self,
        binding: dict[str, Any],
        *,
        tenant_id: str,
        user_id: str,
        model_instance_id: str | None = None,
        selected_skill_id: str | None = None,
        selected_command_id: str | None = None,
        selected_plugin_ids: Sequence[str] | None = None,
    ) -> ProfileSyncResult:
        missing_session = False
        restored = binding
        previous_version = str(restored["profile_version"])
        previous_model_id = str(restored["model_instance_id"])
        desired_model_id = model_instance_id or previous_model_id
        # An explicit plugin skill/command selection is authorization-checked
        # before it can pin one plugin eager (FR-004). No selection -> no new
        # key, so the legacy compile path is unchanged.
        scope = await selected_plugin_scope(
            tenant_id, user_id, skill_id=selected_skill_id, command_id=selected_command_id,
        )

        # 066 FR-025：插件偏好只在按需模式下接管放置；读不到偏好时不传该键，
        # 让编译链路走 065 原路径（FR-033 零回归）。
        plugin_preference = await plugin_placement(tenant_id, user_id)
        compile_scope: dict[str, Any] = {
            "tenant_id": tenant_id,
            "user_id": user_id,
            **scope,
        }
        if selected_skill_id and not scope.get("selected_plugin_id"):
            compile_scope["required_skill_id"] = selected_skill_id
        if plugin_preference is not None:
            compile_scope["preferred_plugin_ids"] = plugin_preference
        # 066 FR-021：工具减法同样只在"有减法项"时才进编译实参（零回归）。
        blocked_tools = await disabled_tools(tenant_id, user_id)
        if blocked_tools is not None:
            compile_scope["disabled_tool_ids"] = blocked_tools
        if selected_plugin_ids:
            # 067 FR-002：本轮显式多选参与放置；不可见 id 由 compiler 收敛剔除。
            compile_scope["selected_plugin_ids"] = list(selected_plugin_ids)

        async def compile_profile(model):
            return await self._profiles.compile_model_profile(
                model_instance_id=model, **compile_scope,
            )

        try:
            desired = await compile_profile(model_instance_id or previous_model_id)
        except (UnavailableModel, PermissionError):
            if model_instance_id or scope.get("selected_plugin_id"):
                raise
            desired = await compile_profile(None)
        if desired.profile_version == previous_version:
            try:
                restored = await self._coordinator.restore(binding)
            except DshSessionMissingError:
                missing_session = True
        if desired.profile_version == previous_version and not missing_session:
            return ProfileSyncResult(
                binding=restored,
                changed=False,
                previous_profile_version=previous_version,
                profile_version=previous_version,
                previous_model_instance_id=previous_model_id,
                model_instance_id=previous_model_id,
            )

        logger.info(
            "conversation_profile_rotation_requested tenant_id=%s user_id=%s conversation_id=%s old=%s new=%s old_model=%s new_model=%s missing_host_session=%s",
            tenant_id, user_id, restored.get("conversation_id"), previous_version,
            desired.profile_version, previous_model_id, desired.model_instance_id, missing_session,
        )
        await self._profiles.publish_snapshot(desired, actor_id=user_id, activate=False)
        try:
            if missing_session:
                successor = await self._coordinator.replace_missing_binding(
                    restored,
                    profile_version=desired.profile_version,
                    model_instance_id=desired.model_instance_id,
                )
                disposed = False
            else:
                successor = await self._coordinator.rotate_binding(
                    restored,
                    profile_version=desired.profile_version,
                    model_instance_id=desired.model_instance_id,
                )
                disposed = await self._coordinator.dispose_restored_session(restored)
        except (DshTransportError, FileNotFoundError, OSError):
            if missing_session:
                raise
            previous = await self._profiles.get(previous_version)
            if not can_defer_profile_change(
                previous, desired, selected_skill_id=selected_skill_id,
                selected_command_id=selected_command_id,
            ):
                raise
            # Verify that the predecessor still exists before admitting the
            # turn. An unavailable Host must not be reported as a success.
            verified = await self._coordinator.restore(restored)
            logger.warning(
                "conversation_profile_rotation_deferred tenant_id=%s conversation_id=%s old=%s desired=%s",
                tenant_id, restored.get("conversation_id"), previous_version, desired.profile_version,
                exc_info=True,
            )
            return ProfileSyncResult(
                binding=verified,
                changed=False,
                previous_profile_version=previous_version,
                profile_version=previous_version,
                previous_model_instance_id=previous_model_id,
                model_instance_id=previous_model_id,
            )
        logger.info(
            "conversation_profile_rotated tenant_id=%s user_id=%s conversation_id=%s old=%s new=%s old_model=%s new_model=%s predecessor_disposed=%s missing_host_session=%s",
            tenant_id,
            user_id,
            restored.get("conversation_id"),
            previous_version,
            desired.profile_version,
            previous_model_id,
            desired.model_instance_id,
            disposed,
            missing_session,
        )
        return ProfileSyncResult(
            binding=successor,
            changed=True,
            previous_profile_version=previous_version,
            profile_version=desired.profile_version,
            previous_model_instance_id=previous_model_id,
            model_instance_id=desired.model_instance_id,
        )
