from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel, RoleType


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


class Conversation(BaseModel):
    conversation_id: str = Field(default_factory=lambda: new_id("conv"))
    title: str = "未命名对话"
    source: str = "native"  # native | chatgpt | markdown | txt | pdf | word | json
    external_id: str | None = None
    source_created_at: datetime = Field(default_factory=utc_now)
    imported_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    branch_metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str | None = None


class Message(BaseModel):
    message_id: str = Field(default_factory=lambda: new_id("msg"))
    conversation_id: str
    parent_message_id: str | None = None
    branch_id: str = "main"
    role: RoleType
    content: str
    timestamp: datetime = Field(default_factory=utc_now)
    source_created_at: datetime = Field(default_factory=utc_now)
    imported_at: datetime = Field(default_factory=utc_now)
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    is_untrusted_import: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class MemoryItem(BaseModel):
    memory_id: str = Field(default_factory=lambda: new_id("mem"))
    memory_type: MemoryType
    content: str
    summary: str = ""

    # Full 6-axis temporal model (critical for Past Self anti-leakage)
    created_at: datetime = Field(default_factory=utc_now)
    event_time: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    source_created_at: datetime = Field(default_factory=utc_now)
    imported_at: datetime = Field(default_factory=utc_now)
    known_at: datetime = Field(default_factory=utc_now)
    valid_from: datetime = Field(default_factory=utc_now)
    valid_to: datetime | None = None

    # Salience, provenance, and human-like forgetting signals
    importance: float = Field(default=0.5, ge=0.0, le=1.0)
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    origin_kind: OriginKind = OriginKind.USER_STATED
    status: MemoryStatus = MemoryStatus.ACTIVE
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE

    source_id: str | None = None  # message_id / conversation_id / document_id
    source_quote: str | None = None
    related_entities: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    version: int = 1
    supersedes_id: str | None = None
    linked_memory_ids: list[str] = Field(default_factory=list)

    # Forgetting & recall reinforcement state
    pinned: bool = False
    recall_count: int = 0
    last_recalled_at: datetime | None = None
    content_hash: str | None = None

    # Auto-memory explainability & attribution (Phase 2 polish)
    extraction_reason: str = ""
    subject_scope: str = "self"  # self | other | quoted


class EntityRelation(BaseModel):
    relation_id: str = Field(default_factory=lambda: new_id("rel"))
    subject: str
    predicate: str
    obj: str
    description: str = ""
    source_id: str | None = None
    event_time: datetime = Field(default_factory=utc_now)
    known_at: datetime = Field(default_factory=utc_now)
    valid_from: datetime = Field(default_factory=utc_now)
    valid_to: datetime | None = None
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)
    status: MemoryStatus = MemoryStatus.ACTIVE


class AIIdentityProfile(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    identity_id: str = Field(default_factory=lambda: new_id("id"))
    ai_name: str = "拾忆"
    ai_nickname: str = ""
    avatar_style: str = "wutong-teal"  # wutong-teal | wutong-gold | wutong-dawn | wutong-night
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    persona_description: str = "温和、清醒、长期陪伴的个人记忆伙伴，重视真实记录与时间脉络。"
    language_style: str = "自然、真诚、简洁而有温度。"
    user_address: str = "你"
    humor_level: float = Field(default=0.35, ge=0.0, le=1.0)
    reply_preferences: list[str] = Field(
        default_factory=lambda: [
            "涉及历史事实时优先提供原始记忆来源与日期",
            "未检索到可靠记录时明确说明不知道，绝不编造",
        ]
    )
    shared_experiences: list[dict[str, Any]] = Field(default_factory=list)
    history_summary: str = ""
    shared_expressions: list[str] = Field(default_factory=list)
    model_history: list[dict[str, Any]] = Field(default_factory=list)
    version: int = 1
    change_note: str = "初始身份档案"
    consciousness_disclaimer: str = (
        "我是基于你的历史记忆与独立人格档案构建的 AI 记忆助手，不具备真实主观意识，也不会虚构共同经历。"
    )


class EraSnapshot(BaseModel):
    snapshot_id: str = Field(default_factory=lambda: new_id("snap"))
    label: str  # e.g., "2026年的我"
    cutoff_time: datetime
    start_time: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    memory_count: int = 0
    wishes_and_goals: list[str] = Field(default_factory=list)
    worries_and_emotions: list[str] = Field(default_factory=list)
    key_topics: list[str] = Field(default_factory=list)
    key_people: list[str] = Field(default_factory=list)
    style_samples: list[str] = Field(default_factory=list)
    summary: str = ""
    source_memory_ids: list[str] = Field(default_factory=list)


class TombstoneRecord(BaseModel):
    tombstone_id: str = Field(default_factory=lambda: new_id("tomb"))
    target_kind: str  # memory | conversation | message | relation
    target_id: str
    deleted_at: datetime = Field(default_factory=utc_now)
    reason: str = "user_permanent_delete"


class AuditRecord(BaseModel):
    audit_id: str = Field(default_factory=lambda: new_id("aud"))
    timestamp: datetime = Field(default_factory=utc_now)
    action: str
    actor: str = "user"
    privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE
    provider_used: str | None = None
    allowed: bool = True
    detail: str = ""


class RetrievalResult(BaseModel):
    memory: MemoryItem
    score: float
    vector_score: float = 0.0
    bm25_score: float = 0.0
    rrf_score: float = 0.0
    rerank_score: float | None = None
    decay_factor: float = 1.0
    recall_boost: float = 0.0
