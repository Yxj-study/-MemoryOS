from __future__ import annotations

from dataclasses import dataclass

from memoryos.config import LLMSettings
from memoryos.domain.enums import PrivacyLevel


class PrivacyRoutingError(PermissionError):
    """Raised whenever routing would violate privacy guarantees (e.g., silent cloud fallback)."""


@dataclass(frozen=True)
class PrivacyRoutingDecision:
    provider_name: str
    is_local: bool
    highest_privacy: PrivacyLevel
    reason: str


class PrivacyGuard:
    """
    Enforces strict data-sovereignty routing rules:
      1. `highly_sensitive` -> ALWAYS local-only, NEVER cloud under any setting.
      2. `private` -> local-only by default; cloud allowed ONLY when explicitly authorized.
      3. `public` -> cloud or local permitted.
      4. CRITICAL INVARIANT: If local model is required and unavailable, NEVER silently
         fallback to a cloud provider — raise PrivacyRoutingError immediately.
    """

    PRIVACY_RANK: dict[PrivacyLevel, int] = {
        PrivacyLevel.PUBLIC: 0,
        PrivacyLevel.PRIVATE: 1,
        PrivacyLevel.HIGHLY_SENSITIVE: 2,
    }

    def __init__(self, llm_settings: LLMSettings) -> None:
        self.settings = llm_settings

    def highest_level(self, levels: list[PrivacyLevel]) -> PrivacyLevel:
        if not levels:
            return PrivacyLevel.PRIVATE
        return max(levels, key=lambda lv: self.PRIVACY_RANK[lv])

    def route(
        self,
        privacy_levels: list[PrivacyLevel],
        *,
        requested_provider: str | None = None,
        explicit_cloud_consent: bool = False,
        local_available: bool = True,
    ) -> PrivacyRoutingDecision:
        highest = self.highest_level(privacy_levels)
        local_name = self.settings.local_provider
        cloud_name = requested_provider or self.settings.default_cloud_provider

        requested_cfg = self.settings.providers.get(cloud_name)
        requested_is_local = (
            cloud_name == local_name
            or (requested_cfg is not None and requested_cfg.kind in ("ollama", "mock_local"))
        )

        # Rule 1: highly_sensitive can NEVER go to cloud
        if highest == PrivacyLevel.HIGHLY_SENSITIVE:
            if requested_provider and not requested_is_local:
                raise PrivacyRoutingError(
                    "拒绝路由：高度敏感（highly_sensitive）记忆永久禁止发送至云端模型，仅允许本地处理。"
                )
            if not local_available:
                raise PrivacyRoutingError(
                    "本地模型当前不可用：高度敏感记忆严禁自动降级发送至云端，请先启动本地 Ollama 服务。"
                )
            return PrivacyRoutingDecision(
                provider_name=local_name,
                is_local=True,
                highest_privacy=highest,
                reason="highly_sensitive_local_only",
            )

        # Rule 2: private requires local unless explicitly authorized
        if highest == PrivacyLevel.PRIVATE:
            cloud_permitted = self.settings.allow_private_to_cloud or explicit_cloud_consent
            if not cloud_permitted or requested_is_local:
                if not local_available:
                    raise PrivacyRoutingError(
                        "本地模型当前不可用：私密（private）记忆未经授权严禁自动降级发送至云端，请启动本地模型或显式授权。"
                    )
                return PrivacyRoutingDecision(
                    provider_name=local_name,
                    is_local=True,
                    highest_privacy=highest,
                    reason="private_default_local_only",
                )
            return PrivacyRoutingDecision(
                provider_name=cloud_name,
                is_local=False,
                highest_privacy=highest,
                reason="private_with_explicit_user_consent",
            )

        # Rule 3: public data may use requested/default provider
        if requested_is_local:
            if not local_available:
                raise PrivacyRoutingError(
                    "已显式指定本地模型，但本地服务不可用（严格禁止未经确认的静默切换）。"
                )
            return PrivacyRoutingDecision(
                provider_name=cloud_name,
                is_local=True,
                highest_privacy=highest,
                reason="public_local_requested",
            )
        return PrivacyRoutingDecision(
            provider_name=cloud_name,
            is_local=False,
            highest_privacy=highest,
            reason="public_cloud_allowed",
        )
