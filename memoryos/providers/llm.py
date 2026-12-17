from __future__ import annotations

import asyncio
import json
import logging
import time
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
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

    async def stream_generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        resp = await self.generate(messages, temperature=temperature, max_tokens=max_tokens)
        text = resp.content
        step = 12
        for i in range(0, len(text), step):
            yield text[i : i + step]
            await asyncio.sleep(0.01)

    async def list_remote_models(self) -> list[str]:
        return [self.model] if self.model else []

    async def test_connection(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        ok = await self.is_available()
        return {
            "ok": ok,
            "provider": self.name,
            "model": self.model,
            "is_local": self.is_local,
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
            "message": "连接正常" if ok else "无法连接或尚未配置 API 密钥",
        }


class OpenAICompatibleProvider(LLMProvider):
    """Unified adapter for Zhipu GLM, DeepSeek, Qwen, OpenAI, and compatible endpoints."""

    def __init__(self, name: str, cfg: LLMProviderConfig) -> None:
        self.name = name
        self.cfg = cfg
        self.model = cfg.model
        self.is_local = False

    async def is_available(self) -> bool:
        return bool(self.cfg.base_url and self.cfg.model and self.cfg.resolve_api_key(self.name))

    async def list_remote_models(self) -> list[str]:
        api_key = self.cfg.resolve_api_key(self.name)
        if not api_key or not self.cfg.base_url:
            return [self.cfg.model] if self.cfg.model else []
        url = self.cfg.base_url.rstrip("/") + "/models"
        headers = {"Authorization": f"Bearer {api_key}"}
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        models = [str(item.get("id")) for item in data.get("data", []) if item.get("id")]
        return models or ([self.cfg.model] if self.cfg.model else [])

    async def test_connection(self) -> dict[str, Any]:
        api_key = self.cfg.resolve_api_key(self.name)
        if not api_key:
            return {
                "ok": False,
                "provider": self.name,
                "model": self.cfg.model,
                "is_local": False,
                "latency_ms": 0.0,
                "message": "尚未配置 API Key，请先在模型设置中填写。",
            }
        t0 = time.perf_counter()
        try:
            models = await self.list_remote_models()
            lat = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "ok": True,
                "provider": self.name,
                "model": self.cfg.model,
                "is_local": False,
                "latency_ms": lat,
                "available_models_count": len(models),
                "message": f"连接成功，检测到 {len(models)} 个可用模型。",
            }
        except Exception as exc:
            # Fallback to minimal chat completion probe (some OpenAI-compatible vendors disable /models)
            try:
                await self.generate([{"role": "user", "content": "hi"}], max_tokens=4, temperature=0.0)
                lat = round((time.perf_counter() - t0) * 1000.0, 2)
                return {
                    "ok": True,
                    "provider": self.name,
                    "model": self.cfg.model,
                    "is_local": False,
                    "latency_ms": lat,
                    "message": "连接与对话探测均通过。",
                }
            except Exception as exc2:
                return {
                    "ok": False,
                    "provider": self.name,
                    "model": self.cfg.model,
                    "is_local": False,
                    "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                    "message": f"连接失败：{exc2 or exc}",
                }

    async def stream_generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        api_key = self.cfg.resolve_api_key(self.name)
        if not api_key:
            raise RuntimeError(f"云端模型 {self.name} 尚未配置 API Key，请在模型设置中填写。")
        url = self.cfg.base_url.rstrip("/") + "/chat/completions"
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": messages,
            "temperature": self.cfg.temperature if temperature is None else temperature,
            "stream": True,
        }
        eff_max = self.cfg.max_tokens if max_tokens is None else max_tokens
        if eff_max:
            payload["max_tokens"] = eff_max
        headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=self.cfg.timeout_sec) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    chunk = line[5:].strip()
                    if chunk == "[DONE]":
                        break
                    try:
                        obj = json.loads(chunk)
                        delta = obj["choices"][0].get("delta", {}).get("content")
                        if delta:
                            yield str(delta)
                    except Exception:
                        continue

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        api_key = self.cfg.resolve_api_key(self.name)
        if not api_key:
            raise RuntimeError(
                f"云端模型 {self.name} 缺少 API Key，请在「模型设置」中安全配置或设置环境变量 ({self.cfg.api_key_env})。"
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

    def _trust_env(self) -> bool:
        # Bypass Windows system proxy for local loopback Ollama endpoints!
        lower = self.cfg.base_url.lower()
        return not ("127.0.0.1" in lower or "localhost" in lower or "[::1]" in lower)

    async def is_available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3.0, trust_env=self._trust_env()) as client:
                r = await client.get(self.cfg.base_url.rstrip("/") + "/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    async def list_remote_models(self) -> list[str]:
        async with httpx.AsyncClient(timeout=5.0, trust_env=self._trust_env()) as client:
            r = await client.get(self.cfg.base_url.rstrip("/") + "/api/tags")
            r.raise_for_status()
            data = r.json()
        return [str(m.get("name")) for m in data.get("models", []) if m.get("name")]

    async def test_connection(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        try:
            models = await self.list_remote_models()
            lat = round((time.perf_counter() - t0) * 1000.0, 2)
            return {
                "ok": True,
                "provider": self.name,
                "model": self.cfg.model,
                "is_local": True,
                "latency_ms": lat,
                "available_models_count": len(models),
                "message": f"本地 Ollama 运行正常，检测到 {len(models)} 个本地模型。",
            }
        except Exception as exc:
            return {
                "ok": False,
                "provider": self.name,
                "model": self.cfg.model,
                "is_local": True,
                "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
                "message": f"未能连接到本地 Ollama ({self.cfg.base_url})：{exc}",
            }

    async def stream_generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> AsyncIterator[str]:
        url = self.cfg.base_url.rstrip("/") + "/api/chat"
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": messages,
            "stream": True,
            "think": False,
            "options": {"temperature": self.cfg.temperature if temperature is None else temperature},
        }
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens
        in_think = False
        async with httpx.AsyncClient(timeout=self.cfg.timeout_sec, trust_env=self._trust_env()) as client:
            async with client.stream("POST", url, json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line:
                        continue
                    try:
                        obj = json.loads(line)
                        delta = obj.get("message", {}).get("content")
                        if not delta:
                            continue
                        s = str(delta)
                        if "<think>" in s:
                            in_think = True
                            s = s.split("<think>", 1)[0]
                        if "</think>" in s:
                            in_think = False
                            s = s.split("</think>", 1)[-1]
                        if not in_think and s:
                            yield s
                    except Exception:
                        continue

    async def generate(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> LLMResponse:
        import re

        url = self.cfg.base_url.rstrip("/") + "/api/chat"
        payload: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "options": {"temperature": self.cfg.temperature if temperature is None else temperature},
        }
        if json_mode:
            payload["format"] = "json"
        if max_tokens is not None:
            payload["options"]["num_predict"] = max_tokens

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.cfg.timeout_sec, trust_env=self._trust_env()) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        lat_ms = (time.perf_counter() - t0) * 1000.0
        raw_text = data.get("message", {}).get("content", "")
        text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.S | re.I).strip() or raw_text.strip()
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

    async def resolve_provider_for_request(
        self,
        privacy_levels: list[PrivacyLevel],
        *,
        requested_provider: str | None = None,
        explicit_cloud_consent: bool = False,
    ) -> tuple[LLMProvider, PrivacyRoutingDecision]:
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
        return provider, decision
