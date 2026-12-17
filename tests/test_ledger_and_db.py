from __future__ import annotations

from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import MemoryItem


def test_ledger_rebuild_and_permanent_delete_compaction(make_service):
    svc, _, _ = make_service("ledger_test")

    m1 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GOAL,
            content="希望顺利毕业，然后亲手做一个能陪我聊天的小机器人。",
            summary="毕业与小机器人愿望",
            importance=0.95,
            privacy_level=PrivacyLevel.PRIVATE,
        )
    )
    m2 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.EPISODIC,
            content="这是一条需要被永久删除的敏感草稿 SECRET_TOKEN_999。",
            summary="待删除记录",
            importance=0.5,
            privacy_level=PrivacyLevel.HIGHLY_SENSITIVE,
        )
    )

    # 1. Wipe derived SQLite and rebuild strictly from open JSONL ledger
    assert svc.config.db_path.exists()
    counts = svc.db.rebuild_from_ledger(svc.ledger)
    assert counts["memories"] == 2
    assert svc.db.get_memory(m1.memory_id) is not None
    assert svc.db.get_memory(m2.memory_id) is not None

    # 2. Permanently delete m2 with physical ledger compaction
    svc.delete_memory_permanently(m2.memory_id, compact_ledger=True)
    assert svc.db.get_memory(m2.memory_id) is None
    assert svc.db.get_memory(m1.memory_id) is not None

    # Verify raw JSONL ledger no longer contains the deleted sensitive content!
    raw_ledger_text = svc.ledger.stream_path("memories").read_text(encoding="utf-8")
    assert "SECRET_TOKEN_999" not in raw_ledger_text
    assert "小机器人" in raw_ledger_text

    # Verify FAISS index no longer returns deleted memory
    hits, _ = svc.retrieval.retrieve("SECRET_TOKEN_999", top_k=5)
    assert all(r.memory.memory_id != m2.memory_id for r in hits)

    # Verify manifest SHA-256 passes after compaction
    ok, errs = svc.ledger.verify_manifest()
    assert ok, f"Manifest errors: {errs}"
