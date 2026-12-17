from __future__ import annotations

from datetime import datetime, timezone

import pytest

from memoryos.domain.enums import MemoryType
from memoryos.domain.models import MemoryItem
from memoryos.evaluation.evaluator import (
    ConflictEvalCase,
    ExtractionEvalCase,
    MemoryEvaluator,
    RetrievalEvalCase,
    TemporalLeakageEvalCase,
)


@pytest.mark.asyncio
async def test_evaluator_refuses_empty_dataset_and_computes_real_metrics(make_service):
    svc, _, _ = make_service("eval_suite")
    evaluator = MemoryEvaluator(svc)

    # Must NEVER fabricate results on empty dataset
    with pytest.raises(ValueError, match="严禁虚构"):
        await evaluator.evaluate(retrieval_cases=[])

    t_2026 = datetime(2026, 6, 1, tzinfo=timezone.utc)
    t_2026_end = datetime(2026, 12, 31, 23, 59, tzinfo=timezone.utc)
    t_2036 = datetime(2036, 5, 1, tzinfo=timezone.utc)

    m1 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.EMOTIONAL,
            content="我研究生期间最担心论文盲审和答辩能否顺利通过。",
            event_time=t_2026,
            source_created_at=t_2026,
            known_at=t_2026,
            valid_from=t_2026,
            importance=0.9,
        )
    )
    m2 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GOAL,
            content="我第一次提到制作机器人是因为想做一个能长期陪我聊天的小机器人。",
            event_time=t_2026,
            source_created_at=t_2026,
            known_at=t_2026,
            valid_from=t_2026,
            importance=0.9,
        )
    )
    m3 = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="我目前住在南京市从事算法研究。",
            event_time=t_2026,
            source_created_at=t_2026,
            known_at=t_2026,
            valid_from=t_2026,
            importance=0.8,
        )
    )
    m_future = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GROWTH,
            content="2036年回顾：我的小机器人项目已经迭代到第三代_FUTURE_EVAL。",
            event_time=t_2036,
            source_created_at=t_2036,
            known_at=t_2036,
            valid_from=t_2036,
            importance=0.95,
        )
    )

    report = await evaluator.evaluate(
        retrieval_cases=[
            RetrievalEvalCase(query="我研究生期间最担心什么？", relevant_memory_ids=[m1.memory_id], as_of_time=t_2026_end),
            RetrievalEvalCase(query="我第一次提到制作机器人是什么原因？", relevant_memory_ids=[m2.memory_id], as_of_time=t_2026_end),
            RetrievalEvalCase(query="我目前住在哪里？", relevant_memory_ids=[m3.memory_id]),
        ],
        leakage_cases=[
            TemporalLeakageEvalCase(
                query="小机器人项目现在到第几代了？",
                cutoff_time=t_2026_end,
                forbidden_future_memory_ids=[m_future.memory_id],
                forbidden_keywords=["FUTURE_EVAL", "第三代"],
            )
        ],
        conflict_cases=[
            ConflictEvalCase(statement="我搬到杭州市工作了。", expected_conflict_with_id=m3.memory_id),
        ],
        extraction_cases=[
            ExtractionEvalCase(user_text="我希望明年完成开源记忆系统的发布。", expected_keywords=["开源记忆系统"]),
        ],
        top_k=5,
    )

    assert report.dataset_size == 3
    assert report.recall_at_k == 1.0
    assert report.mrr > 0.5
    assert report.ndcg_at_k > 0.5
    assert report.temporal_accuracy == 1.0
    assert report.historical_leakage_rate == 0.0
    assert report.conflict_detection_rate == 1.0
    assert report.extraction_accuracy == 1.0
    assert report.latency_p95_ms >= 0.0
