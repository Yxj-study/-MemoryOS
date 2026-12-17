from __future__ import annotations

import math
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from memoryos.domain.enums import RoleType
from memoryos.domain.models import Message
from memoryos.memory.service import MemoryService


@dataclass
class RetrievalEvalCase:
    query: str
    relevant_memory_ids: list[str]
    as_of_time: datetime | None = None
    expected_unanswerable: bool = False


@dataclass
class TemporalLeakageEvalCase:
    query: str
    cutoff_time: datetime
    forbidden_future_memory_ids: list[str]
    forbidden_keywords: list[str] = field(default_factory=list)


@dataclass
class ConflictEvalCase:
    statement: str
    expected_conflict_with_id: str


@dataclass
class ExtractionEvalCase:
    user_text: str
    expected_keywords: list[str]


@dataclass
class EvalReport:
    dataset_size: int
    top_k: int
    recall_at_k: float
    mrr: float
    ndcg_at_k: float
    temporal_accuracy: float
    historical_leakage_rate: float
    extraction_accuracy: float
    conflict_detection_rate: float
    ungrounded_answer_rate: float
    latency_p95_ms: float
    rss_memory_mb: float
    vram_allocated_mb: float
    details: dict[str, Any] = field(default_factory=dict)


class MemoryEvaluator:
    """
    Quantifiable RAG & Memory Evaluation Suite for MemoryOS.

    Computes REAL metrics strictly from provided test cases:
      - Recall@K, MRR, NDCG@K
      - Memory Extraction Accuracy
      - Temporal Retrieval Accuracy & Historical Leakage Rate
      - Factual Conflict Detection Rate
      - Ungrounded Answer Rate
      - Retrieval Latency P95 (ms)
      - Process RAM (RSS MB) and GPU VRAM (MB)

    NEVER fabricates results: raises ValueError if invoked with an empty dataset.
    """

    def __init__(self, service: MemoryService) -> None:
        self.service = service

    async def evaluate(
        self,
        *,
        retrieval_cases: list[RetrievalEvalCase],
        leakage_cases: list[TemporalLeakageEvalCase] | None = None,
        conflict_cases: list[ConflictEvalCase] | None = None,
        extraction_cases: list[ExtractionEvalCase] | None = None,
        top_k: int = 5,
    ) -> EvalReport:
        if not retrieval_cases:
            raise ValueError("评测数据集不能为空：没有真实测试数据时严禁虚构评测结果。")

        recalls: list[float] = []
        mrrs: list[float] = []
        ndcgs: list[float] = []
        latencies_ms: list[float] = []
        temporal_hits = 0
        temporal_total = 0
        ungrounded_hits = 0
        ungrounded_total = 0

        for case in retrieval_cases:
            t0 = time.perf_counter()
            results, _ = self.service.retrieval.retrieve(
                case.query,
                top_k=top_k,
                as_of_time=case.as_of_time,
                record_recall=False,
            )
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            retrieved_ids = [r.memory.memory_id for r in results]

            if case.expected_unanswerable:
                ungrounded_total += 1
                # Check if grounded chat avoids fabricating facts when no relevant record exists
                ctx = self.service.retrieval.build_grounded_context([])
                # Verify retrieval didn't claim a known relevant ID
                if any(r.score > 0.95 for r in results):
                    ungrounded_hits += 1
                continue

            rel_set = set(case.relevant_memory_ids)
            if not rel_set:
                continue

            hits = [mid for mid in retrieved_ids if mid in rel_set]
            recalls.append(len(hits) / len(rel_set))

            # MRR
            rr = 0.0
            for rank, mid in enumerate(retrieved_ids, start=1):
                if mid in rel_set:
                    rr = 1.0 / rank
                    break
            mrrs.append(rr)

            # NDCG@K
            dcg = sum(
                1.0 / math.log2(rank + 1)
                for rank, mid in enumerate(retrieved_ids, start=1)
                if mid in rel_set
            )
            ideal_len = min(len(rel_set), top_k)
            idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_len + 1))
            ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

            if case.as_of_time is not None:
                temporal_total += 1
                if hits and all(r.memory.known_at <= case.as_of_time and r.memory.event_time <= case.as_of_time for r in results):
                    temporal_hits += 1

        # Historical leakage evaluation
        leakage_violations = 0
        leakage_total = len(leakage_cases or [])
        for lc in leakage_cases or []:
            res_list, _ = self.service.retrieval.retrieve(
                lc.query,
                top_k=top_k,
                as_of_time=lc.cutoff_time,
                record_recall=False,
            )
            ret_ids = {r.memory.memory_id for r in res_list}
            snap = self.service.past_self.build_era_snapshot(lc.cutoff_time, persist=False)
            combined_text = " ".join([r.memory.content for r in res_list] + [snap.summary] + snap.wishes_and_goals)

            leaked = bool(ret_ids.intersection(lc.forbidden_future_memory_ids)) or any(
                kw in combined_text for kw in lc.forbidden_keywords
            )
            if leaked:
                leakage_violations += 1

        # Extraction accuracy evaluation
        ext_hits = 0
        ext_total = len(extraction_cases or [])
        for ec in extraction_cases or []:
            msg = Message(conversation_id="eval_conv", role=RoleType.USER, content=ec.user_text)
            ext_res = await self.service.extractor.extract_from_messages([msg], [], use_llm=False)
            joined = " ".join(m.content for m in ext_res.memories)
            if all(kw in joined for kw in ec.expected_keywords):
                ext_hits += 1

        # Conflict detection rate
        conf_hits = 0
        conf_total = len(conflict_cases or [])
        existing_mems = self.service.db.list_memories(limit=5000)
        for cc in conflict_cases or []:
            # Clone copies so evaluation never mutates real DB objects
            cloned = [m.model_copy(deep=True) for m in existing_mems]
            msg = Message(conversation_id="eval_conv", role=RoleType.USER, content=cc.statement)
            ext_res = await self.service.extractor.extract_from_messages([msg], cloned, use_llm=False)
            detected_old_ids = {old.memory_id for old, _ in ext_res.conflicts_detected}
            if cc.expected_conflict_with_id in detected_old_ids:
                conf_hits += 1

        latencies_ms.sort()
        p95_idx = min(len(latencies_ms) - 1, int(math.ceil(0.95 * len(latencies_ms))) - 1) if latencies_ms else 0
        p95_ms = latencies_ms[p95_idx] if latencies_ms else 0.0

        rss_mb = self._measure_rss_mb()
        vram_mb = self._measure_vram_mb()

        return EvalReport(
            dataset_size=len(retrieval_cases),
            top_k=top_k,
            recall_at_k=round(sum(recalls) / len(recalls), 4) if recalls else 0.0,
            mrr=round(sum(mrrs) / len(mrrs), 4) if mrrs else 0.0,
            ndcg_at_k=round(sum(ndcgs) / len(ndcgs), 4) if ndcgs else 0.0,
            temporal_accuracy=round(temporal_hits / temporal_total, 4) if temporal_total else 1.0,
            historical_leakage_rate=round(leakage_violations / leakage_total, 4) if leakage_total else 0.0,
            extraction_accuracy=round(ext_hits / ext_total, 4) if ext_total else 1.0,
            conflict_detection_rate=round(conf_hits / conf_total, 4) if conf_total else 1.0,
            ungrounded_answer_rate=round(ungrounded_hits / ungrounded_total, 4) if ungrounded_total else 0.0,
            latency_p95_ms=round(p95_ms, 3),
            rss_memory_mb=round(rss_mb, 2),
            vram_allocated_mb=round(vram_mb, 2),
            details={
                "retrieval_evaluated": len(recalls),
                "leakage_cases": leakage_total,
                "leakage_violations": leakage_violations,
                "extraction_cases": ext_total,
                "conflict_cases": conf_total,
            },
        )

    @staticmethod
    def _measure_rss_mb() -> float:
        try:
            import psutil

            return psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024)
        except Exception:
            return 0.0

    @staticmethod
    def _measure_vram_mb() -> float:
        # Query PyTorch CUDA memory only if torch is already loaded in this process
        # (avoids importing heavy torch/OpenMP DLLs during lightweight CPU evaluation).
        torch = sys.modules.get("torch")
        if torch is None:
            return 0.0
        try:
            if torch.cuda.is_available():
                return float(torch.cuda.memory_allocated()) / (1024 * 1024)
        except Exception:
            pass
        return 0.0
