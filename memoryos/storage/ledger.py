from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from memoryos.domain.models import (
    AIIdentityProfile,
    AuditRecord,
    Conversation,
    EntityRelation,
    EraSnapshot,
    MemoryItem,
    Message,
    TombstoneRecord,
)

T = TypeVar("T", bound=BaseModel)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class CanonicalLedger:
    """
    Open UTF-8 JSONL canonical source-of-truth ledger.

    Every durable record is persisted here first so that even decades later,
    without SQLite, FAISS, or any specific model, the user can read or rebuild
    the entire memory system with zero loss.
    """

    STREAM_FILES: dict[str, str] = {
        "conversations": "conversations.jsonl",
        "messages": "messages.jsonl",
        "memories": "memories.jsonl",
        "relations": "relations.jsonl",
        "identity": "identity.jsonl",
        "snapshots": "snapshots.jsonl",
        "tombstones": "tombstones.jsonl",
        "audit": "audit.jsonl",
    }

    ID_FIELD_BY_STREAM: dict[str, str] = {
        "conversations": "conversation_id",
        "messages": "message_id",
        "memories": "memory_id",
        "relations": "relation_id",
        "identity": "identity_id",
        "snapshots": "snapshot_id",
        "tombstones": "tombstone_id",
        "audit": "audit_id",
    }

    def __init__(self, data_dir: Path, schema_version: int = 1) -> None:
        self.data_dir = Path(data_dir)
        self.ledger_dir = self.data_dir / "ledger"
        self.ledger_dir.mkdir(parents=True, exist_ok=True)
        self.schema_version = schema_version
        for fname in self.STREAM_FILES.values():
            fpath = self.ledger_dir / fname
            if not fpath.exists():
                fpath.write_text("", encoding="utf-8")

    def stream_path(self, stream: str) -> Path:
        return self.ledger_dir / self.STREAM_FILES[stream]

    def append(self, stream: str, record: BaseModel) -> None:
        path = self.stream_path(stream)
        line = record.model_dump_json() + "\n"
        with open(path, "a", encoding="utf-8") as f:
            f.write(line)

    def read_stream_raw(self, stream: str) -> list[dict[str, Any]]:
        path = self.stream_path(stream)
        if not path.exists():
            return []
        rows: list[dict[str, Any]] = []
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if s:
                    rows.append(json.loads(s))
        return rows

    def read_latest_by_id(self, stream: str, model_cls: type[T]) -> dict[str, T]:
        """Replay a JSONL stream keeping the latest revision per primary ID."""
        id_field = self.ID_FIELD_BY_STREAM[stream]
        latest: dict[str, T] = {}
        for row in self.read_stream_raw(stream):
            item = model_cls.model_validate(row)
            latest[getattr(item, id_field)] = item
        return latest

    def load_active_state(self) -> dict[str, Any]:
        """Load full active state after applying all tombstone deletions."""
        tombstones = list(self.read_latest_by_id("tombstones", TombstoneRecord).values())
        deleted_by_kind: dict[str, set[str]] = {
            "conversation": set(),
            "message": set(),
            "memory": set(),
            "relation": set(),
        }
        for tb in tombstones:
            deleted_by_kind.setdefault(tb.target_kind, set()).add(tb.target_id)

        convs = {
            k: v
            for k, v in self.read_latest_by_id("conversations", Conversation).items()
            if k not in deleted_by_kind["conversation"]
        }
        msgs = {
            k: v
            for k, v in self.read_latest_by_id("messages", Message).items()
            if k not in deleted_by_kind["message"] and v.conversation_id not in deleted_by_kind["conversation"]
        }
        mems = {
            k: v
            for k, v in self.read_latest_by_id("memories", MemoryItem).items()
            if k not in deleted_by_kind["memory"]
        }
        rels = {
            k: v
            for k, v in self.read_latest_by_id("relations", EntityRelation).items()
            if k not in deleted_by_kind["relation"]
        }
        identities = sorted(
            self.read_latest_by_id("identity", AIIdentityProfile).values(),
            key=lambda x: x.version,
        )
        snapshots = list(self.read_latest_by_id("snapshots", EraSnapshot).values())
        audits = list(self.read_latest_by_id("audit", AuditRecord).values())
        return {
            "conversations": convs,
            "messages": msgs,
            "memories": mems,
            "relations": rels,
            "identities": identities,
            "snapshots": snapshots,
            "tombstones": tombstones,
            "audits": audits,
        }

    def compact(self) -> dict[str, int]:
        """
        Physically purge tombstoned records and superseded duplicate ledger lines.

        Honors the user's right to permanent deletion while keeping historical
        memory version chains intact (only tombstoned IDs are physically purged).
        """
        state = self.load_active_state()
        mapping: list[tuple[str, list[BaseModel]]] = [
            ("conversations", list(state["conversations"].values())),
            ("messages", list(state["messages"].values())),
            ("memories", list(state["memories"].values())),
            ("relations", list(state["relations"].values())),
            ("identity", state["identities"]),
            ("snapshots", state["snapshots"]),
            ("audit", state["audits"]),
        ]
        counts: dict[str, int] = {}
        for stream, records in mapping:
            tmp = self.stream_path(stream).with_suffix(".jsonl.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                for rec in records:
                    f.write(rec.model_dump_json() + "\n")
            tmp.replace(self.stream_path(stream))
            counts[stream] = len(records)

        # Clear tombstones after physical purge
        self.stream_path("tombstones").write_text("", encoding="utf-8")
        counts["tombstones_purged"] = len(state["tombstones"])
        self.write_manifest()
        return counts

    def write_manifest(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        """Compute and write SHA-256 integrity manifest for all ledger + media files."""
        files: dict[str, dict[str, Any]] = {}
        for sub in ("ledger", "media"):
            sub_dir = self.data_dir / sub
            if not sub_dir.exists():
                continue
            for p in sorted(sub_dir.rglob("*")):
                if p.is_file():
                    rel = p.relative_to(self.data_dir).as_posix()
                    files[rel] = {
                        "sha256": sha256_file(p),
                        "size_bytes": p.stat().st_size,
                    }
        manifest: dict[str, Any] = {
            "app": "MemoryOS",
            "cn_name": "拾忆",
            "format_version": self.schema_version,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "files": files,
        }
        if extra:
            manifest["extra"] = extra
        mpath = self.data_dir / "manifest.json"
        mpath.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest

    def verify_manifest(self) -> tuple[bool, list[str]]:
        """Verify SHA-256 integrity of every file listed in manifest.json."""
        mpath = self.data_dir / "manifest.json"
        if not mpath.exists():
            return False, ["manifest.json 缺失"]
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        errors: list[str] = []
        for rel, info in manifest.get("files", {}).items():
            fpath = self.data_dir / rel
            if not fpath.exists():
                errors.append(f"文件缺失: {rel}")
                continue
            actual = sha256_file(fpath)
            if actual != info["sha256"]:
                errors.append(f"校验和不匹配: {rel} (期望 {info['sha256'][:12]}, 实际 {actual[:12]})")
        return len(errors) == 0, errors
