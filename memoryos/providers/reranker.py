from __future__ import annotations

import gc
import logging
from abc import ABC, abstractmethod

from memoryos.config import RerankerSettings

logger = logging.getLogger(__name__)


class RerankerProvider(ABC):
    @abstractmethod
    def score(self, query: str, documents: list[str]) -> list[float]:
        ...

    def unload(self) -> None:
        return None


class NoOpReranker(RerankerProvider):
    def score(self, query: str, documents: list[str]) -> list[float]:
        return [0.0 for _ in documents]


class BGERerankerProvider(RerankerProvider):
    """On-demand lazy-loaded BGE-Reranker with explicit VRAM release."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3", device: str = "auto") -> None:
        self.model_name = model_name
        self.device = device
        self._model = None

    def _resolve_device(self) -> str:
        if self.device != "auto":
            return self.device
        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except Exception:
            return "cpu"

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        from sentence_transformers import CrossEncoder

        dev = self._resolve_device()
        logger.info("Lazy-loading BGE-Reranker (%s) on device=%s", self.model_name, dev)
        self._model = CrossEncoder(self.model_name, device=dev)

    def score(self, query: str, documents: list[str]) -> list[float]:
        if not documents:
            return []
        self._ensure_loaded()
        pairs = [(query, d) for d in documents]
        scores = self._model.predict(pairs)  # type: ignore[union-attr]
        return [float(s) for s in scores]

    def unload(self) -> None:
        if self._model is not None:
            del self._model
            self._model = None
            gc.collect()
            try:
                import torch

                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass


def build_reranker_provider(settings: RerankerSettings) -> RerankerProvider:
    if not settings.enabled:
        return NoOpReranker()
    return BGERerankerProvider(model_name=settings.model_name, device=settings.device)
