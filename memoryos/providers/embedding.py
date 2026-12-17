from __future__ import annotations

import gc
import hashlib
import logging
import re
from abc import ABC, abstractmethod

import numpy as np

from memoryos.config import EmbeddingSettings

logger = logging.getLogger(__name__)


class EmbeddingProvider(ABC):
    model_name: str
    dimension: int

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return L2-normalized float32 embeddings of shape (len(texts), dimension)."""
        ...

    def unload(self) -> None:
        """Optionally release GPU/CPU memory on 8GB VRAM laptops."""
        return None


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """
    Deterministic, zero-download CJK + English trigram/token hashing embedder.

    Enables instant offline indexing, unit tests, and simulated dimension-change
    rebuild tests without downloading gigabytes of weights.
    """

    def __init__(self, model_name: str = "local-hash-v1", dimension: int = 256) -> None:
        self.model_name = model_name
        self.dimension = dimension

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        t = text.lower().strip()
        tokens: list[str] = []
        # English/alphanumeric words
        tokens.extend(re.findall(r"[a-z0-9_]+", t))
        # CJK unigrams and bigrams
        cjk = re.findall(r"[\u4e00-\u9fff]", t)
        tokens.extend(cjk)
        tokens.extend(cjk[i] + cjk[i + 1] for i in range(len(cjk) - 1))
        return tokens or ["<empty>"]

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        mat = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for row_idx, text in enumerate(texts):
            for tok in self._tokenize(text):
                digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
                h = int.from_bytes(digest, "little")
                bucket = h % self.dimension
                sign = 1.0 if ((h >> 16) & 1) == 0 else -1.0
                mat[row_idx, bucket] += sign
            norm = float(np.linalg.norm(mat[row_idx]))
            if norm > 0:
                mat[row_idx] /= norm
        return mat


class BGEM3EmbeddingProvider(EmbeddingProvider):
    """
    Lazy-loaded local BGE-M3 embedding provider with 8GB VRAM friendly CPU/GPU switching.
    """

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "auto") -> None:
        self.model_name = model_name
        self.device = device
        self.dimension = 1024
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
        from sentence_transformers import SentenceTransformer

        dev = self._resolve_device()
        logger.info("Lazy-loading BGE-M3 (%s) on device=%s", self.model_name, dev)
        self._model = SentenceTransformer(self.model_name, device=dev)
        dim = self._model.get_sentence_embedding_dimension()
        if dim:
            self.dimension = int(dim)

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        self._ensure_loaded()
        vecs = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)  # type: ignore[union-attr]
        return np.asarray(vecs, dtype=np.float32)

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


class OllamaEmbeddingProvider(EmbeddingProvider):
    """GPU-accelerated local embedding via Ollama `/api/embed` (e.g. bge-m3, mxbai-embed-large, nomic-embed-text)."""

    def __init__(self, model_name: str = "mxbai-embed-large:latest", base_url: str = "http://127.0.0.1:11434", dimension: int = 1024) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.dimension = dimension

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dimension), dtype=np.float32)
        import httpx

        trust_env = not ("127.0.0.1" in self.base_url or "localhost" in self.base_url)
        with httpx.Client(timeout=60.0, trust_env=trust_env) as client:
            resp = client.post(f"{self.base_url}/api/embed", json={"model": self.model_name, "input": texts})
            resp.raise_for_status()
            vecs = np.asarray(resp.json()["embeddings"], dtype=np.float32)
        if vecs.ndim == 2 and vecs.shape[1] != self.dimension:
            self.dimension = int(vecs.shape[1])
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms > 0, norms, 1.0)
        return vecs / norms


def build_embedding_provider(settings: EmbeddingSettings) -> EmbeddingProvider:
    if settings.backend == "local-hash":
        return LocalHashEmbeddingProvider(model_name=settings.model_name or "local-hash-v1", dimension=settings.hash_dim)
    if settings.backend == "ollama":
        return OllamaEmbeddingProvider(model_name=settings.model_name or "mxbai-embed-large:latest")
    return BGEM3EmbeddingProvider(model_name=settings.model_name, device=settings.device)
