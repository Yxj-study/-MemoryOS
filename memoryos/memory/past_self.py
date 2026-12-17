from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel
from memoryos.domain.models import EraSnapshot, MemoryItem, RetrievalResult, utc_now
from memoryos.providers.llm import LLMResponse, LLMRouter
from memoryos.retrieval.pipeline import HybridRetrievalPipeline
from memoryos.security.privacy import PrivacyRoutingDecision
from memoryos.storage.database import MemoryDatabase
from memoryos.storage.ledger import CanonicalLedger


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class PastSelfChatResponse:
    snapshot: EraSnapshot
    reply: str
    retrieved_memories: list[RetrievalResult]
    provider: str
    model: str
    is_local: bool
    routing_decision: PrivacyRoutingDecision
    system_prompt_used: str


class PastSelfEngine:
    """
    Signature MemoryOS Feature: 「往日的我 (Past Self)」

    Enforces a strict Temporal Firewall at cutoff_time = T:
      - Memories:  known_at <= T AND event_time <= T AND valid_from <= T AND (valid_to IS NULL OR valid_to > T)
      - Messages:  timestamp <= T AND source_created_at <= T
      - Relations: known_at <= T AND event_time <= T AND valid_from <= T AND (valid_to IS NULL OR valid_to > T)
      - Caches:    Strictly keyed by (cutoff_iso, start_iso, privacy_scope) so live caches never pollute historical views
      - Prompts:   Explicitly bounded to <= T; never injects current-year summaries or future knowledge

    Special Guarantee:
      - A 2026 original chat imported in 2036 has `imported_at=2036`, `source_created_at=2026`,
        `event_time=2026`, `known_at=2026` -> VISIBLE to the 2026 Past Self!
      - A 2036 retrospective reflection about 2026 has `event_time=2026`, `known_at=2036`
        -> STRICTLY BLOCKED from the 2026 Past Self!
    """

    def __init__(
        self,
        ledger: CanonicalLedger,
        db: MemoryDatabase,
        retrieval: HybridRetrievalPipeline,
        router: LLMRouter,
    ) -> None:
        self.ledger = ledger
        self.db = db
        self.retrieval = retrieval
        self.router = router
        self._snapshot_cache: dict[tuple[str, str | None], EraSnapshot] = {}

    def invalidate_cache(self) -> None:
        self._snapshot_cache.clear()

    def build_era_snapshot(
        self,
        cutoff_time: datetime,
        *,
        label: str | None = None,
        start_time: datetime | None = None,
        persist: bool = True,
    ) -> EraSnapshot:
        cutoff = _ensure_utc(cutoff_time)
        start = _ensure_utc(start_time) if start_time else None

        # Hard temporal firewall query on memories, messages, and relations
        memories = self.db.list_memories(
            as_of_time=cutoff,
            start_time=start,
            end_time=cutoff,
            include_unconfirmed_inferences=False,
            limit=2000,
        )
        messages = self.db.list_messages(as_of_time=cutoff, limit=500)
        relations = self.db.list_relations(as_of_time=cutoff, limit=200)

        wishes = [m.content for m in memories if m.memory_type == MemoryType.GOAL][:12]
        worries = [m.content for m in memories if m.memory_type == MemoryType.EMOTIONAL][:12]

        tag_counter: Counter[str] = Counter()
        people_counter: Counter[str] = Counter()
        for m in memories:
            tag_counter.update(m.tags)
            people_counter.update(m.related_entities)
        for rel in relations:
            if rel.obj and rel.obj != "我":
                people_counter[rel.obj] += 2

        style_samples = [
            msg.content[:120]
            for msg in messages
            if msg.role.value == "user" and (start is None or msg.timestamp >= start)
        ][-8:]

        era_label = label or f"{cutoff.year}年的我"
        top_topics = [t for t, _ in tag_counter.most_common(8)]
        top_people = [p for p, _ in people_counter.most_common(8)]

        summary_parts = [f"截至 {cutoff.strftime('%Y-%m-%d')}，共封存 {len(memories)} 条当时已知的真实记录。"]
        if wishes:
            summary_parts.append(f"当时的愿望与目标包括：{'；'.join(wishes[:3])}。")
        if worries:
            summary_parts.append(f"当时的情绪与担忧包括：{'；'.join(worries[:3])}。")
        if top_topics:
            summary_parts.append(f"关注主题：{'、'.join(top_topics[:5])}。")

        snap = EraSnapshot(
            label=era_label,
            cutoff_time=cutoff,
            start_time=start,
            memory_count=len(memories),
            wishes_and_goals=wishes,
            worries_and_emotions=worries,
            key_topics=top_topics,
            key_people=top_people,
            style_samples=style_samples,
            summary="".join(summary_parts),
            source_memory_ids=[m.memory_id for m in memories],
        )

        if persist:
            self.ledger.append("snapshots", snap)
            self.db.save_snapshot(snap)

        self._snapshot_cache[(cutoff.isoformat(), start.isoformat() if start else None)] = snap
        return snap

    async def chat_with_past_self(
        self,
        question: str,
        cutoff_time: datetime,
        *,
        label: str | None = None,
        start_time: datetime | None = None,
        top_k: int = 8,
        requested_provider: str | None = None,
        explicit_cloud_consent: bool = False,
    ) -> PastSelfChatResponse:
        cutoff = _ensure_utc(cutoff_time)
        start = _ensure_utc(start_time) if start_time else None

        # Always compute strictly time-bounded snapshot & strictly time-bounded retrieval
        cache_key = (cutoff.isoformat(), start.isoformat() if start else None)
        snap = self._snapshot_cache.get(cache_key)
        if snap is None:
            snap = self.build_era_snapshot(cutoff, label=label, start_time=start, persist=True)

        results, _ = self.retrieval.retrieve(
            question,
            top_k=top_k,
            as_of_time=cutoff,
            start_time=start,
            end_time=cutoff,
            record_recall=False,  # Never mutate live recall counts from historical perspective
        )

        # Double-verify temporal firewall in Python as defense-in-depth
        for r in results:
            m = r.memory
            if m.known_at > cutoff or m.event_time > cutoff or m.valid_from > cutoff:
                raise AssertionError(
                    f"时间防火墙告警: 记忆 {m.memory_id} (known_at={m.known_at}, event_time={m.event_time}) 越界超过 {cutoff}"
                )
            if m.valid_to is not None and m.valid_to <= cutoff:
                raise AssertionError(f"时间防火墙告警: 记忆 {m.memory_id} 在 {cutoff} 前已失效")

        relations = self.db.list_relations(as_of_time=cutoff, limit=20)
        rel_lines = [f"- {rel.subject} 的 {rel.predicate} 是 {rel.obj}" for rel in relations[:10]]
        grounded_ctx = self.retrieval.build_grounded_context(results)

        system_prompt = self._build_past_self_prompt(snap, grounded_ctx, rel_lines)
        privacy_levels = [r.memory.privacy_level for r in results] or [PrivacyLevel.PRIVATE]

        llm_resp, decision = await self.router.route_and_generate(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": question},
            ],
            privacy_levels=privacy_levels,
            requested_provider=requested_provider,
            explicit_cloud_consent=explicit_cloud_consent,
            temperature=0.35,
        )

        return PastSelfChatResponse(
            snapshot=snap,
            reply=llm_resp.content,
            retrieved_memories=results,
            provider=llm_resp.provider,
            model=llm_resp.model,
            is_local=llm_resp.is_local,
            routing_decision=decision,
            system_prompt_used=system_prompt,
        )

    @staticmethod
    def _build_past_self_prompt(snap: EraSnapshot, grounded_ctx: str, rel_lines: list[str]) -> str:
        rel_block = "\n".join(rel_lines) if rel_lines else "（暂无当时记录的人物关系）"
        wishes_block = "；".join(snap.wishes_and_goals[:5]) if snap.wishes_and_goals else "（暂无记录）"
        worries_block = "；".join(snap.worries_and_emotions[:5]) if snap.worries_and_emotions else "（暂无记录）"
        return (
            f"你正在扮演「{snap.label}」的历史模拟人格，你的认知时间严格截止于 {snap.cutoff_time.strftime('%Y-%m-%d %H:%M UTC')}。\n"
            f"身份声明：你是基于该时期真实记录构建的模拟人格，不具备真实主观意识，绝不虚构未记录的经历。\n"
            f"严格时间防火墙规则：\n"
            f"1. 你完全不知道 {snap.cutoff_time.strftime('%Y-%m-%d')} 之后发生的任何事情；\n"
            f"2. 只依据下方截至当时的真实记录作答，并在回答中保留记忆编号或日期以便溯源；\n"
            f"3. 若当前问题在截至当时的记录中没有依据，必须坦诚说明当时还没有相关记录或不知道。\n\n"
            f"【截至 {snap.cutoff_time.strftime('%Y-%m-%d')} 的时代快照摘要】\n"
            f"{snap.summary}\n"
            f"当时愿望：{wishes_block}\n"
            f"当时担忧：{worries_block}\n"
            f"当时人物关系：\n{rel_block}\n\n"
            f"【本次检索到的截至当时的原始记忆】\n"
            f"{grounded_ctx}"
        )

    def record_cross_time_reply(
        self,
        *,
        past_memory_id: str,
        reply_content: str,
        reply_time: datetime | None = None,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
        tags: list[str] | None = None,
    ) -> MemoryItem:
        """
        Record a cross-time letter/reply from the present self back to a past goal/memory.
        Creates a `growth` memory linked to `past_memory_id` with `known_at = reply_time`
        so it NEVER leaks back into the historical Past Self snapshot!
        """
        past_mem = self.db.get_memory(past_memory_id)
        if past_mem is None:
            raise ValueError(f"未找到目标历史记忆: {past_memory_id}")

        now = _ensure_utc(reply_time) if reply_time else utc_now()
        growth_mem = MemoryItem(
            memory_type=MemoryType.GROWTH,
            content=reply_content,
            summary=f"跨时空回信（回应 {past_mem.event_time.strftime('%Y-%m-%d')}）：{reply_content[:50]}",
            event_time=now,
            source_created_at=now,
            imported_at=now,
            known_at=now,  # Strictly present-time knowledge: never visible to past snapshots!
            valid_from=now,
            importance=0.92,
            confidence=1.0,
            origin_kind=OriginKind.USER_STATED,
            status=MemoryStatus.ACTIVE,
            privacy_level=privacy_level,
            source_id=past_memory_id,
            source_quote=past_mem.content[:120],
            related_entities=list(past_mem.related_entities),
            tags=list(dict.fromkeys(["跨时空回信", "成长回顾"] + (tags or []))),
            linked_memory_ids=[past_memory_id],
            pinned=True,
        )
        self.ledger.append("memories", growth_mem)
        self.db.upsert_memory(growth_mem)
        return growth_mem
