from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel
from memoryos.domain.models import MemoryItem


def test_forgetting_pin_and_first_mention_retrieval(make_service):
    svc, _, _ = make_service("retrieval_forgetting")

    t_2024 = datetime(2024, 3, 10, tzinfo=timezone.utc)
    t_2026 = datetime(2026, 6, 15, tzinfo=timezone.utc)

    m_first = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GOAL,
            content="我第一次产生制作陪伴机器人的想法是在阅读具身智能论文之后。",
            summary="第一次提到制作机器人",
            event_time=t_2024,
            source_created_at=t_2024,
            known_at=t_2024,
            valid_from=t_2024,
            importance=0.8,
        )
    )
    m_later = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GOAL,
            content="2026年我再次计划等忙完毕业后做一个能陪我聊天的小机器人。",
            summary="再次提到制作机器人",
            event_time=t_2026,
            source_created_at=t_2026,
            known_at=t_2026,
            valid_from=t_2026,
            importance=0.85,
        )
    )

    # First-mention temporal intent should return earliest event first
    hits, pq = svc.retrieval.retrieve("我第一次提到制作机器人是什么时候？", top_k=5)
    assert pq.temporal_intent == "first_mention"
    assert len(hits) >= 2
    assert hits[0].memory.memory_id == m_first.memory_id

    # Pin exemption: pinning an older low-importance memory boosts its ranking
    old_t = datetime.now(timezone.utc) - timedelta(days=900)
    m_pinned = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="我的咖啡偏好是手冲耶加雪菲，不加糖。",
            event_time=old_t,
            source_created_at=old_t,
            known_at=old_t,
            valid_from=old_t,
            importance=0.4,
            pinned=True,
        )
    )
    m_unpinned = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="我的咖啡偏好是普通美式，偶尔喝。",
            event_time=old_t,
            source_created_at=old_t,
            known_at=old_t,
            valid_from=old_t,
            importance=0.4,
            pinned=False,
        )
    )
    coffee_hits, _ = svc.retrieval.retrieve("我的咖啡偏好是什么", top_k=5)
    assert coffee_hits[0].memory.memory_id == m_pinned.memory_id
    assert coffee_hits[0].decay_factor == 1.0  # Pinned memory is exempt from forgetting decay


def test_unconfirmed_inference_not_treated_as_fact_until_confirmed(make_service):
    svc, _, _ = make_service("inference_guard")

    inferred = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="模型推断用户可能计划明年移居海外。",
            origin_kind=OriginKind.MODEL_INFERRED,
            status=MemoryStatus.ACTIVE,  # Should be forced to PENDING_REVIEW!
            importance=0.8,
        )
    )
    assert inferred.status == MemoryStatus.PENDING_REVIEW

    # Must NOT appear in normal active retrieval
    hits_before, _ = svc.retrieval.retrieve("计划移居海外", top_k=5)
    assert all(r.memory.memory_id != inferred.memory_id for r in hits_before)

    # Confirm inference -> now becomes active & retrievable
    confirmed = svc.confirm_inference(inferred.memory_id)
    assert confirmed.status == MemoryStatus.ACTIVE
    hits_after, _ = svc.retrieval.retrieve("计划移居海外", top_k=5)
    assert any(r.memory.memory_id == inferred.memory_id for r in hits_after)


@pytest.mark.asyncio
async def test_conflict_detection_preserves_history_version_chain(make_service):
    svc, _, _ = make_service("conflict_chain")

    t_2025 = datetime(2025, 5, 1, tzinfo=timezone.utc)
    old_city = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="我目前住在南京市工作。",
            event_time=t_2025,
            source_created_at=t_2025,
            known_at=t_2025,
            valid_from=t_2025,
            importance=0.8,
        )
    )

    # Chat with conflicting city statement -> auto-extract detects conflict
    res = await svc.chat(
        "我搬到上海市工作了。",
        privacy_level=PrivacyLevel.PRIVATE,
        auto_extract=True,
    )
    assert res["conflicts_detected"] >= 1

    old_reloaded = svc.db.get_memory(old_city.memory_id)
    assert old_reloaded is not None
    assert old_reloaded.status == MemoryStatus.SUPERSEDED
    assert old_reloaded.valid_to is not None

    active_mems = svc.db.list_memories()
    new_city = next((m for m in active_mems if "上海" in m.content), None)
    assert new_city is not None
    assert new_city.supersedes_id == old_city.memory_id
    assert new_city.version == 2
