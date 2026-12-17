from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from memoryos.domain.models import new_id, utc_now


class LifeStage(BaseModel):
    stage_id: str = Field(default_factory=lambda: new_id("stage"))
    title: str
    start_year: int
    end_year: int | None = None
    description: str = ""


class LifeMilestone(BaseModel):
    milestone_id: str = Field(default_factory=lambda: new_id("mile"))
    year: int
    month: int | None = None
    title: str
    description: str = ""
    stage: str = ""
    linked_memory_ids: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())


class MemoryAlbum(BaseModel):
    album_id: str = Field(default_factory=lambda: new_id("alb"))
    title: str
    description: str = ""
    tone: str = "teal"
    memory_ids: list[str] = Field(default_factory=list)
    conversation_ids: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=lambda: utc_now().isoformat())


class UserProfileSettings(BaseModel):
    display_name: str = ""
    bio: str = ""
    avatar_text: str = "拾"
    life_stages: list[LifeStage] = Field(default_factory=list)


class AppearanceSettings(BaseModel):
    theme: str = "light"  # light | dark
    font_size: str = "md"  # sm | md | lg


class BehaviorSettings(BaseModel):
    auto_extract_memory: bool = True
    allow_private_to_cloud: bool = False
    auto_backup_enabled: bool = False
    auto_backup_interval_days: int = 7
    run_mode: str = "balanced"  # light | balanced | local_only
    lan_sync_enabled: bool = False
    app_lock_pin_hash: str = ""  # Optional UI screen-lock SHA-256 hash (distinct from AES-256 data encryption)


class ProviderRuntimeOverride(BaseModel):
    kind: str = "openai_compatible"
    base_url: str = ""
    model: str = ""
    api_key_env: str | None = None
    max_context_tokens: int = 32768
    max_tokens: int = 2048
    temperature: float = 0.4
    timeout_sec: float = 60.0
    label: str = ""


class AppSettingsState(BaseModel):
    onboarding_completed: bool = False
    user_profile: UserProfileSettings = Field(default_factory=UserProfileSettings)
    appearance: AppearanceSettings = Field(default_factory=AppearanceSettings)
    behavior: BehaviorSettings = Field(default_factory=BehaviorSettings)
    default_cloud_provider: str | None = None
    local_provider: str | None = None
    provider_overrides: dict[str, ProviderRuntimeOverride] = Field(default_factory=dict)
    favorite_memory_ids: list[str] = Field(default_factory=list)
    favorite_conversation_ids: list[str] = Field(default_factory=list)
    albums: list[MemoryAlbum] = Field(default_factory=list)
    milestones: list[LifeMilestone] = Field(default_factory=list)


class SettingsStore:
    """
    Persists non-secret GUI preferences, user profile, albums, milestones,
    favorites, and provider endpoints in `DATA_DIR/settings.json`.
    NEVER stores API keys.
    """

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / "settings.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def load(self) -> AppSettingsState:
        if not self.path.is_file():
            state = AppSettingsState()
            self.save(state)
            return state
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            return AppSettingsState.model_validate(raw)
        except Exception:
            state = AppSettingsState()
            self.save(state)
            return state

    def save(self, state: AppSettingsState) -> AppSettingsState:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        tmp.replace(self.path)
        return state

    def update(self, mutator: Any) -> AppSettingsState:
        state = self.load()
        mutator(state)
        return self.save(state)
