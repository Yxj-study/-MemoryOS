from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import httpx

from memoryos.config import LLMProviderConfig, LLMSettings
from memoryos.domain.enums import PrivacyLevel
from memoryos.security.privacy import PrivacyGuard, PrivacyRoutingDecision, PrivacyRoutingError

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    content: str
    provider: str
    model: str
    latency_ms: float
    input_tokens: int = 0
    output_tokens: int = 0
    is_local: bool = False


class LLMProvider(ABC):
    name: str
    model: str
    is_local: bool

    @abstractmethod
    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        ...

    @abstractmethod
    async def is_available(self) -> bool:
        ...


class OpenAICompatibleProvider(LLMProvider):
    """Unified adapter for Zhipu GLM, DeepSeek, Qwen, OpenAI, and compatible endpoints."""

    def __init__(self, name: str, cfg: LLMProviderConfig) -> None:
        self.name = name
        self.cfg = cfg
        self.model = cfg.model
        self.is_local = False

    async def is_available(self) -> bool:
        return bool(self.cfg.base_url and self.cfg.model and self.cfg.resolve_api_key())

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        api_key = self.cfg.resolve_api_key()
        if not api_key:
            raise RuntimeError(
                f"云端模型 {self.name} 缺少环境变量密钥 ({self.cfg.api_key_env})，请在 .env 中配置。"
            )
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": self.cfg.temperature if temperature is None else temperature,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.cfg.timeout_sec) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        lat_ms = (time.perf_counter() - t0) * 1000.0
        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        return LLMResponse(
            content=text,
            provider=self.name,
            model=self.cfg.model,
            latency_ms=lat_ms,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            is_local=False,
        )


class OllamaProvider(LLMProvider):
    """Local Ollama adapter for private / highly_sensitive memories."""

    def __init__(self, name: str, cfg: LLMProviderConfig) -> None:
        self.name = name
        self.cfg = cfg
        self.model = cfg.model
        self.is_local = True

    async def is_available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                r = await client.get(self.cfg.base_url.rstrip("/") + "/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        url = self.cfg.base_url.rstrip("/") + "/api/chat"
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.cfg.temperature if temperature is None else temperature},
        }
        if json_mode:
            payload["format"] = "json"
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.cfg.timeout_sec) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        lat_ms = (time.perf_counter() - t0) * 1000.0
        text = data.get("message", {}).get("content", "")
        return LLMResponse(
            content=text,
            provider=self.name,
            model=self.cfg.model,
            latency_ms=lat_ms,
            input_tokens=int(data.get("prompt_eval_count", 0)),
            output_tokens=int(data.get("eval_count", 0)),
            is_local=True,
        )


class MockLLMProvider(LLMProvider):
    """Deterministic grounded offline provider for tests & offline dry-runs."""

    def __init__(self, name: str = "mock_local", model: str = "mock-v1", is_local: bool = True, available: bool = True) -> None:
        self.name = name
        self.model = model
        self.is_local = is_local
        self._available = available
        self.call_log: list[list[dict[str, str]]] = []

    async def is_available(self) -> bool:
        return self._available

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        if not self._available:
            raise RuntimeError(f"Provider {self.name} unavailable")
        self.call_log.append(messages)
        t0 = time.perf_counter()
        sys_msg = next((m["content"] for m in messages if m["role"] == "system"), "")
        user_msg = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")

        # Extract grounded memory lines from context if present
        cited_lines = [
            line.strip()
            for line in sys_msg.splitlines()
            if line.strip().startswith("[mem_") or "来源:" in line
        ]
        if cited_lines:
            snippet = "；".join(cited_lines[:3])
            reply = f"根据已检索到的历史记忆记录：{snippet}。围绕你的问题“{user_msg[:40]}”，以上为当前记录中的真实内容。"
        else:
            reply = f"我目前没有检索到与“{user_msg[:40]}”相关的可靠历史记录，因此不能编造事实。"
        lat_ms = (time.perf_counter() - t0) * 1000.0
        return LLMResponse(
            content=reply,
            provider=self.name,
            model=self.model,
            latency_ms=lat_ms,
            input_tokens=sum(len(m["content"]) for m in messages) // 2,
            output_tokens=len(reply) // 2,
            is_local=self.is_local,
        )


class LLMRouter:
    """
    Model-agnostic router wrapped with PrivacyGuard.
    Supports runtime switching across GLM, DeepSeek, Qwen, and Ollama with ZERO silent cloud fallback.
    """

    def __init__(self, settings: LLMSettings, providers: dict[str, LLMProvider] | None = None) -> None:
        self.settings = settings
        self.guard = PrivacyGuard(settings)
        self.providers: dict[str, LLMProvider] = providers if providers is not None else self._build_providers(settings)

    @staticmethod
    def _build_providers(settings: LLMSettings) -> dict[str, LLMProvider]:
        built: dict[str, LLMProvider] = {}
        for name, pcfg in settings.providers.items():
            if pcfg.kind == "ollama":
                built[name] = OllamaProvider(name, pcfg)
            elif pcfg.kind in ("mock", "mock_local"):
                built[name] = MockLLMProvider(name=name, model=pcfg.model or "mock-v1", is_local=(pcfg.kind == "mock_local"))
            else:
                built[name] = OpenAICompatibleProvider(name, pcfg)
        return built

    def register_provider(self, name: str, provider: LLMProvider) -> None:
        self.providers[name] = provider

    def switch_default_cloud(self, provider_name: str) -> None:
        if provider_name not in self.providers:
            raise ValueError(f"未知模型提供方: {provider_name}")
        self.settings.default_cloud_provider = provider_name

    async def route_and_generate(
        self,
        messages: list[dict[str, str]],
        privacy_levels: list[PrivacyLevel],
        *,
        requested_provider: str | None = None,
        explicit_cloud_consent: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> tuple[LLMResponse, PrivacyRoutingDecision]:
        local_prov = self.providers.get(self.settings.local_provider)
        local_ok = await local_prov.is_available() if local_prov is not None else False

        decision = self.guard.route(
            privacy_levels,
            requested_provider=requested_provider,
            explicit_cloud_consent=explicit_cloud_consent,
            local_available=local_ok,
        )
        provider = self.providers.get(decision.provider_name)
        if provider is None:
            raise PrivacyRoutingError(f"目标模型提供方未注册: {decision.provider_name}")

        logger.info("LLM route selected=%s is_local=%s reason=%s", decision.provider_name, decision.is_local, decision.reason)
        resp = await provider.generate(
            messages,
            temperature=temperature,
            max_tokens=max_tokens,
            json_mode=json_mode,
        )
        return resp, decision
