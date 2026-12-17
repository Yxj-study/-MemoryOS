from __future__ import annotations

import io
import json
import os
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memoryos.config import MemoryOSConfig
from memoryos.memory.service import MemoryService
from memoryos.providers.embedding import EmbeddingProvider
from memoryos.security.crypto import decrypt_bytes, encrypt_bytes
from memoryos.storage.database import MemoryDatabase
from memoryos.storage.ledger import CanonicalLedger, sha256_file


RECOVERY_GUIDE_TEMPLATE = """# MemoryOS（拾忆）数字记忆包恢复说明

本数字记忆包采用完全开放、跨平台、与具体模型和主机路径解耦的格式保存。
即使未来原电脑损坏、操作系统更换，或 SQLite / FAISS / 当前大模型停止维护，
你依然可以直接阅读 `ledger/*.jsonl` 中的 UTF-8 原始文本记录，或用本指南一键恢复系统。

## 包含内容
- `ledger/conversations.jsonl`：原始对话元数据
- `ledger/messages.jsonl`：完整逐条历史对话原文（含分支、时间戳与附件元数据）
- `ledger/memories.jsonl`：结构化多层记忆与完整版本演进链
- `ledger/relations.jsonl`：人物与实体关系记录
- `ledger/identity.jsonl`：独立 AI 身份与人格档案演进史
- `ledger/snapshots.jsonl`：「往日的我」时代快照
- `ledger/tombstones.jsonl`：永久删除墓碑记录
- `ledger/audit.jsonl`：安全与隐私审计日志
- `media/`：附件与媒体文件（如有）
- `manifest.json`：全量文件 SHA-256 完整性校验清单
- `package_meta.json`：数据格式版本、导出时间与校验元信息

> 安全声明：本导出包严格剥离所有 `.env` 与云端 API 密钥，绝不包含任何明文密钥。

## 在全新电脑上的一键恢复步骤
1. 安装 Python 3.12+ 并安装 MemoryOS；
2. 配置新环境的 `.env`（如需要云端 API）或启动本地 Ollama；
3. 执行恢复命令（若加密包则传入 `--passphrase`）：
   ```bash
   memoryos restore --archive <你的记忆包路径> --target-dir <新数据目录> [--passphrase <口令>]
   ```
4. 验证完整性与索引状态：
   ```bash
   memoryos verify --data-dir <新数据目录>
   ```
"""

FORBIDDEN_SECRET_PATTERNS = (".env", "api_key", "secret_key", "private_key", "id_rsa")


class MigrationManager:
    """
    Cross-device backup, encrypted digital memory package export, atomic restore
    with automatic rollback on failure/corruption, integrity verification,
    schema migration, and deterministic SQLite + FAISS rebuild.
    """

    def __init__(self, data_dir: Path, schema_version: int = 1) -> None:
        self.data_dir = Path(data_dir)
        self.schema_version = schema_version
        self.ledger = CanonicalLedger(self.data_dir, schema_version=schema_version)

    # ==================== Export / Backup ====================
    def create_backup(
        self,
        output_path: Path,
        *,
        incremental_since: datetime | None = None,
        passphrase: str | None = None,
        config_snapshot: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Export a complete (or incremental) digital memory package.
        Never includes plaintext API keys or `.env` files.
        """
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        # Refresh manifest over canonical ledger + media
        manifest = self.ledger.write_manifest(
            extra={
                "backup_mode": "incremental" if incremental_since else "full",
                "incremental_since": incremental_since.isoformat() if incremental_since else None,
            }
        )

        # Build sanitized config snapshot (strip any accidental secret-like keys)
        sanitized_cfg = self._sanitize_dict(config_snapshot or {})

        buf = io.BytesIO()
        included_files: list[str] = []
        since_ts = incremental_since.timestamp() if incremental_since else None

        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # Always include ledger & media files matching filter
            for rel in sorted(manifest.get("files", {}).keys()):
                if self._is_forbidden_secret_file(rel):
                    continue
                fpath = self.data_dir / rel
                if not fpath.is_file():
                    continue
                if since_ts is not None and fpath.stat().st_mtime < since_ts:
                    continue
                zf.write(fpath, arcname=rel)
                included_files.append(rel)

            # Always include manifest.json, RECOVERY_GUIDE.md, package_meta.json, sanitized config
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            zf.writestr("RECOVERY_GUIDE.md", RECOVERY_GUIDE_TEMPLATE)
            pkg_meta = {
                "app": "MemoryOS",
                "cn_name": "拾忆",
                "format_version": self.schema_version,
                "backup_mode": "incremental" if incremental_since else "full",
                "exported_at": datetime.now(timezone.utc).isoformat(),
                "encrypted": bool(passphrase),
                "included_file_count": len(included_files),
                "contains_api_keys": False,
            }
            zf.writestr("package_meta.json", json.dumps(pkg_meta, ensure_ascii=False, indent=2))
            if sanitized_cfg:
                zf.writestr("config_sanitized.json", json.dumps(sanitized_cfg, ensure_ascii=False, indent=2))

        raw_zip = buf.getvalue()
        if passphrase:
            payload = encrypt_bytes(raw_zip, passphrase)
        else:
            payload = raw_zip

        out.write_bytes(payload)
        return {
            "archive_path": str(out),
            "size_bytes": len(payload),
            "sha256": sha256_file(out),
            "encrypted": bool(passphrase),
            "backup_mode": "incremental" if incremental_since else "full",
            "included_files": included_files,
        }

    # ==================== Restore with Atomic Rollback ====================
    def restore_backup(
        self,
        archive_path: Path,
        *,
        passphrase: str | None = None,
        config: MemoryOSConfig | None = None,
        embedder: EmbeddingProvider | None = None,
    ) -> dict[str, Any]:
        """
        Restore a digital memory package into `self.data_dir`:
          1. Decrypt (if encrypted) & validate ZIP structure
          2. Extract into isolated staging directory
          3. Verify every file's SHA-256 against `manifest.json`
          4. Backup current `self.data_dir` (if non-empty) so any failure triggers full rollback
          5. Atomically swap staging into `self.data_dir`
          6. Rebuild SQLite DB from open JSONL ledger + atomically rebuild FAISS vector index
        """
        arch = Path(archive_path)
        if not arch.is_file():
            raise FileNotFoundError(f"备份文件不存在: {arch}")

        raw_bytes = arch.read_bytes()
        if raw_bytes.startswith(b"MEMOSENC01"):
            if not passphrase:
                raise ValueError("该记忆包已加密，必须提供 --passphrase 解密口令")
            zip_bytes = decrypt_bytes(raw_bytes, passphrase)
        elif passphrase:
            # Explicit passphrase provided for encrypted archive
            zip_bytes = decrypt_bytes(raw_bytes, passphrase)
        else:
            zip_bytes = raw_bytes

        parent = self.data_dir.parent
        parent.mkdir(parents=True, exist_ok=True)
        staging = parent / f".memoryos_restore_staging_{os.getpid()}"
        rollback_bak = parent / f".memoryos_restore_rollback_{os.getpid()}"

        if staging.exists():
            shutil.rmtree(staging)
        staging.mkdir(parents=True, exist_ok=True)

        try:
            with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
                # Reject path traversal entries
                for member in zf.namelist():
                    if member.startswith("/") or ".." in Path(member).parts:
                        raise ValueError(f"检测到不安全的归档路径: {member}")
                zf.extractall(staging)

            # Verify SHA-256 manifest in staging BEFORE touching live target dir!
            st_ledger = CanonicalLedger(staging, schema_version=self.schema_version)
            ok, errs = st_ledger.verify_manifest()
            if not ok:
                raise ValueError(f"记忆包完整性校验失败，已终止恢复并保持原数据不变: {'; '.join(errs)}")

            # Preserve existing data_dir for rollback
            had_existing = self.data_dir.exists() and any(self.data_dir.iterdir())
            if rollback_bak.exists():
                shutil.rmtree(rollback_bak)
            if had_existing:
                shutil.copytree(self.data_dir, rollback_bak)

            try:
                # Copy validated canonical ledger, media, manifest, guide into live data_dir
                self.data_dir.mkdir(parents=True, exist_ok=True)
                for item_name in ("ledger", "media"):
                    src_sub = staging / item_name
                    dst_sub = self.data_dir / item_name
                    if src_sub.exists():
                        if dst_sub.exists():
                            shutil.rmtree(dst_sub)
                        shutil.copytree(src_sub, dst_sub)
                for meta_file in ("manifest.json", "RECOVERY_GUIDE.md", "package_meta.json"):
                    sf = staging / meta_file
                    if sf.exists():
                        shutil.copy2(sf, self.data_dir / meta_file)

                # Reconstruct derived SQLite & FAISS from open JSONL ledger
                rebuild_stats = self.rebuild_all_derived(config=config, embedder=embedder)

                if rollback_bak.exists():
                    shutil.rmtree(rollback_bak, ignore_errors=True)
                return {
                    "restored_to": str(self.data_dir),
                    "manifest_verified": True,
                    **rebuild_stats,
                }
            except Exception:
                # Automatic rollback to pre-restore snapshot!
                if rollback_bak.exists():
                    if self.data_dir.exists():
                        shutil.rmtree(self.data_dir, ignore_errors=True)
                    shutil.copytree(rollback_bak, self.data_dir)
                    shutil.rmtree(rollback_bak, ignore_errors=True)
                raise
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    # ==================== Verify / Migrate / Rebuild ====================
    def verify(self) -> dict[str, Any]:
        manifest_ok, errors = self.ledger.verify_manifest()
        db_path = self.data_dir / "db" / "memoryos.db"
        idx_path = self.data_dir / "indexes" / "faiss.index"
        state = self.ledger.load_active_state()
        return {
            "data_dir": str(self.data_dir),
            "manifest_ok": manifest_ok,
            "errors": errors,
            "sqlite_exists": db_path.exists(),
            "faiss_exists": idx_path.exists(),
            "ledger_counts": {
                "conversations": len(state["conversations"]),
                "messages": len(state["messages"]),
                "memories": len(state["memories"]),
                "relations": len(state["relations"]),
                "identities": len(state["identities"]),
                "snapshots": len(state["snapshots"]),
                "tombstones": len(state["tombstones"]),
            },
        }

    def migrate_database(self) -> dict[str, Any]:
        db = MemoryDatabase(self.data_dir / "db" / "memoryos.db")
        applied = db.apply_migrations()
        self.ledger.write_manifest()
        return {
            "schema_version": db.get_schema_version(),
            "newly_applied_migrations": applied,
        }

    def rebuild_all_derived(
        self,
        *,
        config: MemoryOSConfig | None = None,
        embedder: EmbeddingProvider | None = None,
    ) -> dict[str, Any]:
        """Rebuild SQLite 100% from JSONL ledger + atomically rebuild FAISS vector index."""
        cfg = config or MemoryOSConfig(data_dir=self.data_dir)
        cfg.data_dir = self.data_dir
        cfg.ensure_dirs()

        db = MemoryDatabase(cfg.db_path)
        db_counts = db.rebuild_from_ledger(self.ledger)

        svc = MemoryService(cfg, embedder=embedder)
        idx_meta = svc.rebuild_vector_index(new_embedder=embedder)
        self.ledger.write_manifest()
        return {
            "db_rebuilt": db_counts,
            "vector_index": {
                "embedding_model": idx_meta["embedding_model"],
                "dimension": idx_meta["dimension"],
                "count": idx_meta["count"],
            },
        }

    @staticmethod
    def _is_forbidden_secret_file(rel_path: str) -> bool:
        lower = rel_path.lower()
        return any(pat in lower for pat in FORBIDDEN_SECRET_PATTERNS)

    @classmethod
    def _sanitize_dict(cls, data: dict[str, Any]) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for k, v in data.items():
            kl = str(k).lower()
            if any(s in kl for s in ("api_key", "secret", "password", "token", "passphrase")):
                if kl == "api_key_env":
                    clean[k] = v  # Env var name only, never value
                else:
                    clean[k] = "<REDACTED>"
            elif isinstance(v, dict):
                clean[k] = cls._sanitize_dict(v)
            else:
                clean[k] = v
        return clean
