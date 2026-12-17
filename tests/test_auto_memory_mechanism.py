from __future__ import annotations

import pytest

from memoryos.domain.enums import MemoryStatus, OriginKind, PrivacyLevel, RoleType
from memoryos.domain.models import MemoryItem, Message


@pytest.mark.asyncio
async def test_auto_memory_filtering_attribution_explainability_and_provenance(make_service):
    svc, _, _ = make_service("auto_mem_check")

    # 1. Meaningless chitchat & pure questions MUST be filtered out automatically
    for noise in ("你好", "你好呀，谢谢！", "早安！", "谢谢你", "哈哈", "今天天气真好", "我叫什么名字？", "我在哪里读研究生？"):
        msg = Message(conversation_id="c1", role=RoleType.USER, content=noise)
        ext = await svc.extractor.extract_from_messages([msg], [], use_llm=False)
        assert ext.memories == [], f"无意义寒暄或纯提问不应被记入记忆: {noise}"
        assert ext.filtered_low_value >= 1

    # 2. Valuable statements remembered WITHOUT saying "请记住", with clear extraction_reason
    valuable = [
        "我叫测试用户林默，我在南京理工大学读研究生。",
        "我的研究方向是大模型交通信号协调控制与具身智能。",
        "我之所以想开发MemoryOS，是因为希望拥有能跨越数十年的长期个人记忆。",
        "我朋友张三目前住在深圳市做前端开发。",
        "书上说人工智能目前不具备真实的主观意识。",
    ]
    for txt in valuable:
        res = await svc.chat(txt, privacy_level=PrivacyLevel.PRIVATE, auto_extract=True)
        assert len(res["extracted_memory_ids"]) >= 1

    all_mems = svc.db.list_memories(limit=100)
    assert all(m.extraction_reason for m in all_mems), "每条自动提取的记忆都应说明为什么记住它"

    # 3. Verify subject_scope strictly separates self vs other vs quoted
    friend_mem = next(m for m in all_mems if "张三" in m.content)
    assert friend_mem.subject_scope == "other"
    assert "他人" in friend_mem.extraction_reason

    quoted_mem = next(m for m in all_mems if "书上说" in m.content)
    assert quoted_mem.subject_scope == "quoted"
    assert "引用" in quoted_mem.extraction_reason

    self_mem = next(m for m in all_mems if "南京理工大学" in m.content)
    assert self_mem.subject_scope == "self"

    # 4. Friend's city (深圳) must NOT conflict with user's own city (南京)!
    user_city = await svc.chat("我目前住在南京市准备毕业论文。", privacy_level=PrivacyLevel.PRIVATE, auto_extract=True)
    assert user_city["conflicts_detected"] == 0

    # User's own city change (南京 -> 杭州) MUST detect conflict & preserve old version
    user_move = await svc.chat("我搬到杭州市入职新公司了。", privacy_level=PrivacyLevel.PRIVATE, auto_extract=True)
    assert user_move["conflicts_detected"] == 1

    # 5. Assistant message persists exact `retrieved_memories` invoked for that answer!
    q_res = await svc.chat("我的研究方向是什么？", privacy_level=PrivacyLevel.PRIVATE, auto_extract=True)
    assert q_res["extracted_memory_ids"] == [], "纯记忆提问不应生成新记忆"
    asst_msg = svc.db.get_message(q_res["assistant_message_id"])
    assert asst_msg is not None
    invoked = asst_msg.metadata.get("retrieved_memories")
    assert isinstance(invoked, list) and len(invoked) >= 1
    assert any("研究方向" in item["content"] for item in invoked)
