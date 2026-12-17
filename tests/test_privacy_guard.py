from __future__ import annotations

import pytest

from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import MemoryItem
from memoryos.security.privacy import PrivacyRoutingError


@pytest.mark.asyncio
async def test_private_never_falls_back_to_cloud_when_local_down(make_service):
    svc, local_mock, cloud_mock = make_service("privacy_block", local_available=False)

    # Local Ollama is unavailable; private chat MUST raise PrivacyRoutingError
    # and NEVER touch the cloud provider!
    with pytest.raises(PrivacyRoutingError):
        await svc.chat(
            "这是一段私密日记，记录我最近的焦虑与情绪。",
            privacy_level=PrivacyLevel.PRIVATE,
            auto_extract=False,
        )

    assert len(cloud_mock.call_log) == 0, "禁止将私密数据静默降级至云端！"
    assert len(local_mock.call_log) == 0


@pytest.mark.asyncio
async def test_highly_sensitive_blocked_even_with_cloud_consent(make_service):
    svc, local_mock, cloud_mock = make_service("hs_block", local_available=False)

    with pytest.raises(PrivacyRoutingError):
        await svc.chat(
            "高度敏感的家庭财务与健康记录。",
            privacy_level=PrivacyLevel.HIGHLY_SENSITIVE,
            explicit_cloud_consent=True,
            requested_provider="zhipu",
            auto_extract=False,
        )

    assert len(cloud_mock.call_log) == 0


@pytest.mark.asyncio
async def test_public_routes_to_cloud_while_private_memory_hit_forces_local(make_service):
    svc, local_mock, cloud_mock = make_service("privacy_mix", local_available=True)

    # Public chat with no private memories retrieved -> cloud provider
    res_pub = await svc.chat(
        "今天天气不错，聊聊开源技术趋势。",
        privacy_level=PrivacyLevel.PUBLIC,
        auto_extract=False,
    )
    assert res_pub["provider"] == "zhipu"
    assert res_pub["is_local"] is False
    assert len(cloud_mock.call_log) == 1

    # Add a private memory; now even if current query is marked PUBLIC,
    # retrieving that private memory forces routing to local Ollama!
    svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.EMOTIONAL,
            content="我研究生期间最担心毕业论文实验来不及完成。",
            privacy_level=PrivacyLevel.PRIVATE,
            importance=0.9,
        )
    )
    res_mixed = await svc.chat(
        "我研究生期间最担心什么？",
        privacy_level=PrivacyLevel.PUBLIC,
        auto_extract=False,
    )
    assert res_mixed["provider"] == "ollama_local"
    assert res_mixed["is_local"] is True
    assert len(local_mock.call_log) == 1
