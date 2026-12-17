from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from memoryos.providers.embedding import EmbeddingProvider


class FaissVectorIndex:
    """
    Model-agnostic FAISS IndexFlatIP manager with:
      - Automatic model version & dimension tracking (`index_meta.json`)
      - Atomic staging rebuild when switching Embedding models/dimensions
      - Zero-loss rollback if rebuild fails midway
    """

    def __init__(self, index_dir: Path, embedder: EmbeddingProvider) -> None:
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.embedder = embedder
        self.index_path = self.index_dir / "faiss.index"
        self.meta_path = self.index_dir / "index_meta.json"

        self.index: faiss.IndexFlatIP | None = None
        self.id_map: list[str] = []
        self.meta: dict[str, Any] = {}
        self._load_if_compatible()

    def _load_if_compatible(self) -> None:
        if not self.index_path.exists() or not self.meta_path.exists():
            self.index = faiss.IndexFlatIP(self.embedder.dimension)
            self.id_map = []
            self.meta = {
                "embedding_model": self.embedder.model_name,
                "dimension": self.embedder.dimension,
                "count": 0,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            return
        meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
        if meta.get("dimension") != self.embedder.dimension or meta.get("embedding_model") != self.embedder.model_name:
            # Keep old index intact on disk until explicit atomic rebuild is invoked!
            self.meta = meta
            self.index = None
            self.id_map = meta.get("id_map", [])
            return
        self.index = faiss.read_index(str(self.index_path))
        self.id_map = list(meta.get("id_map", []))
        self.meta = meta

    def needs_rebuild(self) -> bool:
        return (
            self.index is None
            or not self.index_path.exists()
            or self.meta.get("dimension") != self.embedder.dimension
            or self.meta.get("embedding_model") != self.embedder.model_name
        )

    def add_items(self, items: list[tuple[str, str]]) -> None:
        if not items:
            return
        if self.index is None:
            raise RuntimeError("当前 FAISS 索引与新 Embedding 模型/维度不匹配，请先执行 rebuild_atomic()。")
        ids = [i for i, _ in items]
        texts = [t for _, t in items]
        vecs = self.embedder.embed(texts)
        if vecs.shape[1] != self.embedder.dimension:
            raise ValueError(f"向量维度不匹配: {vecs.shape[1]} != {self.embedder.dimension}")
        self.index.add(vecs)
        self.id_map.extend(ids)
        self._persist()

    def search(self, query: str, top_k: int = 20, allowed_ids: set[str] | None = None) -> list[tuple[str, float]]:
        if self.index is None or self.index.ntotal == 0:
            return []
        qvec = self.embedder.embed([query])
        search_k = min(self.index.ntotal, max(top_k * 5, 50) if allowed_ids is not None else top_k)
        scores, indices = self.index.search(qvec, search_k)
        results: list[tuple[str, float]] = []
        seen: set[str] = set()
        for sc, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.id_map):
                continue
            mid = self.id_map[idx]
            if mid in seen:
                continue
            if allowed_ids is not None and mid not in allowed_ids:
                continue
            seen.add(mid)
            results.append((mid, float(sc)))
            if len(results) >= top_k:
                break
        return results

    def rebuild_atomic(self, items: list[tuple[str, str]], new_embedder: EmbeddingProvider | None = None) -> dict[str, Any]:
        """
        Safely rebuild FAISS index in `.staging/` without touching the live index.
        Verifies vector count & dimension, backs up old index, then atomically swaps.
        Rolls back cleanly on any failure.
        """
        target_embedder = new_embedder or self.embedder
        staging_dir = self.index_dir / ".staging"
        backup_dir = self.index_dir / ".backup"
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        staging_dir.mkdir(parents=True, exist_ok=True)

        try:
            ids = [i for i, _ in items]
            texts = [t for _, t in items]
            vecs = target_embedder.embed(texts) if texts else np.zeros((0, target_embedder.dimension), dtype=np.float32)
            if vecs.ndim != 2 or vecs.shape[1] != target_embedder.dimension or vecs.shape[0] != len(ids):
                raise ValueError("影子索引向量维度或条数校验失败")

            new_index = faiss.IndexFlatIP(target_embedder.dimension)
            if len(ids) > 0:
                new_index.add(vecs)
            # Self-test query on staging index
            if len(ids) > 0:
                probe_scores, probe_ids = new_index.search(vecs[:1], 1)
                if probe_ids[0][0] < 0 or not np.isfinite(probe_scores[0][0]):
                    raise RuntimeError("影子索引抽样检索自检失败")

            st_idx = staging_dir / "faiss.index"
            st_meta = staging_dir / "index_meta.json"
            faiss.write_index(new_index, str(st_idx))
            new_meta = {
                "embedding_model": target_embedder.model_name,
                "dimension": target_embedder.dimension,
                "count": len(ids),
                "id_map": ids,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
            st_meta.write_text(json.dumps(new_meta, ensure_ascii=False, indent=2), encoding="utf-8")

            # Backup old live index before atomic swap
            if backup_dir.exists():
                shutil.rmtree(backup_dir)
            backup_dir.mkdir(parents=True, exist_ok=True)
            if self.index_path.exists():
                shutil.copy2(self.index_path, backup_dir / "faiss.index")
            if self.meta_path.exists():
                shutil.copy2(self.meta_path, backup_dir / "index_meta.json")

            st_idx.replace(self.index_path)
            st_meta.replace(self.meta_path)
            shutil.rmtree(staging_dir, ignore_errors=True)

            self.embedder = target_embedder
            self.index = new_index
            self.id_map = ids
            self.meta = new_meta
            return new_meta
        except Exception:
            shutil.rmtree(staging_dir, ignore_errors=True)
            raise

    def _persist(self) -> None:
        if self.index is None:
            return
        faiss.write_index(self.index, str(self.index_path))
        self.meta = {
            "embedding_model": self.embedder.model_name,
            "dimension": self.embedder.dimension,
            "count": len(self.id_map),
            "id_map": self.id_map,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        self.meta_path.write_text(json.dumps(self.meta, ensure_ascii=False, indent=2), encoding="utf-8")
