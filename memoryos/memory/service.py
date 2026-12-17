from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memoryos.config import MemoryOSConfig
from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel, RoleType
from memoryos.domain.models import (
    AIIdentityProfile,
    AuditRecord,
    Conversation,
    EntityRelation,
    EraSnapshot,
    MemoryItem,
    Message,
    RetrievalResult,
    TombstoneRecord,
    utc_now,
)
from memoryos.memory.extractor import ExtractionResult, MemoryExtractor, compute_content_hash
from memoryos.memory.identity import AIIdentityManager
from memoryos.memory.past_self import PastSelfChatResponse, PastSelfEngine
from memoryos.providers.embedding import EmbeddingProvider, build_embedding_provider
from memoryos.providers.llm import LLMProvider, LLMRouter
from memoryos.providers.reranker import RerankerProvider, build_reranker_provider
from memoryos.retrieval.pipeline import HybridRetrievalPipeline
from memoryos.retrieval.vector_index import FaissVectorIndex
from memoryos.security.privacy import PrivacyRoutingDecision
from memoryos.storage.database import MemoryDatabase
from memoryos.storage.ledger import CanonicalLedger

logger = logging.getLogger(__name__)


class MemoryService:
    """
    Unified orchestrator for MemoryOS (拾忆).

    Every durable mutation follows the Canonical-Ledger-First contract:
      1. Append to UTF-8 JSONL CanonicalLedger (`data/ledger/*.jsonl`)
      2. Project to derived SQLite (`data/db/memoryos.db`)
      3. Sync vector representation to FAISS (`data/indexes/faiss.index`)
      4. Record AuditRecord for security & traceability
    """

    def __init__(
        self,
        config: MemoryOSConfig,
        *,
        embedder: EmbeddingProvider | None = None,
        reranker: RerankerProvider | None = None,
        llm_providers: dict[str, LLMProvider] | None = None,
    ) -> None:
        self.config = config
        self.config.ensure_dirs()

        self.ledger = CanonicalLedger(config.data_dir, schema_version=config.schema_version)
        self.db = MemoryDatabase(config.db_path)
        self.embedder = embedder or build_embedding_provider(config.embedding)
        self.reranker = reranker or build_reranker_provider(config.reranker)
        self.vector_index = FaissVectorIndex(config.index_dir, self.embedder)
        self.router = LLMRouter(config.llm, providers=llm_providers)
        self.retrieval = HybridRetrievalPipeline(
            db=self.db,
            vector_index=self.vector_index,
            settings=config.retrieval,
            reranker=self.reranker,
        )
        self.extractor = MemoryExtractor(router=self.router)
        self.identity = AIIdentityManager(self.ledger, self.db)
        self.past_self = PastSelfEngine(self.ledger, self.db, self.retrieval, self.router)

        # Ensure initial AI Identity archive exists
        self.identity.get_or_create()

    # ==================== Audit ====================
    def log_audit(
        self,
        action: str,
        *,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
        provider_used: str | None = None,
        allowed: bool = True,
        detail: str = "",
        actor: str = "user",
    ) -> AuditRecord:
        rec = AuditRecord(
            action=action,
            actor=actor,
            privacy_level=privacy_level,
            provider_used=provider_used,
            allowed=allowed,
            detail=detail,
        )
        self.ledger.append("audit", rec)
        self.db.save_audit(rec)
        return rec

    # ==================== Memory Lifecycle ====================
    def add_memory(self, mem: MemoryItem, *, index_now: bool = True) -> MemoryItem:
        if not mem.content_hash:
            mem.content_hash = compute_content_hash(mem.content)
        if mem.origin_kind == OriginKind.MODEL_INFERRED and mem.status == MemoryStatus.ACTIVE:
            # Never store unconfirmed model inference as active truth
            mem.status = MemoryStatus.PENDING_REVIEW

        self.ledger.append("memories", mem)
        self.db.upsert_memory(mem)
        if index_now and mem.status in (MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED):
            self._index_memory(mem)
        self.past_self.invalidate_cache()
        self.log_audit("add_memory", privacy_level=mem.privacy_level, detail=f"{mem.memory_id} ({mem.memory_type.value})")
        return mem

    def _index_memory(self, mem: MemoryItem) -> None:
        if self.vector_index.needs_rebuild():
            self.rebuild_vector_index()
        else:
            text = f"{mem.summary} {mem.content} {' '.join(mem.related_entities)} {' '.join(mem.tags)}"
            self.vector_index.add_items([(mem.memory_id, text)])

    def correct_memory(
        self,
        memory_id: str,
        new_content: str,
        *,
        new_summary: str | None = None,
        effective_time: datetime | None = None,
    ) -> MemoryItem:
        """
        Non-destructive memory correction:
        Marks old memory as SUPERSEDED with `valid_to = effective_time` and
        creates a new version linked via `supersedes_id`.
        """
        old = self.db.get_memory(memory_id)
        if old is None:
            raise ValueError(f"未找到记忆: {memory_id}")
        now = effective_time or utc_now()
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)

        old.valid_to = now
        old.status = MemoryStatus.SUPERSEDED
        old.updated_at = utc_now()
        self.ledger.append("memories", old)
        self.db.upsert_memory(old)

        new_mem = MemoryItem(
            memory_type=old.memory_type,
            content=new_content,
            summary=new_summary or new_content[:70],
            event_time=now,
            source_created_at=now,
            imported_at=utc_now(),
            known_at=now,
            valid_from=now,
            valid_to=None,
            importance=max(old.importance, 0.75),
            confidence=1.0,
            origin_kind=OriginKind.USER_CORRECTED,
            status=MemoryStatus.ACTIVE,
            privacy_level=old.privacy_level,
            source_id=old.source_id,
            related_entities=list(old.related_entities),
            tags=list(old.tags),
            version=old.version + 1,
            supersedes_id=old.memory_id,
            pinned=old.pinned,
            content_hash=compute_content_hash(new_content),
        )
        self.add_memory(new_mem)
        self.log_audit("correct_memory", privacy_level=new_mem.privacy_level, detail=f"{old.memory_id} -> {new_mem.memory_id}")
        return new_mem

    def confirm_inference(self, memory_id: str) -> MemoryItem:
        """Promote a `pending_review` model inference to confirmed `active` fact."""
        mem = self.db.get_memory(memory_id)
        if mem is None:
            raise ValueError(f"未找到记忆: {memory_id}")
        mem.status = MemoryStatus.ACTIVE
        mem.origin_kind = OriginKind.USER_CORRECTED
        mem.confidence = 1.0
        mem.updated_at = utc_now()
        self.ledger.append("memories", mem)
        self.db.upsert_memory(mem)
        self._index_memory(mem)
        self.past_self.invalidate_cache()
        self.log_audit("confirm_inference", privacy_level=mem.privacy_level, detail=memory_id)
        return mem

    def pin_memory(self, memory_id: str, pinned: bool = True) -> MemoryItem:
        mem = self.db.get_memory(memory_id)
        if mem is None:
            raise ValueError(f"未找到记忆: {memory_id}")
        mem.pinned = pinned
        mem.updated_at = utc_now()
        self.ledger.append("memories", mem)
        self.db.upsert_memory(mem)
        self.log_audit("pin_memory", privacy_level=mem.privacy_level, detail=f"{memory_id} pinned={pinned}")
        return mem

    def delete_memory_permanently(
        self,
        memory_id: str,
        *,
        reason: str = "user_permanent_delete",
        compact_ledger: bool = False,
    ) -> TombstoneRecord:
        """
        Honor the user's right to permanent deletion:
          1. Write TombstoneRecord to ledger & SQLite
          2. Hard delete from SQLite
          3. Rebuild FAISS index so deleted vectors never resurface
          4. Optionally physically compact JSONL ledger to purge original line
        """
        mem = self.db.get_memory(memory_id)
        privacy = mem.privacy_level if mem else PrivacyLevel.PRIVATE

        tb = TombstoneRecord(target_kind="memory", target_id=memory_id, reason=reason)
        self.ledger.append("tombstones", tb)
        self.db.save_tombstone(tb)
        self.db.delete_memory_hard(memory_id)
        self.rebuild_vector_index()
        self.past_self.invalidate_cache()
        self.log_audit("delete_memory_permanently", privacy_level=privacy, detail=f"{memory_id} compact={compact_ledger}")
        if compact_ledger:
            self.ledger.compact()
        return tb

    def add_relation(self, rel: EntityRelation) -> EntityRelation:
        self.ledger.append("relations", rel)
        self.db.upsert_relation(rel)
        self.past_self.invalidate_cache()
        return rel

    # ==================== Chat & Extraction ====================
    async def chat(
        self,
        user_text: str,
        *,
        conversation_id: str | None = None,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
        auto_extract: bool = True,
        use_llm_extractor: bool = False,
        requested_provider: str | None = None,
        explicit_cloud_consent: bool = False,
        top_k: int | None = None,
    ) -> dict[str, Any]:
        # 1. Persist conversation & user message first
        if conversation_id is None:
            conv = Conversation(title=user_text[:28], source="native", privacy_level=privacy_level)
            self.ledger.append("conversations", conv)
            self.db.upsert_conversation(conv)
            conversation_id = conv.conversation_id

        user_msg = Message(
            conversation_id=conversation_id,
            role=RoleType.USER,
            content=user_text,
            privacy_level=privacy_level,
        )
        self.ledger.append("messages", user_msg)
        self.db.upsert_message(user_msg)

        # 2. Retrieve relevant memories
        results, parsed_query = self.retrieval.retrieve(user_text, top_k=top_k)
        grounded_ctx = self.retrieval.build_grounded_context(results)
        sys_prompt = self.identity.build_system_prompt(grounded_ctx)

        # Collect privacy levels of BOTH current input and retrieved memories!
        involved_privacy = [privacy_level] + [r.memory.privacy_level for r in results]

        # Include recent working memory from this conversation
        recent = self.db.list_messages(conversation_id=conversation_id, limit=12)
        llm_messages = [{"role": "system", "content": sys_prompt}]
        for m in recent[-10:]:
            llm_messages.append({"role": m.role.value, "content": m.content})

        llm_resp, decision = await self.router.route_and_generate(
            llm_messages,
            privacy_levels=involved_privacy,
            requested_provider=requested_provider,
            explicit_cloud_consent=explicit_cloud_consent,
        )

        # 3. Persist assistant reply
        asst_msg = Message(
            conversation_id=conversation_id,
            parent_message_id=user_msg.message_id,
            role=RoleType.ASSISTANT,
            content=llm_resp.content,
            privacy_level=privacy_level,
            metadata={"provider": llm_resp.provider, "model": llm_resp.model},
        )
        self.ledger.append("messages", asst_msg)
        self.db.upsert_message(asst_msg)

        # 4. Optional authorized automatic memory extraction
        extraction: ExtractionResult | None = None
        if auto_extract:
            existing = self.db.list_memories(limit=2000)
            extraction = await self.extractor.extract_from_messages(
                [user_msg],
                existing,
                use_llm=use_llm_extractor,
                explicit_cloud_consent=explicit_cloud_consent,
            )
            for old_mem, _ in extraction.conflicts_detected:
                self.ledger.append("memories", old_mem)
                self.db.upsert_memory(old_mem)
            for new_mem in extraction.memories:
                self.add_memory(new_mem)
            for rel in extraction.relations:
                self.add_relation(rel)

        self.log_audit(
            "chat",
            privacy_level=privacy_level,
            provider_used=llm_resp.provider,
            allowed=True,
            detail=f"conv={conversation_id} retrieved={len(results)} route={decision.reason}",
        )

        return {
            "conversation_id": conversation_id,
            "user_message_id": user_msg.message_id,
            "assistant_message_id": asst_msg.message_id,
            "reply": llm_resp.content,
            "provider": llm_resp.provider,
            "model": llm_resp.model,
            "is_local": llm_resp.is_local,
            "latency_ms": llm_resp.latency_ms,
            "routing_reason": decision.reason,
            "retrieved_memories": [
                {
                    "memory_id": r.memory.memory_id,
                    "content": r.memory.content,
                    "event_time": r.memory.event_time.isoformat(),
                    "score": round(r.score, 4),
                    "source_id": r.memory.source_id,
                }
                for r in results
            ],
            "extracted_memory_ids": [m.memory_id for m in extraction.memories] if extraction else [],
            "conflicts_detected": len(extraction.conflicts_detected) if extraction else 0,
            "temporal_intent": parsed_query.temporal_intent,
        }

    # ==================== Past Self Shortcuts ====================
    def build_era_snapshot(self, cutoff_time: datetime, *, label: str | None = None, start_time: datetime | None = None) -> EraSnapshot:
        return self.past_self.build_era_snapshot(cutoff_time, label=label, start_time=start_time, persist=True)

    async def chat_with_past_self(
        self,
        question: str,
        cutoff_time: datetime,
        *,
        label: str | None = None,
        start_time: datetime | None = None,
        requested_provider: str | None = None,
        explicit_cloud_consent: bool = False,
    ) -> PastSelfChatResponse:
        resp = await self.past_self.chat_with_past_self(
            question,
            cutoff_time,
            label=label,
            start_time=start_time,
            requested_provider=requested_provider,
            explicit_cloud_consent=explicit_cloud_consent,
        )
        self.log_audit(
            "past_self_chat",
            provider_used=resp.provider,
            detail=f"cutoff={cutoff_time.isoformat()} hits={len(resp.retrieved_memories)}",
        )
        return resp

    def record_cross_time_reply(
        self,
        *,
        past_memory_id: str,
        reply_content: str,
        reply_time: datetime | None = None,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
    ) -> MemoryItem:
        mem = self.past_self.record_cross_time_reply(
            past_memory_id=past_memory_id,
            reply_content=reply_content,
            reply_time=reply_time,
            privacy_level=privacy_level,
        )
        self._index_memory(mem)
        self.log_audit("cross_time_reply", privacy_level=privacy_level, detail=f"{mem.memory_id} -> {past_memory_id}")
        return mem

    # ==================== Timeline, Indexes, Model Switching ====================
    def get_timeline(self, *, year: int | None = None, memory_type: MemoryType | None = None) -> dict[str, list[dict[str, Any]]]:
        start = datetime(year, 1, 1, tzinfo=timezone.utc) if year else None
        end = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc) if year else None
        mems = self.db.list_memories(
            memory_types=[memory_type] if memory_type else None,
            start_time=start,
            end_time=end,
            limit=2000,
        )
        grouped: dict[str, list[dict[str, Any]]] = {}
        for m in mems:
            key = m.event_time.strftime("%Y-%m")
            grouped.setdefault(key, []).append(
                {
                    "memory_id": m.memory_id,
                    "memory_type": m.memory_type.value,
                    "content": m.content,
                    "summary": m.summary,
                    "event_time": m.event_time.isoformat(),
                    "importance": m.importance,
                    "pinned": m.pinned,
                    "tags": m.tags,
                    "related_entities": m.related_entities,
                    "linked_memory_ids": m.linked_memory_ids,
                }
            )
        return dict(sorted(grouped.items(), reverse=True))

    def rebuild_vector_index(self, new_embedder: EmbeddingProvider | None = None) -> dict[str, Any]:
        """Rebuild FAISS index atomically from all non-deleted active/superseded memories."""
        all_mems = self.db.list_memories(
            statuses=[MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED],
            limit=50000,
        )
        items = [
            (m.memory_id, f"{m.summary} {m.content} {' '.join(m.related_entities)} {' '.join(m.tags)}")
            for m in all_mems
        ]
        meta = self.vector_index.rebuild_atomic(items, new_embedder=new_embedder)
        if new_embedder is not None:
            self.embedder = new_embedder
        self.log_audit("rebuild_vector_index", detail=f"model={meta['embedding_model']} dim={meta['dimension']} count={meta['count']}")
        return meta

    def switch_llm(self, provider_name: str, reason: str = "用户切换默认模型") -> AIIdentityProfile:
        self.router.switch_default_cloud(provider_name)
        prov = self.router.providers[provider_name]
        profile = self.identity.record_model_switch(provider_name, prov.model, reason=reason)
        self.log_audit("switch_llm", provider_used=provider_name, detail=f"model={prov.model}")
        return profile

    def get_stats(self) -> dict[str, Any]:
        convs = self.db.list_conversations(limit=100000)
        mems = self.db.list_memories(statuses=[MemoryStatus.ACTIVE, MemoryStatus.PENDING_REVIEW, MemoryStatus.SUPERSEDED], limit=100000)
        rels = self.db.list_relations(limit=100000)
        snaps = self.db.list_snapshots()
        ident = self.identity.get_or_create()
        return {
            "data_dir": str(self.config.data_dir),
            "schema_version": self.db.get_schema_version(),
            "conversations": len(convs),
            "memories_total": len(mems),
            "memories_active": sum(1 for m in mems if m.status == MemoryStatus.ACTIVE),
            "memories_pending_review": sum(1 for m in mems if m.status == MemoryStatus.PENDING_REVIEW),
            "relations": len(rels),
            "snapshots": len(snaps),
            "ai_name": ident.ai_name,
            "identity_version": ident.version,
            "default_cloud_provider": self.config.llm.default_cloud_provider,
            "local_provider": self.config.llm.local_provider,
            "embedding_model": self.vector_index.meta.get("embedding_model", self.embedder.model_name),
            "embedding_dim": self.vector_index.meta.get("dimension", self.embedder.dimension),
            "vector_count": self.vector_index.meta.get("count", 0),
        }
