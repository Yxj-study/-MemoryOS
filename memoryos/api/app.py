from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from memoryos.api.web_ui import WEB_UI_HTML
from memoryos.config import LLMProviderConfig, MemoryOSConfig, load_config
from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel, RoleType
from memoryos.domain.models import Conversation, EntityRelation, MemoryItem, Message, utc_now
from memoryos.importers.chatgpt import ChatGPTImporter
from memoryos.importers.documents import DocumentImporter
from memoryos.importers.jobs import ImportJobManager
from memoryos.memory.service import MemoryService
from memoryos.migration.manager import MigrationManager
from memoryos.providers.embedding import BGEM3EmbeddingProvider, LocalHashEmbeddingProvider
from memoryos.providers.llm import OllamaProvider, OpenAICompatibleProvider
from memoryos.security.hardware import detect_hardware
from memoryos.security.privacy import PrivacyRoutingError
from memoryos.security.secrets import SecretStore
from memoryos.storage.settings_store import (
    LifeMilestone,
    LifeStage,
    MemoryAlbum,
    ProviderRuntimeOverride,
)
from memoryos.sync import SyncManager, get_lan_ipv4


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    auto_extract: bool = True
    requested_provider: str | None = None
    explicit_cloud_consent: bool = False
    top_k: int | None = None
    ephemeral: bool = False
    require_extract_confirm: bool = False


class RenameConversationRequest(BaseModel):
    title: str


class EditMessageRequest(BaseModel):
    content: str


class SaveMessageAsMemoryRequest(BaseModel):
    memory_type: MemoryType = MemoryType.EPISODIC
    importance: float = Field(default=0.8, ge=0.0, le=1.0)
    tags: list[str] = Field(default_factory=list)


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
    privacy_levels: list[PrivacyLevel] | None = None


class CorrectMemoryRequest(BaseModel):
    new_content: str
    new_summary: str | None = None


class MergeMemoriesRequest(BaseModel):
    memory_ids: list[str]
    merged_content: str
    merged_summary: str = ""
    memory_type: MemoryType | None = None


class PinRequest(BaseModel):
    pinned: bool = True


class FavoriteToggleRequest(BaseModel):
    favorited: bool = True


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
    ai_nickname: str | None = None
    avatar_style: str | None = None
    persona_description: str | None = None
    language_style: str | None = None
    user_address: str | None = None
    humor_level: float | None = None
    add_shared_expression: str | None = None
    add_shared_experience: dict[str, Any] | None = None
    change_note: str = "更新人格档案"


class ImportPathRequest(BaseModel):
    path: str
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    extract_memories: bool = True
    dry_run: bool = False


class StartChatGPTJobRequest(BaseModel):
    upload_token: str
    selected_indices: list[int] | None = None
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    extract_memories: bool = True


class SwitchModelRequest(BaseModel):
    provider_name: str
    reason: str = "用户切换默认模型"


class UpsertProviderRequest(BaseModel):
    kind: str = "openai_compatible"
    label: str = ""
    base_url: str = ""
    model: str = ""
    api_key: str | None = None  # Written strictly to OS Keyring, never settings.json
    max_context_tokens: int = 32768
    max_tokens: int = 2048
    temperature: float = 0.4
    timeout_sec: float = 60.0


class EmbeddingUpdateRequest(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    backend: str = "local-hash"  # bge-m3 | local-hash | custom
    model_name: str = ""
    device: str = "auto"  # auto | cpu | cuda
    hash_dim: int = 256
    action: str = "apply"  # apply | unload | rebuild


class BackupRequest(BaseModel):
    output_path: str
    passphrase: str | None = None


class ExportDownloadRequest(BaseModel):
    passphrase: str | None = None


class OnboardingCompleteRequest(BaseModel):
    user_name: str = ""
    ai_name: str = "拾忆"
    ai_nickname: str = ""
    avatar_style: str = "wutong-teal"
    speaking_style: str | None = None
    run_mode: str | None = None
    user_address: str = ""
    default_provider: str | None = None


class SettingsPatchRequest(BaseModel):
    display_name: str | None = None
    bio: str | None = None
    avatar_text: str | None = None
    theme: str | None = None
    font_size: str | None = None
    auto_extract_memory: bool | None = None
    allow_private_to_cloud: bool | None = None
    auto_backup_enabled: bool | None = None
    auto_backup_interval_days: int | None = None
    run_mode: str | None = None
    lan_sync_enabled: bool | None = None
    app_lock_pin_hash: str | None = None
    life_stages: list[LifeStage] | None = None


class RunModeUpdateRequest(BaseModel):
    run_mode: str  # light | balanced | local_only


class PairInitRequest(BaseModel):
    port: int = 8000
    ttl_seconds: int = 300


class PairClaimRequest(BaseModel):
    code: str
    device_id: str
    device_name: str = "移动设备"
    platform: str = "android"


class SyncPullRequest(BaseModel):
    since: str | None = None
    limit: int = 500


class SyncPushRequest(BaseModel):
    memories: list[dict[str, Any]] = Field(default_factory=list)


class CreateAlbumRequest(BaseModel):
    title: str
    description: str = ""
    tone: str = "teal"
    memory_ids: list[str] = Field(default_factory=list)
    conversation_ids: list[str] = Field(default_factory=list)


class CreateMilestoneRequest(BaseModel):
    year: int
    month: int | None = None
    title: str
    description: str = ""
    stage: str = ""
    linked_memory_ids: list[str] = Field(default_factory=list)


def _dir_size_and_count(path: Path) -> dict[str, int]:
    if not path.exists():
        return {"bytes": 0, "files": 0}
    total = 0
    count = 0
    for p in path.rglob("*"):
        if p.is_file():
            total += p.stat().st_size
            count += 1
    return {"bytes": total, "files": count}


def _resolve_frontend_dist() -> Path | None:
    env_dist = os.environ.get("MEMORYOS_FRONTEND_DIST")
    candidates = []
    if env_dist:
        candidates.append(Path(env_dist))
    # PyInstaller frozen bundle
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(getattr(sys, "_MEIPASS")) / "frontend_dist")
    # Standard repo layout: E:\MemoryOS\frontend\dist
    candidates.append(Path(__file__).resolve().parents[2] / "frontend" / "dist")
    for c in candidates:
        if c.is_dir() and (c / "index.html").is_file():
            return c
    return None


def create_app(service: MemoryService | None = None, config: MemoryOSConfig | None = None) -> FastAPI:
    svc = service or MemoryService(config or load_config())
    job_mgr = ImportJobManager(svc)
    sync_mgr = SyncManager(svc.db)
    local_auth_token = os.environ.get("MEMORYOS_LOCAL_AUTH_TOKEN", "").strip()

    app = FastAPI(
        title="MemoryOS (拾忆) API",
        version="0.1.0-beta",
        description="让记忆独立于模型，让经历跨越时间 — Local-First 个人长期记忆操作系统 API",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:4173",
            "http://localhost:4173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
            "http://127.0.0.1:8080",
            "http://localhost:8080",
            "capacitor://localhost",
            "http://localhost",
            "https://localhost",
        ],
        allow_origin_regex=r"^https?://(127\.0\.0\.1|localhost|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+)(:\d+)?$",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def local_origin_and_token_guard(request: Request, call_next: Any) -> Any:
        # Enforce optional local desktop bearer token & prevent arbitrary external websites reading local API
        path = request.url.path
        if path.startswith("/api/v1/") and path not in ("/api/v1/health", "/api/v1/sync/pair/claim"):
            origin = request.headers.get("origin", "")
            dev_token = request.headers.get("x-memoryos-device-token", "")
            if origin and not any(
                origin.startswith(prefix)
                for prefix in (
                    "http://127.0.0.1",
                    "http://localhost",
                    "https://localhost",
                    "capacitor://localhost",
                    "http://192.168.",
                    "http://10.",
                )
            ):
                return JSONResponse(status_code=403, content={"detail": "拒绝来自非信任来源页面的本地记忆访问"})
            if local_auth_token and not path.startswith("/api/v1/sync/"):
                provided = request.headers.get("x-memoryos-token", "")
                if provided != local_auth_token and not (dev_token and sync_mgr.verify_device_token(dev_token)):
                    return JSONResponse(status_code=401, content={"detail": "缺少有效的本地客户端认证令牌"})
        return await call_next(request)

    app.state.service = svc
    app.state.job_manager = job_mgr
    app.state.sync_manager = sync_mgr

    frontend_dist = _resolve_frontend_dist()
    if frontend_dist and (frontend_dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(frontend_dist / "assets")), name="frontend-assets")

    # ==================== Health, Stats, Home & Onboarding ====================
    @app.get("/api/v1/health")
    async def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "app": "MemoryOS",
            "cn_name": "拾忆",
            "version": "0.2.0",
            "frontend_built": frontend_dist is not None,
        }

    @app.get("/api/v1/stats")
    async def stats() -> dict[str, Any]:
        return svc.get_stats()

    @app.get("/api/v1/home/summary")
    async def home_summary() -> dict[str, Any]:
        return svc.get_home_summary()

    @app.get("/api/v1/onboarding")
    async def get_onboarding() -> dict[str, Any]:
        st = svc.settings_store.load()
        ident = svc.identity.get_or_create()
        return {
            "completed": st.onboarding_completed,
            "user_name": st.user_profile.display_name,
            "ai_name": ident.ai_name,
            "user_address": ident.user_address,
            "default_cloud_provider": svc.config.llm.default_cloud_provider,
            "local_provider": svc.config.llm.local_provider,
        }

    @app.post("/api/v1/onboarding/complete")
    async def complete_onboarding(req: OnboardingCompleteRequest) -> dict[str, Any]:
        def _mut(st: Any) -> None:
            st.onboarding_completed = True
            if req.user_name.strip():
                st.user_profile.display_name = req.user_name.strip()
                st.user_profile.avatar_text = req.user_name.strip()[0]
            if req.run_mode in ("light", "balanced", "local_only"):
                st.behavior.run_mode = req.run_mode
                if req.run_mode == "local_only":
                    st.behavior.allow_private_to_cloud = False
                    svc.config.llm.allow_private_to_cloud = False
            if req.default_provider and req.default_provider in svc.router.providers:
                if not svc.router.providers[req.default_provider].is_local:
                    st.default_cloud_provider = req.default_provider
                    svc.config.llm.default_cloud_provider = req.default_provider

        svc.settings_store.update(_mut)
        svc.identity.evolve(
            ai_name=req.ai_name.strip() or None,
            ai_nickname=req.ai_nickname.strip(),
            avatar_style=req.avatar_style.strip() or "wutong-teal",
            language_style=(req.speaking_style.strip() if req.speaking_style else None),
            user_address=(req.user_address.strip() or req.user_name.strip() or None),
            change_note="首次启动引导初始化",
        )
        return {"ok": True, "onboarding_completed": True}

    # ==================== Chat & Streaming SSE ====================
    @app.post("/api/v1/chat")
    async def chat(req: ChatRequest) -> dict[str, Any]:
        try:
            if req.ephemeral:
                results, pq = svc.retrieval.retrieve(req.message, top_k=req.top_k, record_recall=False)
                ctx = svc.retrieval.build_grounded_context(results)
                sys_prompt = svc.identity.build_system_prompt(ctx)
                involved_privacy = [req.privacy_level] + [r.memory.privacy_level for r in results]
                llm_resp, decision = await svc.router.route_and_generate(
                    [{"role": "system", "content": sys_prompt}, {"role": "user", "content": req.message}],
                    privacy_levels=involved_privacy,
                    requested_provider=req.requested_provider,
                    explicit_cloud_consent=req.explicit_cloud_consent,
                )
                return {
                    "conversation_id": None,
                    "ephemeral": True,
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
                    "extracted_memory_ids": [],
                    "conflicts_detected": 0,
                    "temporal_intent": pq.temporal_intent,
                }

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

    @app.post("/api/v1/chat/stream")
    async def chat_stream(req: ChatRequest) -> StreamingResponse:
        """Real Server-Sent Events (SSE) chat endpoint preserving PrivacyGuard & memory grounding."""
        conv_id = req.conversation_id
        user_msg: Message | None = None
        if not req.ephemeral:
            if conv_id is None:
                conv = Conversation(title=req.message[:28], source="native", privacy_level=req.privacy_level)
                svc.ledger.append("conversations", conv)
                svc.db.upsert_conversation(conv)
                conv_id = conv.conversation_id
            user_msg = Message(
                conversation_id=conv_id,
                role=RoleType.USER,
                content=req.message,
                privacy_level=req.privacy_level,
            )
            svc.ledger.append("messages", user_msg)
            svc.db.upsert_message(user_msg)

        results, _ = svc.retrieval.retrieve(req.message, top_k=req.top_k, record_recall=not req.ephemeral)
        ctx = svc.retrieval.build_grounded_context(results)
        sys_prompt = svc.identity.build_system_prompt(ctx)
        involved_privacy = [req.privacy_level] + [r.memory.privacy_level for r in results]

        try:
            provider, decision = await svc.router.resolve_provider_for_request(
                involved_privacy,
                requested_provider=req.requested_provider,
                explicit_cloud_consent=req.explicit_cloud_consent,
            )
        except PrivacyRoutingError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        llm_messages = [{"role": "system", "content": sys_prompt}]
        if conv_id and not req.ephemeral:
            recent = svc.db.list_messages(conversation_id=conv_id, limit=12)
            for m in recent[-10:]:
                llm_messages.append({"role": m.role.value, "content": m.content})
        else:
            llm_messages.append({"role": "user", "content": req.message})

        retrieved_payload = [
            {
                "memory_id": r.memory.memory_id,
                "content": r.memory.content,
                "summary": r.memory.summary,
                "memory_type": r.memory.memory_type.value,
                "event_time": r.memory.event_time.isoformat(),
                "score": round(r.score, 4),
                "source_id": r.memory.source_id,
                "privacy_level": r.memory.privacy_level.value,
            }
            for r in results
        ]

        async def event_gen():
            meta = {
                "type": "meta",
                "conversation_id": conv_id,
                "user_message_id": user_msg.message_id if user_msg else None,
                "ephemeral": req.ephemeral,
                "provider": provider.name,
                "model": provider.model,
                "is_local": provider.is_local,
                "routing_reason": decision.reason,
                "privacy_level": req.privacy_level.value,
                "retrieved_memories": retrieved_payload,
            }
            yield f"data: {json.dumps(meta, ensure_ascii=False)}\n\n"

            full_chunks: list[str] = []
            try:
                async for delta in provider.stream_generate(llm_messages):
                    full_chunks.append(delta)
                    yield f"data: {json.dumps({'type': 'delta', 'content': delta}, ensure_ascii=False)}\n\n"
            except Exception as exc:
                yield f"data: {json.dumps({'type': 'error', 'detail': str(exc)}, ensure_ascii=False)}\n\n"
                return

            full_reply = "".join(full_chunks)
            asst_id: str | None = None
            extracted_candidates: list[dict[str, Any]] = []

            if not req.ephemeral and conv_id and user_msg:
                asst_msg = Message(
                    conversation_id=conv_id,
                    parent_message_id=user_msg.message_id,
                    role=RoleType.ASSISTANT,
                    content=full_reply,
                    privacy_level=req.privacy_level,
                    metadata={
                        "provider": provider.name,
                        "model": provider.model,
                        "is_local": provider.is_local,
                        "retrieved_memories": retrieved_payload,
                    },
                )
                svc.ledger.append("messages", asst_msg)
                svc.db.upsert_message(asst_msg)
                asst_id = asst_msg.message_id

                st = svc.settings_store.load()
                should_extract = req.auto_extract and st.behavior.auto_extract_memory
                if should_extract:
                    existing = svc.db.list_memories(limit=2000)
                    ext = await svc.extractor.extract_from_messages([user_msg], existing, use_llm=False)
                    for old_m, _ in ext.conflicts_detected:
                        svc.ledger.append("memories", old_m)
                        svc.db.upsert_memory(old_m)
                    for nm in ext.memories:
                        if req.require_extract_confirm:
                            nm.status = MemoryStatus.PENDING_REVIEW
                            nm.origin_kind = OriginKind.MODEL_INFERRED
                        saved_m = svc.add_memory(nm)
                        extracted_candidates.append(saved_m.model_dump(mode="json"))
                    for rel in ext.relations:
                        svc.add_relation(rel)

                svc.log_audit(
                    "chat_stream",
                    privacy_level=req.privacy_level,
                    provider_used=provider.name,
                    detail=f"conv={conv_id} retrieved={len(results)}",
                )

            done_evt = {
                "type": "done",
                "conversation_id": conv_id,
                "assistant_message_id": asst_id,
                "extracted_memories": extracted_candidates,
            }
            yield f"data: {json.dumps(done_evt, ensure_ascii=False)}\n\n"

        return StreamingResponse(event_gen(), media_type="text/event-stream")

    # ==================== Conversations & Messages ====================
    @app.get("/api/v1/conversations")
    async def list_conversations(limit: int = 100) -> list[dict[str, Any]]:
        st = svc.settings_store.load()
        fav_set = set(st.favorite_conversation_ids)
        out = []
        for c in svc.db.list_conversations(limit=limit):
            d = c.model_dump(mode="json")
            d["favorited"] = c.conversation_id in fav_set
            out.append(d)
        return out

    @app.patch("/api/v1/conversations/{conversation_id}")
    async def rename_conversation(conversation_id: str, req: RenameConversationRequest) -> dict[str, Any]:
        try:
            return svc.rename_conversation(conversation_id, req.title).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/conversations/{conversation_id}/favorite")
    async def favorite_conversation(conversation_id: str, req: FavoriteToggleRequest) -> dict[str, Any]:
        def _mut(st: Any) -> None:
            if req.favorited and conversation_id not in st.favorite_conversation_ids:
                st.favorite_conversation_ids.append(conversation_id)
            elif not req.favorited and conversation_id in st.favorite_conversation_ids:
                st.favorite_conversation_ids.remove(conversation_id)

        svc.settings_store.update(_mut)
        return {"conversation_id": conversation_id, "favorited": req.favorited}

    @app.delete("/api/v1/conversations/{conversation_id}")
    async def delete_conversation(conversation_id: str) -> dict[str, Any]:
        return svc.delete_conversation_permanently(conversation_id).model_dump(mode="json")

    @app.get("/api/v1/conversations/{conversation_id}/messages")
    async def list_messages(conversation_id: str, limit: int = 500) -> list[dict[str, Any]]:
        return [m.model_dump(mode="json") for m in svc.db.list_messages(conversation_id=conversation_id, limit=limit)]

    @app.patch("/api/v1/messages/{message_id}")
    async def edit_message(message_id: str, req: EditMessageRequest) -> dict[str, Any]:
        try:
            return svc.edit_message(message_id, req.content).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/messages/{message_id}/save-memory")
    async def save_message_as_memory(message_id: str, req: SaveMessageAsMemoryRequest) -> dict[str, Any]:
        try:
            mem = svc.save_message_as_memory(
                message_id, memory_type=req.memory_type, importance=req.importance, tags=req.tags
            )
            return mem.model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    # ==================== Memories ====================
    @app.get("/api/v1/memories")
    async def list_memories(
        memory_type: MemoryType | None = None,
        privacy_level: PrivacyLevel | None = None,
        entity: str | None = None,
        tag: str | None = None,
        min_importance: float = 0.0,
        year: int | None = None,
        include_pending: bool = False,
        pinned_only: bool = False,
        favorited_only: bool = False,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        start = datetime(year, 1, 1, tzinfo=timezone.utc) if year else None
        end = datetime(year, 12, 31, 23, 59, 59, tzinfo=timezone.utc) if year else None
        mems = svc.db.list_memories(
            memory_types=[memory_type] if memory_type else None,
            privacy_levels=[privacy_level] if privacy_level else None,
            start_time=start,
            end_time=end,
            include_unconfirmed_inferences=include_pending,
            pinned_only=pinned_only,
            limit=limit,
        )
        st = svc.settings_store.load()
        fav_set = set(st.favorite_memory_ids)
        out = []
        for m in mems:
            if m.importance < min_importance:
                continue
            if entity and entity not in m.related_entities and entity not in m.content:
                continue
            if tag and tag not in m.tags:
                continue
            if favorited_only and m.memory_id not in fav_set:
                continue
            d = m.model_dump(mode="json")
            d["favorited"] = m.memory_id in fav_set
            out.append(d)
        return out

    @app.get("/api/v1/memories/{memory_id}")
    async def get_memory_detail(memory_id: str) -> dict[str, Any]:
        try:
            detail = svc.get_memory_with_history(memory_id)
            favs = set(svc.settings_store.load().favorite_memory_ids)
            detail["memory"]["favorited"] = memory_id in favs
            return detail
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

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
            privacy_levels=req.privacy_levels,
            record_recall=(req.as_of_time is None),
        )
        return {
            "temporal_intent": pq.temporal_intent,
            "year_filter": pq.year_filter,
            "results": [r.model_dump(mode="json") for r in results],
        }

    @app.post("/api/v1/memories/merge")
    async def merge_memories(req: MergeMemoriesRequest) -> dict[str, Any]:
        try:
            merged = svc.merge_memories(
                req.memory_ids,
                merged_content=req.merged_content,
                merged_summary=req.merged_summary,
                memory_type=req.memory_type,
            )
            return merged.model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/memories/{memory_id}/pin")
    async def pin_memory(memory_id: str, req: PinRequest) -> dict[str, Any]:
        try:
            return svc.pin_memory(memory_id, pinned=req.pinned).model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/memories/{memory_id}/favorite")
    async def favorite_memory(memory_id: str, req: FavoriteToggleRequest) -> dict[str, Any]:
        def _mut(st: Any) -> None:
            if req.favorited and memory_id not in st.favorite_memory_ids:
                st.favorite_memory_ids.append(memory_id)
            elif not req.favorited and memory_id in st.favorite_memory_ids:
                st.favorite_memory_ids.remove(memory_id)

        svc.settings_store.update(_mut)
        return {"memory_id": memory_id, "favorited": req.favorited}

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

    @app.post("/api/v1/memories/{memory_id}/reject")
    async def reject_memory(memory_id: str) -> dict[str, Any]:
        return svc.reject_inference(memory_id).model_dump(mode="json")

    @app.delete("/api/v1/memories/{memory_id}")
    async def delete_memory(memory_id: str, compact: bool = False) -> dict[str, Any]:
        tb = svc.delete_memory_permanently(memory_id, compact_ledger=compact)
        return tb.model_dump(mode="json")

    # ==================== Timeline, Milestones, Relations, Knowledge Graph ====================
    @app.get("/api/v1/timeline")
    async def get_timeline(year: int | None = None, memory_type: MemoryType | None = None) -> dict[str, Any]:
        return svc.get_timeline(year=year, memory_type=memory_type)

    @app.get("/api/v1/milestones")
    async def list_milestones() -> dict[str, Any]:
        st = svc.settings_store.load()
        return {
            "milestones": [m.model_dump(mode="json") for m in sorted(st.milestones, key=lambda x: (x.year, x.month or 0), reverse=True)],
            "life_stages": [s.model_dump(mode="json") for s in st.user_profile.life_stages],
        }

    @app.post("/api/v1/milestones")
    async def create_milestone(req: CreateMilestoneRequest) -> dict[str, Any]:
        ms = LifeMilestone(**req.model_dump())

        def _mut(st: Any) -> None:
            st.milestones.append(ms)

        svc.settings_store.update(_mut)
        return ms.model_dump(mode="json")

    @app.delete("/api/v1/milestones/{milestone_id}")
    async def delete_milestone(milestone_id: str) -> dict[str, Any]:
        def _mut(st: Any) -> None:
            st.milestones = [m for m in st.milestones if m.milestone_id != milestone_id]

        svc.settings_store.update(_mut)
        return {"deleted": milestone_id}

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

    @app.get("/api/v1/graph")
    async def get_graph(max_nodes: int = 240) -> dict[str, Any]:
        return svc.build_knowledge_graph(max_nodes=max(20, min(500, max_nodes)))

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

    # ==================== Shared Memories, Albums & AI Identity ====================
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
            ai_nickname=req.ai_nickname,
            avatar_style=req.avatar_style,
            persona_description=req.persona_description,
            language_style=req.language_style,
            user_address=req.user_address,
            humor_level=req.humor_level,
            add_shared_expression=req.add_shared_expression,
            add_shared_experience=req.add_shared_experience,
            change_note=req.change_note,
        )
        return updated.model_dump(mode="json")

    @app.get("/api/v1/shared-memories")
    async def get_shared_memories() -> dict[str, Any]:
        convs = svc.db.list_conversations(limit=500)
        first_conv = sorted(convs, key=lambda c: c.source_created_at)[0].model_dump(mode="json") if convs else None
        st = svc.settings_store.load()
        fav_conv_set = set(st.favorite_conversation_ids)
        fav_convs = [c.model_dump(mode="json") for c in convs if c.conversation_id in fav_conv_set]
        ident = svc.identity.get_or_create()
        history = [p.model_dump(mode="json") for p in svc.identity.list_history()]
        return {
            "first_conversation": first_conv,
            "identity": ident.model_dump(mode="json"),
            "identity_history": history,
            "favorite_conversations": fav_convs,
            "albums": [a.model_dump(mode="json") for a in st.albums],
        }

    @app.post("/api/v1/albums")
    async def create_album(req: CreateAlbumRequest) -> dict[str, Any]:
        alb = MemoryAlbum(**req.model_dump())

        def _mut(st: Any) -> None:
            st.albums.append(alb)

        svc.settings_store.update(_mut)
        return alb.model_dump(mode="json")

    @app.delete("/api/v1/albums/{album_id}")
    async def delete_album(album_id: str) -> dict[str, Any]:
        def _mut(st: Any) -> None:
            st.albums = [a for a in st.albums if a.album_id != album_id]

        svc.settings_store.update(_mut)
        return {"deleted": album_id}

    # ==================== Importers & 7-Step ChatGPT Wizard ====================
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

    @app.post("/api/v1/import/chatgpt/upload-preview")
    async def upload_chatgpt_preview(
        file: UploadFile = File(...),
        privacy_level: PrivacyLevel = Form(PrivacyLevel.PRIVATE),
    ) -> dict[str, Any]:
        try:
            raw = await file.read()
            return job_mgr.stage_chatgpt_upload(raw, file.filename or "conversations.json", privacy_level=privacy_level)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/v1/import/chatgpt/start")
    async def start_chatgpt_job(req: StartChatGPTJobRequest) -> dict[str, Any]:
        try:
            return job_mgr.start_chatgpt_job(
                req.upload_token,
                selected_indices=req.selected_indices,
                privacy_level=req.privacy_level,
                extract_memories=req.extract_memories,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/jobs")
    async def list_jobs() -> list[dict[str, Any]]:
        return job_mgr.list_jobs()

    @app.get("/api/v1/jobs/{job_id}")
    async def get_job(job_id: str) -> dict[str, Any]:
        try:
            return job_mgr.get_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/jobs/{job_id}/pause")
    async def pause_job(job_id: str) -> dict[str, Any]:
        try:
            return job_mgr.pause_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/jobs/{job_id}/resume")
    async def resume_job(job_id: str) -> dict[str, Any]:
        try:
            return job_mgr.resume_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/v1/jobs/{job_id}/cancel")
    async def cancel_job(job_id: str) -> dict[str, Any]:
        try:
            return job_mgr.cancel_job(job_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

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

    @app.post("/api/v1/import/document/upload")
    async def upload_document(
        file: UploadFile = File(...),
        privacy_level: PrivacyLevel = Form(PrivacyLevel.PRIVATE),
        extract_memories: bool = Form(True),
    ) -> dict[str, Any]:
        raw = await file.read()
        suffix = Path(file.filename or "note.txt").suffix or ".txt"
        tmp_dir = svc.config.media_dir / "uploads"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        safe_name = f"{int(utc_now().timestamp())}_{Path(file.filename or 'doc' + suffix).name}"
        dest = tmp_dir / safe_name
        dest.write_bytes(raw)
        try:
            rep = await DocumentImporter(svc).import_file(
                dest, privacy_level=privacy_level, extract_memories=extract_memories
            )
            return rep.__dict__
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    # ==================== Models, Keyring & Embedding ====================
    @app.get("/api/v1/models/ollama-status")
    async def ollama_status() -> dict[str, Any]:
        local_name = svc.config.llm.local_provider
        prov = svc.router.providers.get(local_name)
        cfg = svc.config.llm.providers.get(local_name)
        base_url = cfg.base_url if cfg else "http://127.0.0.1:11434"
        if prov is None:
            return {"running": False, "base_url": base_url, "models": [], "chat_models": [], "embed_models": []}
        try:
            running = await prov.is_available()
            models = await prov.list_remote_models() if running else []
            embed_models = [m for m in models if "embed" in m.lower() or "bge" in m.lower()]
            chat_models = [m for m in models if m not in embed_models]
            return {
                "running": running,
                "base_url": base_url,
                "models": models,
                "chat_models": chat_models,
                "embed_models": embed_models,
            }
        except Exception as exc:
            return {"running": False, "base_url": base_url, "models": [], "chat_models": [], "embed_models": [], "error": str(exc)}

    @app.get("/api/v1/models")
    async def get_models() -> dict[str, Any]:
        providers_detail: dict[str, Any] = {}
        for name, p in svc.router.providers.items():
            cfg = svc.config.llm.providers.get(name)
            key = cfg.resolve_api_key(name) if cfg else ""
            providers_detail[name] = {
                "name": name,
                "label": (cfg.label if cfg and cfg.label else name),
                "kind": (cfg.kind if cfg else ("ollama" if p.is_local else "openai_compatible")),
                "base_url": cfg.base_url if cfg else "",
                "model": p.model,
                "is_local": p.is_local,
                "has_api_key": bool(key) or p.is_local,
                "masked_api_key": SecretStore.mask_key(key) if key else "",
                "max_context_tokens": cfg.max_context_tokens if cfg else 32768,
                "max_tokens": cfg.max_tokens if cfg else 2048,
                "temperature": cfg.temperature if cfg else 0.4,
                "timeout_sec": cfg.timeout_sec if cfg else 60.0,
            }

        rss_mb = 0.0
        vram_mb = 0.0
        try:
            import psutil

            rss_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
        except Exception:
            pass
        torch_mod = sys.modules.get("torch")
        if torch_mod is not None:
            try:
                if torch_mod.cuda.is_available():
                    vram_mb = round(float(torch_mod.cuda.memory_allocated()) / (1024 * 1024), 1)
            except Exception:
                pass

        return {
            "default_cloud_provider": svc.config.llm.default_cloud_provider,
            "local_provider": svc.config.llm.local_provider,
            "allow_private_to_cloud": svc.config.llm.allow_private_to_cloud,
            "strict_no_cloud_fallback": svc.config.llm.strict_no_cloud_fallback,
            "registered_providers": providers_detail,
            "embedding": {
                "backend": svc.config.embedding.backend,
                "model_name": svc.embedder.model_name,
                "dimension": svc.embedder.dimension,
                "device": svc.config.embedding.device,
                "vector_count": svc.vector_index.meta.get("count", 0),
                "rss_mb": rss_mb,
                "vram_mb": vram_mb,
            },
        }

    @app.put("/api/v1/models/providers/{provider_name}")
    async def upsert_provider(provider_name: str, req: UpsertProviderRequest) -> dict[str, Any]:
        pname = provider_name.strip()
        if not pname:
            raise HTTPException(status_code=400, detail="供应商标识不能为空")

        if req.api_key is not None and req.api_key.strip():
            SecretStore.set_api_key(pname, req.api_key.strip())

        existing_cfg = svc.config.llm.providers.get(pname)
        new_cfg = LLMProviderConfig(
            kind=req.kind,
            label=req.label or (existing_cfg.label if existing_cfg else pname),
            base_url=req.base_url.strip(),
            model=req.model.strip(),
            api_key_env=existing_cfg.api_key_env if existing_cfg else None,
            max_context_tokens=req.max_context_tokens,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            timeout_sec=req.timeout_sec,
        )
        svc.config.llm.providers[pname] = new_cfg
        if new_cfg.kind == "ollama":
            svc.router.register_provider(pname, OllamaProvider(pname, new_cfg))
        else:
            svc.router.register_provider(pname, OpenAICompatibleProvider(pname, new_cfg))

        def _mut(st: Any) -> None:
            st.provider_overrides[pname] = ProviderRuntimeOverride(
                kind=new_cfg.kind,
                base_url=new_cfg.base_url,
                model=new_cfg.model,
                api_key_env=new_cfg.api_key_env,
                max_context_tokens=new_cfg.max_context_tokens,
                max_tokens=new_cfg.max_tokens,
                temperature=new_cfg.temperature,
                timeout_sec=new_cfg.timeout_sec,
                label=new_cfg.label,
            )

        svc.settings_store.update(_mut)
        svc.log_audit("update_provider", provider_used=pname, detail=f"model={new_cfg.model} key_updated={bool(req.api_key)}")
        key_val = new_cfg.resolve_api_key(pname)
        return {
            "ok": True,
            "name": pname,
            "model": new_cfg.model,
            "has_api_key": bool(key_val) or new_cfg.kind == "ollama",
            "masked_api_key": SecretStore.mask_key(key_val),
        }

    @app.delete("/api/v1/models/providers/{provider_name}/key")
    async def delete_provider_key(provider_name: str) -> dict[str, Any]:
        SecretStore.delete_api_key(provider_name)
        svc.log_audit("delete_provider_key", provider_used=provider_name)
        return {"ok": True, "provider": provider_name}

    @app.post("/api/v1/models/providers/{provider_name}/test")
    async def test_provider(provider_name: str) -> dict[str, Any]:
        prov = svc.router.providers.get(provider_name)
        if prov is None:
            raise HTTPException(status_code=404, detail=f"未知模型供应商: {provider_name}")
        return await prov.test_connection()

    @app.get("/api/v1/models/providers/{provider_name}/remote-models")
    async def list_provider_remote_models(provider_name: str) -> dict[str, Any]:
        prov = svc.router.providers.get(provider_name)
        if prov is None:
            raise HTTPException(status_code=404, detail=f"未知模型供应商: {provider_name}")
        try:
            models = await prov.list_remote_models()
            return {"ok": True, "provider": provider_name, "models": models}
        except Exception as exc:
            return {"ok": False, "provider": provider_name, "models": [], "error": str(exc)}

    @app.post("/api/v1/models/switch")
    async def switch_model(req: SwitchModelRequest) -> dict[str, Any]:
        try:
            profile = svc.switch_llm(req.provider_name, reason=req.reason)

            def _mut(st: Any) -> None:
                if not svc.router.providers[req.provider_name].is_local:
                    st.default_cloud_provider = req.provider_name
                else:
                    st.local_provider = req.provider_name

            svc.settings_store.update(_mut)
            return profile.model_dump(mode="json")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.put("/api/v1/models/embedding")
    async def update_embedding(req: EmbeddingUpdateRequest) -> dict[str, Any]:
        if req.action == "unload":
            svc.embedder.unload()
            return {"ok": True, "action": "unloaded", "model_name": svc.embedder.model_name}

        svc.config.embedding.backend = req.backend
        svc.config.embedding.device = req.device
        svc.config.embedding.hash_dim = req.hash_dim
        if req.model_name:
            svc.config.embedding.model_name = req.model_name

        if req.backend == "local-hash":
            new_emb = LocalHashEmbeddingProvider(
                model_name=req.model_name or f"local-hash-{req.hash_dim}", dimension=req.hash_dim
            )
        else:
            new_emb = BGEM3EmbeddingProvider(
                model_name=req.model_name or "BAAI/bge-m3", device=req.device
            )
        meta = svc.rebuild_vector_index(new_embedder=new_emb)
        return {"ok": True, "vector_index": meta}

    # ==================== Data Management & Migration ====================
    @app.get("/api/v1/migration/storage-info")
    async def storage_info() -> dict[str, Any]:
        dd = svc.config.data_dir
        ledger_s = _dir_size_and_count(dd / "ledger")
        db_s = _dir_size_and_count(dd / "db")
        idx_s = _dir_size_and_count(dd / "indexes")
        media_s = _dir_size_and_count(dd / "media")
        bak_s = _dir_size_and_count(dd / "backups")
        total = ledger_s["bytes"] + db_s["bytes"] + idx_s["bytes"] + media_s["bytes"] + bak_s["bytes"]
        return {
            "data_dir": str(dd),
            "total_bytes": total,
            "breakdown": {
                "ledger": ledger_s,
                "database": db_s,
                "indexes": idx_s,
                "media": media_s,
                "backups": bak_s,
            },
        }

    @app.post("/api/v1/migration/backup")
    async def run_backup(req: BackupRequest) -> dict[str, Any]:
        mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
        return mgr.create_backup(Path(req.output_path), passphrase=req.passphrase)

    @app.post("/api/v1/migration/export-download")
    async def export_download(req: ExportDownloadRequest) -> FileResponse:
        mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
        bak_dir = svc.config.data_dir / "backups"
        bak_dir.mkdir(parents=True, exist_ok=True)
        ts = utc_now().strftime("%Y%m%d_%H%M%S")
        ext = "mosenc" if req.passphrase else "zip"
        out_path = bak_dir / f"memoryos_pack_{ts}.{ext}"
        mgr.create_backup(
            out_path,
            passphrase=req.passphrase or None,
            config_snapshot=svc.config.model_dump(mode="json"),
        )
        return FileResponse(
            path=str(out_path),
            filename=out_path.name,
            media_type="application/octet-stream",
        )

    @app.post("/api/v1/migration/restore-upload")
    async def restore_upload(
        file: UploadFile = File(...),
        passphrase: str | None = Form(None),
    ) -> dict[str, Any]:
        raw = await file.read()
        with tempfile.NamedTemporaryFile(delete=False, suffix=Path(file.filename or "backup.zip").suffix) as tf:
            tf.write(raw)
            tmp_path = Path(tf.name)
        try:
            mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
            res = mgr.restore_backup(
                tmp_path,
                passphrase=(passphrase.strip() if passphrase else None),
                config=svc.config,
                embedder=svc.embedder,
            )
            svc.past_self.invalidate_cache()
            return res
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            tmp_path.unlink(missing_ok=True)

    @app.post("/api/v1/migration/verify")
    async def run_verify() -> dict[str, Any]:
        mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
        return mgr.verify()

    @app.post("/api/v1/migration/rebuild-index")
    async def run_rebuild_index() -> dict[str, Any]:
        return svc.rebuild_vector_index()

    @app.post("/api/v1/migration/compact")
    async def run_compact() -> dict[str, Any]:
        return svc.ledger.compact()

    @app.post("/api/v1/migration/migrate")
    async def run_migrate() -> dict[str, Any]:
        mgr = MigrationManager(svc.config.data_dir, schema_version=svc.config.schema_version)
        return mgr.migrate_database()

    # ==================== System Settings ====================
    @app.get("/api/v1/settings")
    async def get_settings() -> dict[str, Any]:
        st = svc.settings_store.load()
        return {
            **st.model_dump(mode="json"),
            "data_dir": str(svc.config.data_dir),
            "version": "0.2.0",
            "strict_no_cloud_fallback": svc.config.llm.strict_no_cloud_fallback,
        }

    @app.patch("/api/v1/settings")
    async def patch_settings(req: SettingsPatchRequest) -> dict[str, Any]:
        def _mut(st: Any) -> None:
            if req.display_name is not None:
                st.user_profile.display_name = req.display_name
            if req.bio is not None:
                st.user_profile.bio = req.bio
            if req.avatar_text is not None:
                st.user_profile.avatar_text = req.avatar_text
            if req.life_stages is not None:
                st.user_profile.life_stages = req.life_stages
            if req.theme in ("light", "dark"):
                st.appearance.theme = req.theme
            if req.font_size in ("sm", "md", "lg"):
                st.appearance.font_size = req.font_size
            if req.auto_extract_memory is not None:
                st.behavior.auto_extract_memory = req.auto_extract_memory
            if req.allow_private_to_cloud is not None:
                st.behavior.allow_private_to_cloud = req.allow_private_to_cloud
                svc.config.llm.allow_private_to_cloud = req.allow_private_to_cloud
            if req.auto_backup_enabled is not None:
                st.behavior.auto_backup_enabled = req.auto_backup_enabled
            if req.auto_backup_interval_days is not None:
                st.behavior.auto_backup_interval_days = max(1, req.auto_backup_interval_days)
            if req.run_mode in ("light", "balanced", "local_only"):
                st.behavior.run_mode = req.run_mode
                if req.run_mode == "local_only":
                    st.behavior.allow_private_to_cloud = False
                    svc.config.llm.allow_private_to_cloud = False
            if req.lan_sync_enabled is not None:
                st.behavior.lan_sync_enabled = req.lan_sync_enabled
            if req.app_lock_pin_hash is not None:
                st.behavior.app_lock_pin_hash = req.app_lock_pin_hash

        updated = svc.settings_store.update(_mut)
        return updated.model_dump(mode="json")

    # ==================== Hardware Profile, Run Modes & Usage Stats ====================
    @app.get("/api/v1/system/hardware")
    async def get_hardware_profile() -> dict[str, Any]:
        local_cfg = svc.config.llm.providers.get(svc.config.llm.local_provider)
        ollama_url = local_cfg.base_url if local_cfg else "http://127.0.0.1:11434"
        profile = detect_hardware(svc.config.data_dir, ollama_url=ollama_url)
        st = svc.settings_store.load()
        return {
            **profile.to_dict(),
            "current_run_mode": st.behavior.run_mode,
        }

    @app.put("/api/v1/system/run-mode")
    async def update_run_mode(req: RunModeUpdateRequest) -> dict[str, Any]:
        if req.run_mode not in ("light", "balanced", "local_only"):
            raise HTTPException(status_code=400, detail="无效运行模式，仅支持 light / balanced / local_only")

        def _mut(st: Any) -> None:
            st.behavior.run_mode = req.run_mode
            if req.run_mode == "local_only":
                st.behavior.allow_private_to_cloud = False
                svc.config.llm.allow_private_to_cloud = False

        updated = svc.settings_store.update(_mut)
        return {"ok": True, "run_mode": updated.behavior.run_mode}

    @app.get("/api/v1/system/usage")
    async def get_usage_stats() -> dict[str, Any]:
        with svc.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT provider, model, is_local, COUNT(*) AS calls,
                       SUM(estimated_prompt_tokens) AS prompt_tokens,
                       SUM(estimated_completion_tokens) AS completion_tokens
                FROM api_usage_logs
                GROUP BY provider, model, is_local
                ORDER BY calls DESC
                """
            ).fetchall()
        items = [dict(r) for r in rows]
        return {
            "items": items,
            "estimation_basis": "基于字符数粗略估算（中文约 1.5 字/Token，英文约 4 字符/Token）；具体计费以各模型供应商官方账单为准。",
        }

    # ==================== LAN Pairing & Local-First Bidirectional Sync ====================
    @app.get("/api/v1/sync/status")
    async def get_sync_status(request: Request) -> dict[str, Any]:
        st = svc.settings_store.load()
        port = request.url.port or 8000
        lan_ip = get_lan_ipv4()
        return {
            "lan_sync_enabled": st.behavior.lan_sync_enabled,
            "lan_ip": lan_ip,
            "suggested_server_url": f"http://{lan_ip}:{port}",
            "devices": sync_mgr.list_devices(),
            "note": "默认仅本机 127.0.0.1 可访问；仅当你主动开启局域网配对服务时才允许已授权设备同步，配对二维码不包含长期 API Key。",
        }

    @app.post("/api/v1/sync/pair/init")
    async def init_pairing(req: PairInitRequest, request: Request) -> dict[str, Any]:
        port = req.port or request.url.port or 8000
        lan_ip = get_lan_ipv4()
        server_url = f"http://{lan_ip}:{port}"
        return sync_mgr.create_pairing_code(server_url=server_url, ttl_seconds=max(60, min(600, req.ttl_seconds)))

    @app.post("/api/v1/sync/pair/claim")
    async def claim_pairing(req: PairClaimRequest) -> dict[str, Any]:
        try:
            return sync_mgr.claim_pairing_code(
                code=req.code,
                device_id=req.device_id,
                device_name=req.device_name,
                platform=req.platform,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/v1/sync/devices")
    async def list_paired_devices() -> list[dict[str, Any]]:
        return sync_mgr.list_devices()

    @app.delete("/api/v1/sync/devices/{device_id}")
    async def revoke_paired_device(device_id: str) -> dict[str, Any]:
        ok = sync_mgr.revoke_device(device_id)
        if not ok:
            raise HTTPException(status_code=404, detail="设备不存在")
        return {"ok": True, "device_id": device_id, "revoked": True}

    @app.post("/api/v1/sync/pull")
    async def sync_pull(
        req: SyncPullRequest,
        x_memoryos_device_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        dev = sync_mgr.verify_device_token(x_memoryos_device_token)
        if dev is None:
            raise HTTPException(status_code=401, detail="设备未授权或已被解除绑定，请重新配对")
        return sync_mgr.pull_delta(since=req.since, limit=min(2000, max(1, req.limit)))

    @app.post("/api/v1/sync/push")
    async def sync_push(
        req: SyncPushRequest,
        x_memoryos_device_token: str | None = Header(default=None),
    ) -> dict[str, Any]:
        dev = sync_mgr.verify_device_token(x_memoryos_device_token)
        if dev is None:
            raise HTTPException(status_code=401, detail="设备未授权或已被解除绑定，请重新配对")
        return sync_mgr.push_delta(svc, device_id=dev["device_id"], incoming_memories=req.memories)

    # ==================== SPA Frontend Hosting ====================
    @app.get("/", response_class=HTMLResponse)
    async def root_ui() -> Any:
        if frontend_dist is not None:
            return FileResponse(str(frontend_dist / "index.html"))
        return HTMLResponse(WEB_UI_HTML)

    @app.get("/{full_path:path}")
    async def spa_fallback(full_path: str) -> Any:
        if full_path.startswith("api/") or full_path in ("docs", "redoc", "openapi.json"):
            raise HTTPException(status_code=404, detail="Not Found")
        if frontend_dist is not None:
            candidate = frontend_dist / full_path
            if candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(frontend_dist / "index.html"))
        raise HTTPException(status_code=404, detail="Not Found")

    return app
