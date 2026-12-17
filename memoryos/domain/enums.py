from __future__ import annotations

from enum import Enum


class MemoryType(str, Enum):
    WORKING = "working"
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    EMOTIONAL = "emotional"
    RELATIONSHIP = "relationship"
    GOAL = "goal"
    GROWTH = "growth"


class OriginKind(str, Enum):
    USER_STATED = "user_stated"
    MODEL_INFERRED = "model_inferred"
    IMPORTED_FACT = "imported_fact"
    USER_CORRECTED = "user_corrected"


class PrivacyLevel(str, Enum):
    PUBLIC = "public"
    PRIVATE = "private"
    HIGHLY_SENSITIVE = "highly_sensitive"


class MemoryStatus(str, Enum):
    ACTIVE = "active"
    PENDING_REVIEW = "pending_review"
    SUPERSEDED = "superseded"
    DELETED = "deleted"


class RoleType(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"
