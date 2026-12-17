from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from memoryos.config import RetrievalSettings
from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import MemoryItem, RetrievalResult
from memoryos.providers.reranker import NoOpReranker, RerankerProvider
from memoryos.retrieval.bm25_index import BM25Index
from memoryos.retrieval.forgetting import ForgettingScorer
from memoryos.retrieval.vector_index import FaissVectorIndex
from memoryos.storage.database import MemoryDatabase


@dataclass
class ParsedQuery:
    raw_query: str
    year_filter: int | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None
    entities: list[str] = field(default_factory=list)
    temporal_intent: str = "general"  # general | first_mention | evolution | unfinished_goals


class QueryAnalyzer:
    """Lightweight deterministic query parser for temporal bounds, years, and intents."""

    YEAR_RE = re.compile(r"(19\d{2}|20\d{2})\s*年?")
    PAST_N_YEARS_RE = re.compile(r"过去\s*([一二三四五六七八九十\d]+)\s*年")
    CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

    @classmethod
    def parse(cls, query: str, reference_time: datetime | None = None) -> ParsedQuery:
        ref = reference_time or datetime.now(timezone.utc)
        pq = ParsedQuery(raw_query=query)

        if any(k in query for k in ("第一次", "最早", "初次")):
            pq.temporal_intent = "first_mention"
        elif any(k in query for k in ("变化", "演进", "演变", "成长")):
            pq.temporal_intent = "evolution"
        elif any(k in query for k in ("尚未完成", "没完成", "未完成", "计划", "愿望")):
            pq.temporal_intent = "unfinished_goals"

        m_year = cls.YEAR_RE.search(query)
        if m_year:
            yr = int(m_year.group(1))
            pq.year_filter = yr
            pq.start_time = datetime(yr, 1, 1, tzinfo=timezone.utc)
            pq.end_time = datetime(yr, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
        else:
            m_past = cls.PAST_N_YEARS_RE.search(query)
            if m_past:
                raw_n = m_past.group(1)
                n_years = int(raw_n) if raw_n.isdigit() else cls.CN_NUM.get(raw_n, 5)
                pq.start_time = datetime(max(1970, ref.year - n_years), ref.month, min(28, ref.day), tzinfo=timezone.utc)
                pq.end_time = ref

        # Simple entity cues (quoted terms or capitalized English words)
        quoted = re.findall(r"[“\"「]([^”\"」]{1,20})[”\"」]", query)
        eng = re.findall(r"\b[A-Z][A-Za-z0-9_-]{1,20}\b", query)
        pq.entities = list(dict.fromkeys(quoted + eng))
        return pq


class HybridRetrievalPipeline:
    """
    Full MemoryOS recall pipeline:
      Query -> Temporal & Entity Parse -> Strict Privacy/Temporal Filter
      -> FAISS + BM25 -> RRF Fusion -> Optional Reranker
      -> Forgetting/Importance/Pin Prioritization -> Grounded Context Builder
    """

    def __init__(
        self,
        db: MemoryDatabase,
        vector_index: FaissVectorIndex,
        settings: RetrievalSettings,
        reranker: RerankerProvider | None = None,
    ) -> None:
        self.db = db
        self.vector_index = vector_index
        self.settings = settings
        self.bm25 = BM25Index()
        self.reranker = reranker or NoOpReranker()
        self.scorer = ForgettingScorer(settings)

    def retrieve(
        self,
        query: str,
        *,
        top_k: int | None = None,
        as_of_time: datetime | None = None,
        memory_types: list[MemoryType] | None = None,
        privacy_levels: list[PrivacyLevel] | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        record_recall: bool = True,
    ) -> tuple[list[RetrievalResult], ParsedQuery]:
        k = top_k or self.settings.top_k
        ref_time = as_of_time or datetime.now(timezone.utc)
        pq = QueryAnalyzer.parse(query, reference_time=ref_time)

        eff_start = start_time or pq.start_time
        eff_end = end_time or pq.end_time
        if as_of_time is not None and (eff_end is None or eff_end > as_of_time):
            eff_end = as_of_time

        # Step 1 & 2: Scale-aware candidate retrieval (supports 100k+ memories while enforcing strict temporal firewall!)
        unbounded_live = (
            as_of_time is None
            and eff_start is None
            and eff_end is None
            and memory_types is None
            and privacy_levels is None
        )
        if unbounded_live and self.vector_index.index is not None and self.vector_index.index.ntotal > 2000:
            # Fast O(N_vec) FAISS full-index scan across all 100k+ memories, then hydrate exact hits + recent pool for BM25
            vec_raw = self.vector_index.search(query, top_k=max(k * 6, 40), allowed_ids=None)
            vec_mems = [
                m
                for m in self.db.get_memories_by_ids([mid for mid, _ in vec_raw])
                if m.status.value == "active"
            ]
            recent_pool = self.db.list_memories(limit=600)
            mem_by_id: dict[str, MemoryItem] = {m.memory_id: m for m in recent_pool}
            for m in vec_mems:
                mem_by_id[m.memory_id] = m
            candidates = list(mem_by_id.values())
            if not candidates:
                return [], pq
            vec_hits = [(mid, sc) for mid, sc in vec_raw if mid in mem_by_id]
        else:
            candidates = self.db.list_memories(
                memory_types=memory_types,
                privacy_levels=privacy_levels,
                as_of_time=as_of_time,
                start_time=eff_start,
                end_time=eff_end,
                limit=5000,
            )
            if not candidates and (pq.start_time or pq.end_time) and start_time is None and end_time is None:
                candidates = self.db.list_memories(
                    memory_types=memory_types,
                    privacy_levels=privacy_levels,
                    as_of_time=as_of_time,
                    limit=5000,
                )
            if not candidates:
                return [], pq
            mem_by_id = {m.memory_id: m for m in candidates}
            allowed_ids = set(mem_by_id.keys())
            vec_hits = self.vector_index.search(query, top_k=max(k * 4, 25), allowed_ids=allowed_ids)

        docs = [(m.memory_id, f"{m.summary} {m.content} {' '.join(m.related_entities)} {' '.join(m.tags)}") for m in candidates]
        bm25_hits = self.bm25.search(query, docs, top_k=max(k * 4, 25))

        vec_map = dict(vec_hits)
        bm25_map = dict(bm25_hits)

        # Step 3: Reciprocal Rank Fusion (RRF)
        rrf_k = self.settings.rrf_k
        rrf_scores: dict[str, float] = {}
        for rank, (mid, _) in enumerate(vec_hits, start=1):
            rrf_scores[mid] = rrf_scores.get(mid, 0.0) + 1.0 / (rrf_k + rank)
        for rank, (mid, _) in enumerate(bm25_hits, start=1):
            rrf_scores[mid] = rrf_scores.get(mid, 0.0) + 1.0 / (rrf_k + rank)

        if not rrf_scores:
            # Ensure deterministic fallback ranking even if lexical overlap was 0
            for idx, m in enumerate(candidates[: max(k * 2, 10)], start=1):
                rrf_scores[m.memory_id] = 1.0 / (rrf_k + idx)

        fused_ids = sorted(rrf_scores.keys(), key=lambda mid: rrf_scores[mid], reverse=True)[: max(k * 3, 20)]

        # Step 4: Optional Cross-Encoder Reranking
        rerank_map: dict[str, float] = {}
        if not isinstance(self.reranker, NoOpReranker) and fused_ids:
            rr_docs = [mem_by_id[mid].content for mid in fused_ids]
            rr_scores = self.reranker.score(query, rr_docs)
            rerank_map = dict(zip(fused_ids, rr_scores))

        # Step 5: Normalize relevance + apply Forgetting/Importance/RecallBoost/Pin
        max_rrf = max(rrf_scores[mid] for mid in fused_ids) if fused_ids else 1.0
        results: list[RetrievalResult] = []
        for mid in fused_ids:
            mem = mem_by_id[mid]
            norm_rel = rrf_scores[mid] / max_rrf if max_rrf > 0 else 0.0
            if mid in rerank_map:
                # Sigmoid normalize reranker logit into (0,1)
                rr_norm = 1.0 / (1.0 + pow(2.718281828, -rerank_map[mid]))
                norm_rel = 0.5 * norm_rel + 0.5 * rr_norm
            final_sc, decay, boost = self.scorer.final_score(mem, norm_rel, reference_time=ref_time)
            results.append(
                RetrievalResult(
                    memory=mem,
                    score=final_sc,
                    vector_score=vec_map.get(mid, 0.0),
                    bm25_score=bm25_map.get(mid, 0.0),
                    rrf_score=rrf_scores[mid],
                    rerank_score=rerank_map.get(mid),
                    decay_factor=decay,
                    recall_boost=boost,
                )
            )

        if pq.temporal_intent == "first_mention":
            # Keep top relevant items, then sort chronologically earliest first
            results.sort(key=lambda r: r.score, reverse=True)
            results = sorted(results[:k], key=lambda r: r.memory.event_time)
        else:
            results.sort(key=lambda r: r.score, reverse=True)
            results = results[:k]

        if record_recall and as_of_time is None:
            # Never mutate live recall stats during historical Past Self reads
            self.db.increment_recall([r.memory.memory_id for r in results])

        return results, pq

    @staticmethod
    def build_grounded_context(results: list[RetrievalResult]) -> str:
        if not results:
            return "【未检索到与当前问题直接相关的历史记忆记录】"
        lines = ["以下为检索到的真实历史记忆（严禁编造记录中不存在的事实）："]
        for r in results:
            m = r.memory
            date_str = m.event_time.strftime("%Y-%m-%d")
            pin_mark = "[置顶]" if m.pinned else ""
            lines.append(
                f"[{m.memory_id}]{pin_mark} ({date_str} | 类型:{m.memory_type.value} | "
                f"来源:{m.source_id or '直接记录'} | 重要度:{m.importance:.2f}) {m.content}"
            )
        return "\n".join(lines)
