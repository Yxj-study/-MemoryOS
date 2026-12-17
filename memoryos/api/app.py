from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from memoryos.api.web_ui import WEB_UI_HTML
from memoryos.config import MemoryOSConfig, load_config
from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel
from memoryos.domain.models import EntityRelation, MemoryItem, utc_now
from memoryos.importers.chatgpt import ChatGPTImporter
from memoryos.importers.documents import DocumentImporter
from memoryos.memory.service import MemoryService
from memoryos.migration.manager import MigrationManager
from memoryos.security.privacy import PrivacyRoutingError


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    auto_extract: bool = True
    requested_provider: str | None = None
    explicit_cloud_consent: bool = False
    top_k: int | None = None


class CreateMemoryRequest(BaseModel):
    content: str
    memory_type: MemoryType = MemoryType.EPISODIC
    summary: str = ""
    event_time: datetime | None = None
    known_at: datetime | None = None
    importance: float = Field(default=0.7, ge=0.0, le=1.0)
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    origin_kind: OriginKind = OriginKind.USER_STATED
    related_entities: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    pinned: bool = False


class SearchMemoryRequest(BaseModel):
    query: str
    top_k: int = 8
    as_of_time: datetime | None = None
    memory_types: list[MemoryType] | None = None


class CorrectMemoryRequest(BaseModel):
    new_content: str
    new_summary: str | None = None


class PinRequest(BaseModel):
    pinned: bool = True


class CreateRelationRequest(BaseModel):
    subject: str
    predicate: str
    obj: str
    description: str = ""
    event_time: datetime | None = None
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE


class SnapshotRequest(BaseModel):
    cutoff_time: datetime
    label: str | None = None
    start_time: datetime | None = None


class PastSelfChatRequest(BaseModel):
    question: str
    cutoff_time: datetime
    label: str | None = None
    start_time: datetime | None = None
    requested_provider: str | None = None
    explicit_cloud_consent: bool = False


class CrossTimeReplyRequest(BaseModel):
    past_memory_id: str
    reply_content: str
    reply_time: datetime | None = None
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE


class IdentityPatchRequest(BaseModel):
    ai_name: str | None = None
    persona_description: str | None = None
    language_style: str | None = None
    user_address: str | None = None
    humor_level: float | None = None
    add_shared_expression: str | None = None
    change_note: str = "更新人格档案"


class ImportPathRequest(BaseModel):
    path: str
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    extract_memories: bool = True
    dry_run: bool = False


class SwitchModelRequest(BaseModel):
    provider_name: str
    reason: str = "API 切换默认模型"


class BackupRequest(BaseModel):
    output_path: str
    passphrase: str | None = None


def create_app(service: MemoryService | None = None, config: MemoryOSConfig | None = None) -> FastAPI:
    svc = service or MemoryService(config or load_config())
    app = FastAPI(
        title="MemoryOS (拾忆) API",
        version="0.1.0",
        description="面向数十年的个人长期记忆操作系统 API",
    )
    app.state.service = svc

    @app.get("/", response_class=HTMLResponse)
    async def root_ui() -> HTMLResponse:
        return HTMLResponse(WEB_UI_HTML)

    @app.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "app": "MemoryOS", "cn_name": "拾忆"}

    @app.get("/api/v1/stats")
    async def stats() -> dict[str, Any]:
        return svc.get_stats()

    # ==================== Chat ====================
    @app.post("/api/v1/chat")
    async def chat(req: ChatRequest) -> dict[str, Any]:
        try:
            return await svc.chat(
                req.message,
                conversation_id=req.conversation_id,
                privacy_level=req.privacy_level,
                auto_extract=req.auto_extract,
                requested_provider=req.requested_provider,
                explicit_cloud_consent=req.explicit_cloud_consent,
                top_k=req.top_k,
            )
        except PrivacyRoutingError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    # ==================== Memories ====================
    @app.get("/api/v1/memories")
    async def list_memories(
        memory_type: MemoryType | None = None,
        include_pending: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        mems = svc.db.list_memories(
            memory_types=[memory_type] if memory_type else None,
            include_unconfirmed_inferences=include_pending,
            limit=limit,
        )
        return [m.model_dump(mode="json") for m in mems]

    @app.post("/api/v1/memories")
    async def create_memory(req: CreateMemoryRequest) -> dict[str, Any]:
        now = utc_now()
        ev = req.event_time or now
        kn = req.known_at or ev
        mem = MemoryItem(
            memory_type=req.memory_type,
            content=req.content,
            summary=req.summary or req.content[:70],
            event_time=ev,
            source_created_at=ev,
            imported_at=now,
            known_at=kn,
            valid_from=ev,
            importance=req.importance,
            origin_kind=req.origin_kind,
            status=MemoryStatus.PENDING_REVIEW if req.origin_kind == OriginKind.MODEL_INFERRED else MemoryStatus.ACTIVE,
            privacy_level=req.privacy_level,
            related_entities=req.related_entities,
            tags=req.tags,
            pinned=req.pinned,
        )
        saved = svc.add_memory(mem)
        return saved.model_dump(mode="json")

    @app.post("/api/v1/memories/search")
    async def search_memories(req: SearchMemoryRequest) -> dict[str, Any]:
        results, pq = svc.retrieval.retrieve(
            req.query,
            top_k=req.top_k,
            as_of_time=req.as_of_time,
            memory_types=req.memory_types,
            record_recall=(req.as_of_time is None),
        )
        return {
            "temporal_intent": pq.temporal_intent,
            "year_filter": pq.year_filter,
            "results": [r.model_dump(mode="json") for r in results],
        }

    @app.post("/api/v1/memories/{memory_id}/pin")
    async def pin_memory(memory_id: str, req: PinRequest) -> dict[str, Any]:
        try:
            return svc.pin_memory(memory_id, pinned=req.pinned).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/memories/{memory_id}/correct")
    async def correct_memory(memory_id: str, req: CorrectMemoryRequest) -> dict[str, Any]:
        try:
            return svc.correct_memory(memory_id, req.new_content, new_summary=req.new_summary).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/memories/{memory_id}/confirm")
    async def confirm_memory(memory_id: str) -> dict[str, Any]:
        try:
            return svc.confirm_inference(memory_id).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.delete("/api/v1/memories/{memory_id}")
    async def delete_memory(memory_id: str, compact: bool = False) -> dict[str, Any]:
        tb = svc.delete_memory_permanently(memory_id, compact_ledger=compact)
        return tb.model_dump(mode="json")

    # ==================== Timeline, Conversations, Relations ====================
    @app.get("/api/v1/timeline")
    async def get_timeline(year: int | None = None, memory_type: MemoryType | None = None) -> dict[str, Any]:
        return svc.get_timeline(year=year, memory_type=memory_type)

    @app.get("/api/v1/conversations")
    async def list_conversations(limit: int = 100) -> list[dict[str, Any]]:
        return [c.model_dump(mode="json") for c in svc.db.list_conversations(limit=limit)]

    @app.get("/api/v1/conversations/{conversation_id}/messages")
    async def list_messages(conversation_id: str, limit: int = 500) -> list[dict[str, Any]]:
        return [m.model_dump(mode="json") for m in svc.db.list_messages(conversation_id=conversation_id, limit=limit)]

    @app.get("/api/v1/relations")
    async def list_relations() -> list[dict[str, Any]]:
        return [r.model_dump(mode="json") for r in svc.db.list_relations()]

    @app.post("/api/v1/relations")
    async def create_relation(req: CreateRelationRequest) -> dict[str, Any]:
        ev = req.event_time or utc_now()
        rel = EntityRelation(
            subject=req.subject,
            predicate=req.predicate,
            obj=req.obj,
            description=req.description,
            event_time=ev,
            known_at=ev,
            valid_from=ev,
            privacy_level=req.privacy_level,
        )
        return svc.add_relation(rel).model_dump(mode="json")

    # ==================== Past Self (往日的我) ====================
    @app.post("/api/v1/past-self/snapshot")
    async def create_snapshot(req: SnapshotRequest) -> dict[str, Any]:
        snap = svc.build_era_snapshot(req.cutoff_time, label=req.label, start_time=req.start_time)
        return snap.model_dump(mode="json")

    @app.get("/api/v1/past-self/snapshots")
    async def list_snapshots() -> list[dict[str, Any]]:
        return [s.model_dump(mode="json") for s in svc.db.list_snapshots()]

    @app.post("/api/v1/past-self/chat")
    async def past_self_chat(req: PastSelfChatRequest) -> dict[str, Any]:
        try:
            resp = await svc.chat_with_past_self(
                req.question,
                req.cutoff_time,
                label=req.label,
                start_time=req.start_time,
                requested_provider=req.requested_provider,
                explicit_cloud_consent=req.explicit_cloud_consent,
            )
            return {
                "snapshot": resp.snapshot.model_dump(mode="json"),
                "reply": resp.reply,
                "provider": resp.provider,
                "model": resp.model,
                "is_local": resp.is_local,
                "retrieved_memories": [r.model_dump(mode="json") for r in resp.retrieved_memories],
            }
        except PrivacyRoutingError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

    @app.post("/api/v1/past-self/reply")
    async def cross_time_reply(req: CrossTimeReplyRequest) -> dict[str, Any]:
        try:
            mem = svc.record_cross_time_reply(
                past_memory_id=req.past_memory_id,
                reply_content=req.reply_content,
                reply_time=req.reply_time,
                privacy_level=req.privacy_level,
            )
            return mem.model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ==================== AI Identity ====================
    @app.get("/api/v1/identity")
    async def get_identity() -> dict[str, Any]:
        return svc.identity.get_or_create().model_dump(mode="json")

    @app.get("/api/v1/identity/history")
    async def get_identity_history() -> list[dict[str, Any]]:
        return [p.model_dump(mode="json") for p in svc.identity.list_history()]

    @app.patch("/api/v1/identity")
    async def patch_identity(req: IdentityPatchRequest) -> dict[str, Any]:
        updated = svc.identity.evolve(
            ai_name=req.ai_name,
            persona_description=req.persona_description,
            language_style=req.language_style,
            user_address=req.user_address,
            humor_level=req.humor_level,
            add_shared_expression=req.add_shared_expression,
            change_note=req.change_note,
        )
        return updated.model_dump(mode="json")

    # ==================== Importers ====================
    @app.post("/api/v1/import/chatgpt")
    async def import_chatgpt(req: ImportPathRequest) -> dict[str, Any]:
        importer = ChatGPTImporter(svc)
        rep = await importer.import_file(
            Path(req.path),
            privacy_level=req.privacy_level,
            extract_memories=req.extract_memories,
            dry_run=req.dry_run,
        )
        return rep.__dict__

    @app.post("/api/v1/import/document")
    async def import_document(req: ImportPathRequest) -> dict[str, Any]:
        importer = DocumentImporter(svc)
        rep = await importer.import_file(
            Path(req.path),
            privacy_level=req.privacy_level,
            extract_memories=req.extract_memories,
            dry_run=req.dry_run,
        )
        return rep.__dict__

    # ==================== Models & Migration ====================
    @app.get("/api/v1/models")
    async def get_models() -> dict[str, Any]:
        return {
            "default_cloud_provider": svc.config.llm.default_cloud_provider,
            "local_provider": svc.config.llm.local_provider,
            "allow_private_to_cloud": svc.config.llm.allow_private_to_cloud,
            "strict_no_cloud_fallback": svc.config.llm.strict_no_cloud_fallback,
            "registered_providers": {
                name: {"model": p.model, "is_local": p.is_local}
                for name, p in svc.router.providers.items()
            },
            "embedding": {
                "model_name": svc.embedder.model_name,
                "dimension": svc.embedder.dimension,
            },
        }

    @app.post("/api/v1/models/switch")
    async def switch_model(req: SwitchModelRequest) -> dict[str, Any]:
        try:
            profile = svc.switch_llm(req.provider_name, reason=req.reason)
            return profile.model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/migration/backup")
    async def run_backup(req: BackupRequest) -> dict[str, Any]:
        mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
        return mgr.create_backup(Path(req.output_path), passphrase=req.passphrase)

    @app.post("/api/v1/migration/verify")
    async def run_verify() -> dict[str, Any]:
        mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
        return mgr.verify()

    @app.post("/api/v1/migration/rebuild-index")
    async def run_rebuild_index() -> dict[str, Any]:
        return svc.rebuild_vector_index()

    return app
