from __future__ import annotations

import math
from datetime import datetime, timezone

from memoryos.config import RetrievalSettings
from memoryos.domain.models import MemoryItem


class ForgettingScorer:
    """
    Human-like memory retrieval prioritization:
      - High-importance memories decay much slower
      - Frequently recalled memories gain retrieval priority
      - Pinned memories are exempt from time decay and receive a pin bonus
      - Forgetting affects ONLY retrieval priority, never deletes underlying records
    """

    def __init__(self, settings: RetrievalSettings) -> None:
        self.settings = settings

    def compute_decay(self, mem: MemoryItem, reference_time: datetime) -> float:
        if mem.pinned:
            return 1.0
        anchor = mem.last_recalled_at or mem.event_time
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        if reference_time.tzinfo is None:
            reference_time = reference_time.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (reference_time - anchor).total_seconds() / 86400.0)
        effective_half_life = self.settings.forgetting_half_life_days * (1.0 + 2.0 * mem.importance)
        return math.exp(-age_days / max(1.0, effective_half_life))

    @staticmethod
    def compute_recall_boost(mem: MemoryItem) -> float:
        return min(1.0, math.log1p(max(0, mem.recall_count)) / math.log1p(20))

    def final_score(
        self,
        mem: MemoryItem,
        normalized_relevance: float,
        reference_time: datetime,
    ) -> tuple[float, float, float]:
        w = self.settings.weights
        decay = self.compute_decay(mem, reference_time)
        boost = self.compute_recall_boost(mem)
        pin_bonus = 1.0 if mem.pinned else 0.0
        score = (
            w.relevance * normalized_relevance
            + w.importance * mem.importance
            + w.recency_decay * decay
            + w.recall_boost * boost
            + w.pin_bonus * pin_bonus
        )
        return score, decay, boost
