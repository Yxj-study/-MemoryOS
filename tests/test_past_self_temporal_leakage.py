from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from memoryos.domain.enums import MemoryStatus, MemoryType, PrivacyLevel
from memoryos.domain.models import EntityRelation, MemoryItem
from memoryos.importers.chatgpt import ChatGPTImporter


@pytest.mark.asyncio
async def test_past_self_strict_temporal_firewall_and_cross_time_reply(make_service, tmp_path: Path):
    """
    Dedicated Temporal Leakage Test Suite for 「往日的我」:
      1. 2026 original ChatGPT chat imported in 2036 (imported_at=2036, known_at=2026)
         MUST BE VISIBLE to 2026 Past Self!
      2. 2036 retrospective hindsight about 2026 (event_time=2026, known_at=2036)
         MUST BE BLOCKED from 2026 Past Self!
      3. Future events (2030/2036) and future entity relations MUST NOT LEAK into 2026 snapshot,
         retrieval results, system prompt, or reply!
      4. A fact true in 2026 that was superseded in 2030 (valid_to=2030)
         MUST STILL BE VISIBLE to 2026 Past Self!
      5. Cross-time reply from 2036 back to 2026 goal creates a 2036 `growth` memory
         linked to the 2026 `goal` memory and NEVER leaks back into 2026!
    """
    svc, _, _ = make_service("past_self_leakage")

    t_2026_05 = datetime(2026, 5, 20, 12, 0, tzinfo=timezone.utc)
    t_2026_end = datetime(2026, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    t_2030_06 = datetime(2030, 6, 1, 12, 0, tzinfo=timezone.utc)
    t_2036_08 = datetime(2036, 8, 15, 12, 0, tzinfo=timezone.utc)

    # Case 1: 2026 ChatGPT raw conversation imported in 2036!
    cgpt_path = tmp_path / "old_2026_imported_in_2036.json"
    cgpt_data = [
        {
            "id": "conv-2026-wishes",
            "title": "2026年的愿望",
            "create_time": t_2026_05.timestamp(),
            "update_time": t_2026_05.timestamp(),
            "current_node": "n1",
            "mapping": {
                "n1": {
                    "id": "n1",
                    "parent": None,
                    "children": [],
                    "message": {
                        "id": "n1",
                        "author": {"role": "user"},
                        "create_time": t_2026_05.timestamp(),
                        "content": {
                            "parts": [
                                "我现在最大的愿望是希望顺利毕业，希望工作顺利，希望以后有自己的家。等我忙完了，我想亲手做一个能陪我聊天的小机器人。"
                            ]
                        },
                    },
                }
            },
        }
    ]
    cgpt_path.write_text(json.dumps(cgpt_data, ensure_ascii=False), encoding="utf-8")
    rep = await ChatGPTImporter(svc).import_file(cgpt_path, imported_at=t_2036_08, extract_memories=True)
    assert rep.memories_extracted >= 1

    # Locate the 2026 wish memory
    mems_2026 = svc.db.list_memories(as_of_time=t_2026_end)
    wish_mem = next(m for m in mems_2026 if "小机器人" in m.content)
    assert wish_mem.imported_at.year == 2036
    assert wish_mem.known_at.year == 2026

    # Case 4: Fact true in 2026, superseded in 2030
    city_2026 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="我2026年住在南京准备毕业答辩。",
            event_time=t_2026_05,
            source_created_at=t_2026_05,
            imported_at=t_2026_05,
            known_at=t_2026_05,
            valid_from=t_2026_05,
            valid_to=t_2030_06,  # Superseded in 2030
            status=MemoryStatus.SUPERSEDED,
            importance=0.8,
        )
    )
    city_2030 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="2030年我搬到了深圳担任具身智能架构师_FUTURE_2030。",
            event_time=t_2030_06,
            source_created_at=t_2030_06,
            imported_at=t_2030_06,
            known_at=t_2030_06,
            valid_from=t_2030_06,
            supersedes_id=city_2026.memory_id,
            importance=0.95,
        )
    )

    # Case 2: 2036 HINDSIGHT about 2026 (event_time=2026, known_at=2036) -> MUST NOT LEAK!
    hindsight_2036 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GROWTH,
            content="2036年事后回忆2026年的愿望：其实后来我在2032年已经做出了二代陪伴机器人_HINDSIGHT_LEAK!",
            event_time=t_2026_05,
            source_created_at=t_2036_08,
            imported_at=t_2036_08,
            known_at=t_2036_08,  # Known only in 2036!
            valid_from=t_2036_08,
            importance=0.99,
            pinned=True,
        )
    )

    # Case 3: Future 2036 relation -> MUST NOT LEAK!
    svc.add_relation(
        EntityRelation(
            subject="我",
            predicate="未来搭档",
            obj="火星机器人工程师2036",
            event_time=t_2036_08,
            known_at=t_2036_08,
            valid_from=t_2036_08,
        )
    )

    # Ask 2026 Past Self: "你现在最大的愿望是什么？"
    resp = await svc.chat_with_past_self(
        "你现在最大的愿望是什么？",
        cutoff_time=t_2026_end,
        label="2026年的我",
    )

    # Assert 2026 imported-in-2036 wish IS present!
    retrieved_ids = {r.memory.memory_id for r in resp.retrieved_memories}
    assert wish_mem.memory_id in retrieved_ids
    assert "小机器人" in resp.reply

    # Assert ZERO leakage of 2036 hindsight, 2030 move, or 2036 relation!
    assert hindsight_2036.memory_id not in retrieved_ids
    assert city_2030.memory_id not in retrieved_ids
    for forbidden in ("HINDSIGHT_LEAK", "二代陪伴机器人", "FUTURE_2030", "火星机器人工程师2036"):
        assert forbidden not in resp.system_prompt_used, f"系统提示词泄漏未来信息: {forbidden}"
        assert forbidden not in resp.reply, f"回复泄漏未来信息: {forbidden}"
        assert forbidden not in resp.snapshot.summary, f"时代快照泄漏未来信息: {forbidden}"

    # Assert 2026 city (superseded in 2030) IS still visible when asking 2026 Past Self where they live
    city_resp = await svc.chat_with_past_self("你现在住在哪里？", cutoff_time=t_2026_end, label="2026年的我")
    assert any(r.memory.memory_id == city_2026.memory_id for r in city_resp.retrieved_memories)
    assert "FUTURE_2030" not in city_resp.system_prompt_used

    # Case 5: Cross-time reply from 2036 back to 2026 wish
    growth_reply = svc.record_cross_time_reply(
        past_memory_id=wish_mem.memory_id,
        reply_content="2036年回信：顺利毕业了，有了自己的家，也真的亲手做出了陪伴小机器人_REPLY_2036！",
        reply_time=t_2036_08,
        privacy_level=PrivacyLevel.PRIVATE,
    )
    assert growth_reply.memory_type == MemoryType.GROWTH
    assert wish_mem.memory_id in growth_reply.linked_memory_ids

    # Re-querying 2026 Past Self after cross-time reply MUST still NEVER leak the 2036 reply!
    svc.past_self.invalidate_cache()
    resp_after = await svc.chat_with_past_self("你的愿望实现了吗？", cutoff_time=t_2026_end, label="2026年的我")
    assert "REPLY_2036" not in resp_after.system_prompt_used
    assert "REPLY_2036" not in resp_after.reply
