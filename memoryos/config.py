from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field


class LLMProviderConfig(BaseModel):
    kind: str = "openai_compatible"  # openai_compatible | ollama | mock
    base_url: str = ""
    model: str = ""
    api_key_env: str | None = None
    max_context_tokens: int = 32768
    max_tokens: int = 2048
    temperature: float = 0.4
    timeout_sec: float = 60.0
    label: str = ""

    def resolve_api_key(self, provider_name: str | None = None) -> str:
        """Read API key from OS Keyring first, then environment variable (never hardcoded)."""
        from memoryos.security.secrets import SecretStore

        if provider_name:
            val = SecretStore.get_api_key(provider_name, env_var=self.api_key_env)
            if val:
                return val
        if not self.api_key_env:
            return ""
        return os.environ.get(self.api_key_env, "").strip()


class LLMSettings(BaseModel):
    default_cloud_provider: str = "zhipu"
    local_provider: str = "ollama_local"
    allow_private_to_cloud: bool = False
    strict_no_cloud_fallback: bool = True
    providers: dict[str, LLMProviderConfig] = Field(
        default_factory=lambda: {
            "zhipu": LLMProviderConfig(
                kind="openai_compatible",
                base_url="https://open.bigmodel.cn/api/paas/v4",
                model="glm-4-flash",
                api_key_env="ZHIPU_API_KEY",
                max_context_tokens=128000,
            ),
            "deepseek": LLMProviderConfig(
                kind="openai_compatible",
                base_url="https://api.deepseek.com/v1",
                model="deepseek-chat",
                api_key_env="DEEPSEEK_API_KEY",
                max_context_tokens=64000,
            ),
            "qwen": LLMProviderConfig(
                kind="openai_compatible",
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                model="qwen-plus",
                api_key_env="DASHSCOPE_API_KEY",
                max_context_tokens=128000,
            ),
            "ollama_local": LLMProviderConfig(
                kind="ollama",
                label="Ollama 本地模型",
                base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                model=os.environ.get("OLLAMA_MODEL", "qwen3.5:9b"),
                max_context_tokens=32768,
                timeout_sec=120.0,
            ),
        }
    )


class EmbeddingSettings(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    backend: str = "bge-m3"  # bge-m3 | local-hash
    model_name: str = "BAAI/bge-m3"
    device: str = "auto"  # auto | cpu | cuda
    lazy_load: bool = True
    unload_after_idle_sec: int = 300
    hash_dim: int = 256


class RerankerSettings(BaseModel):
    model_config = ConfigDict(protected_namespaces=())
    enabled: bool = False
    model_name: str = "BAAI/bge-reranker-v2-m3"
    device: str = "auto"
    top_k_candidates: int = 20


class RetrievalWeights(BaseModel):
    relevance: float = 0.50
    importance: float = 0.20
    recency_decay: float = 0.12
    recall_boost: float = 0.08
    pin_bonus: float = 0.10


class RetrievalSettings(BaseModel):
    top_k: int = 8
    rrf_k: int = 60
    forgetting_half_life_days: float = 180.0
    weights: RetrievalWeights = Field(default_factory=RetrievalWeights)


class DigitalLegacySettings(BaseModel):
    enabled: bool = False
    authorized_heirs: list[str] = Field(default_factory=list)
    accessible_privacy_levels: list[str] = Field(default_factory=lambda: ["public"])
    auto_purge_highly_sensitive: bool = True
    notes: str = "默认仅允许授权继承人访问公开记忆，高度敏感记忆按删除规则销毁。"


def default_user_data_dir() -> Path:
    """Unified independent user data directory shared by dev launcher & installed desktop app."""
    env_dir = os.environ.get("MEMORYOS_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MemoryOS" / "data"
    else:
        base = Path.home() / ".memoryos" / "data"
    return base


class MemoryOSConfig(BaseModel):
    data_dir: Path = Field(default_factory=default_user_data_dir)
    schema_version: int = 2
    llm: LLMSettings = Field(default_factory=LLMSettings)
    embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)
    reranker: RerankerSettings = Field(default_factory=RerankerSettings)
    retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
    digital_legacy: DigitalLegacySettings = Field(default_factory=DigitalLegacySettings)

    @property
    def ledger_dir(self) -> Path:
        return self.data_dir / "ledger"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "db" / "memoryos.db"

    @property
    def index_dir(self) -> Path:
        return self.data_dir / "indexes"

    @property
    def media_dir(self) -> Path:
        return self.data_dir / "media"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.ledger_dir, self.db_path.parent, self.index_dir, self.media_dir):
            p.mkdir(parents=True, exist_ok=True)


def load_config(config_path: str | Path | None = None, data_dir: str | Path | None = None) -> MemoryOSConfig:
    """Load MemoryOS configuration from YAML + environment overrides."""
    raw: dict[str, Any] = {}
    env_cfg = os.environ.get("MEMORYOS_CONFIG_PATH")
    chosen = Path(config_path) if config_path else (Path(env_cfg) if env_cfg else None)
    if chosen and chosen.is_file():
        with open(chosen, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f) or {}
            if isinstance(loaded, dict):
                raw.update(loaded)

    cfg = MemoryOSConfig.model_validate(raw)
    if data_dir is not None:
        cfg.data_dir = Path(data_dir)
    elif os.environ.get("MEMORYOS_DATA_DIR"):
        cfg.data_dir = Path(os.environ["MEMORYOS_DATA_DIR"])

    if os.environ.get("MEMORYOS_EMBEDDING_BACKEND"):
        cfg.embedding.backend = os.environ["MEMORYOS_EMBEDDING_BACKEND"]
    if os.environ.get("MEMORYOS_EMBEDDING_DEVICE"):
        cfg.embedding.device = os.environ["MEMORYOS_EMBEDDING_DEVICE"]
    if os.environ.get("MEMORYOS_ENABLE_RERANKER"):
        cfg.reranker.enabled = os.environ["MEMORYOS_ENABLE_RERANKER"].lower() in ("1", "true", "yes")

    cfg.ensure_dirs()
    return cfg
