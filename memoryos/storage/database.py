from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel, RoleType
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
from memoryos.storage.ledger import CanonicalLedger


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    dt = datetime.fromisoformat(val)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class MemoryDatabase:
    """
    SQLite derived relational store with versioned migrations.

    Can be completely rebuilt from CanonicalLedger at any time.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        self.apply_migrations()

    def apply_migrations(self) -> list[int]:
        mig_dir = Path(__file__).parent / "migrations"
        applied: list[int] = []
        with self.connect() as conn:
            conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            done = {
                row["version"]
                for row in conn.execute("SELECT version FROM schema_migrations").fetchall()
            }
            for sql_file in sorted(mig_dir.glob("v*.sql")):
                ver = int(sql_file.stem.split("_")[0][1:])
                if ver in done:
                    continue
                sql = sql_file.read_text(encoding="utf-8")
                conn.executescript(sql)
                conn.execute(
                    "INSERT OR REPLACE INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                    (ver, sql_file.name, _iso(datetime.now(timezone.utc))),
                )
                applied.append(ver)
        return applied

    def get_schema_version(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations").fetchone()
            return int(row["v"]) if row and row["v"] is not None else 0

    # ==================== Conversations & Messages ====================
    def upsert_conversation(self, conv: Conversation) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations(
                    conversation_id, title, source, external_id, source_created_at,
                    imported_at, updated_at, privacy_level, branch_metadata_json, content_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    title=excluded.title,
                    source=excluded.source,
                    external_id=excluded.external_id,
                    source_created_at=excluded.source_created_at,
                    imported_at=excluded.imported_at,
                    updated_at=excluded.updated_at,
                    privacy_level=excluded.privacy_level,
                    branch_metadata_json=excluded.branch_metadata_json,
                    content_hash=excluded.content_hash
                """,
                (
                    conv.conversation_id,
                    conv.title,
                    conv.source,
                    conv.external_id,
                    _iso(conv.source_created_at),
                    _iso(conv.imported_at),
                    _iso(conv.updated_at),
                    conv.privacy_level.value,
                    json.dumps(conv.branch_metadata, ensure_ascii=False),
                    conv.content_hash,
                ),
            )

    def find_conversation_by_external(self, source: str, external_id: str) -> Conversation | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE source=? AND external_id=?",
                (source, external_id),
            ).fetchone()
            return self._row_to_conv(row) if row else None

    def find_conversation_by_hash(self, content_hash: str) -> Conversation | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE content_hash=?",
                (content_hash,),
            ).fetchone()
            return self._row_to_conv(row) if row else None

    def get_conversation(self, conversation_id: str) -> Conversation | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE conversation_id=?",
                (conversation_id,),
            ).fetchone()
            return self._row_to_conv(row) if row else None

    def delete_conversation_hard(self, conversation_id: str) -> bool:
        with self.connect() as conn:
            conn.execute("DELETE FROM messages WHERE conversation_id=?", (conversation_id,))
            cur = conn.execute("DELETE FROM conversations WHERE conversation_id=?", (conversation_id,))
            return cur.rowcount > 0

    def get_message(self, message_id: str) -> Message | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM messages WHERE message_id=?", (message_id,)).fetchone()
            return self._row_to_msg(row) if row else None

    def delete_message_hard(self, message_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM messages WHERE message_id=?", (message_id,))
            return cur.rowcount > 0

    def list_conversations(self, limit: int = 100) -> list[Conversation]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM conversations ORDER BY source_created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_conv(r) for r in rows]

    def upsert_message(self, msg: Message) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO messages(
                    message_id, conversation_id, parent_message_id, branch_id, role,
                    content, timestamp, source_created_at, imported_at,
                    attachments_json, privacy_level, is_untrusted_import, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg.message_id,
                    msg.conversation_id,
                    msg.parent_message_id,
                    msg.branch_id,
                    msg.role.value,
                    msg.content,
                    _iso(msg.timestamp),
                    _iso(msg.source_created_at),
                    _iso(msg.imported_at),
                    json.dumps(msg.attachments, ensure_ascii=False),
                    msg.privacy_level.value,
                    1 if msg.is_untrusted_import else 0,
                    json.dumps(msg.metadata, ensure_ascii=False),
                ),
            )

    def list_messages(
        self,
        conversation_id: str | None = None,
        as_of_time: datetime | None = None,
        limit: int = 500,
    ) -> list[Message]:
        clauses: list[str] = []
        params: list[Any] = []
        if conversation_id:
            clauses.append("conversation_id=?")
            params.append(conversation_id)
        if as_of_time is not None:
            iso_t = _iso(as_of_time)
            clauses.append("timestamp <= ? AND source_created_at <= ?")
            params.extend([iso_t, iso_t])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM messages {where} ORDER BY timestamp ASC LIMIT ?",
                (*params, limit),
            ).fetchall()
            return [self._row_to_msg(r) for r in rows]

    # ==================== Memories ====================
    def upsert_memory(self, mem: MemoryItem) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO memories(
                    memory_id, memory_type, content, summary,
                    created_at, event_time, updated_at, source_created_at, imported_at,
                    known_at, valid_from, valid_to,
                    importance, confidence, origin_kind, status, privacy_level,
                    source_id, source_quote, related_entities_json, tags_json,
                    version, supersedes_id, linked_memory_ids_json,
                    pinned, recall_count, last_recalled_at, content_hash,
                    extraction_reason, subject_scope
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    mem.memory_id,
                    mem.memory_type.value,
                    mem.content,
                    mem.summary,
                    _iso(mem.created_at),
                    _iso(mem.event_time),
                    _iso(mem.updated_at),
                    _iso(mem.source_created_at),
                    _iso(mem.imported_at),
                    _iso(mem.known_at),
                    _iso(mem.valid_from),
                    _iso(mem.valid_to),
                    mem.importance,
                    mem.confidence,
                    mem.origin_kind.value,
                    mem.status.value,
                    mem.privacy_level.value,
                    mem.source_id,
                    mem.source_quote,
                    json.dumps(mem.related_entities, ensure_ascii=False),
                    json.dumps(mem.tags, ensure_ascii=False),
                    mem.version,
                    mem.supersedes_id,
                    json.dumps(mem.linked_memory_ids, ensure_ascii=False),
                    1 if mem.pinned else 0,
                    mem.recall_count,
                    _iso(mem.last_recalled_at),
                    mem.content_hash,
                    mem.extraction_reason,
                    mem.subject_scope,
                ),
            )

    def get_memory(self, memory_id: str) -> MemoryItem | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM memories WHERE memory_id=?", (memory_id,)).fetchone()
            return self._row_to_memory(row) if row else None

    def get_memories_by_ids(self, memory_ids: list[str]) -> list[MemoryItem]:
        if not memory_ids:
            return []
        out: list[MemoryItem] = []
        # Chunk to stay well under SQLite 999 bind parameter limit
        with self.connect() as conn:
            for i in range(0, len(memory_ids), 500):
                chunk = memory_ids[i : i + 500]
                ph = ",".join("?" for _ in chunk)
                rows = conn.execute(
                    f"SELECT * FROM memories WHERE memory_id IN ({ph}) AND status != 'deleted'",
                    chunk,
                ).fetchall()
                out.extend(self._row_to_memory(r) for r in rows)
        return out

    def bulk_upsert_memories(self, memories: list[MemoryItem]) -> None:
        if not memories:
            return
        rows = [
            (
                mem.memory_id,
                mem.memory_type.value,
                mem.content,
                mem.summary,
                _iso(mem.created_at),
                _iso(mem.event_time),
                _iso(mem.updated_at),
                _iso(mem.source_created_at),
                _iso(mem.imported_at),
                _iso(mem.known_at),
                _iso(mem.valid_from),
                _iso(mem.valid_to),
                mem.importance,
                mem.confidence,
                mem.origin_kind.value,
                mem.status.value,
                mem.privacy_level.value,
                mem.source_id,
                mem.source_quote,
                json.dumps(mem.related_entities, ensure_ascii=False),
                json.dumps(mem.tags, ensure_ascii=False),
                mem.version,
                mem.supersedes_id,
                json.dumps(mem.linked_memory_ids, ensure_ascii=False),
                1 if mem.pinned else 0,
                mem.recall_count,
                _iso(mem.last_recalled_at),
                mem.content_hash,
                mem.extraction_reason,
                mem.subject_scope,
            )
            for mem in memories
        ]
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT OR REPLACE INTO memories(
                    memory_id, memory_type, content, summary,
                    created_at, event_time, updated_at, source_created_at, imported_at,
                    known_at, valid_from, valid_to,
                    importance, confidence, origin_kind, status, privacy_level,
                    source_id, source_quote, related_entities_json, tags_json,
                    version, supersedes_id, linked_memory_ids_json,
                    pinned, recall_count, last_recalled_at, content_hash,
                    extraction_reason, subject_scope
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                rows,
            )

    def delete_memory_hard(self, memory_id: str) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE memory_id=?", (memory_id,))
            return cur.rowcount > 0

    def list_memories(
        self,
        *,
        memory_types: list[MemoryType] | None = None,
        statuses: list[MemoryStatus] | None = None,
        privacy_levels: list[PrivacyLevel] | None = None,
        as_of_time: datetime | None = None,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        include_unconfirmed_inferences: bool = False,
        pinned_only: bool = False,
        limit: int = 1000,
    ) -> list[MemoryItem]:
        """
        Query memories with optional strict historical perspective (as_of_time).

        When as_of_time is provided (Past Self mode):
          - known_at <= as_of_time (no hindsight/future reflections allowed!)
          - event_time <= as_of_time
          - valid_from <= as_of_time
          - (valid_to IS NULL OR valid_to > as_of_time) so facts that were true
            at time T remain visible even if later superseded after T!
        """
        clauses: list[str] = ["status != 'deleted'"]
        params: list[Any] = []

        if memory_types:
            ph = ",".join("?" for _ in memory_types)
            clauses.append(f"memory_type IN ({ph})")
            params.extend(m.value for m in memory_types)

        if as_of_time is not None:
            iso_t = _iso(as_of_time)
            clauses.append("known_at <= ? AND event_time <= ? AND valid_from <= ?")
            params.extend([iso_t, iso_t, iso_t])
            clauses.append("(valid_to IS NULL OR valid_to > ?)")
            params.append(iso_t)
            if not include_unconfirmed_inferences:
                clauses.append("status != 'pending_review'")
        else:
            if statuses:
                ph = ",".join("?" for _ in statuses)
                clauses.append(f"status IN ({ph})")
                params.extend(s.value for s in statuses)
            elif not include_unconfirmed_inferences:
                clauses.append("status = 'active'")

        if privacy_levels:
            ph = ",".join("?" for _ in privacy_levels)
            clauses.append(f"privacy_level IN ({ph})")
            params.extend(p.value for p in privacy_levels)

        if start_time is not None:
            clauses.append("event_time >= ?")
            params.append(_iso(start_time))
        if end_time is not None:
            clauses.append("event_time <= ?")
            params.append(_iso(end_time))
        if pinned_only:
            clauses.append("pinned = 1")

        where = f"WHERE {' AND '.join(clauses)}"
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM memories {where} ORDER BY event_time DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            return [self._row_to_memory(r) for r in rows]

    def find_memory_by_hash(self, content_hash: str) -> MemoryItem | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM memories WHERE content_hash=? AND status != 'deleted' LIMIT 1",
                (content_hash,),
            ).fetchone()
            return self._row_to_memory(row) if row else None

    def increment_recall(self, memory_ids: list[str], recalled_at: datetime | None = None) -> None:
        if not memory_ids:
            return
        ts = _iso(recalled_at or datetime.now(timezone.utc))
        with self.connect() as conn:
            for mid in memory_ids:
                conn.execute(
                    "UPDATE memories SET recall_count = recall_count + 1, last_recalled_at = ? WHERE memory_id = ?",
                    (ts, mid),
                )

    # ==================== Relations ====================
    def upsert_relation(self, rel: EntityRelation) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO entity_relations(
                    relation_id, subject, predicate, obj, description, source_id,
                    event_time, known_at, valid_from, valid_to, privacy_level, confidence, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rel.relation_id,
                    rel.subject,
                    rel.predicate,
                    rel.obj,
                    rel.description,
                    rel.source_id,
                    _iso(rel.event_time),
                    _iso(rel.known_at),
                    _iso(rel.valid_from),
                    _iso(rel.valid_to),
                    rel.privacy_level.value,
                    rel.confidence,
                    rel.status.value,
                ),
            )

    def list_relations(self, as_of_time: datetime | None = None, limit: int = 500) -> list[EntityRelation]:
        clauses = ["status != 'deleted'"]
        params: list[Any] = []
        if as_of_time is not None:
            iso_t = _iso(as_of_time)
            clauses.append("known_at <= ? AND event_time <= ? AND valid_from <= ?")
            params.extend([iso_t, iso_t, iso_t])
            clauses.append("(valid_to IS NULL OR valid_to > ?)")
            params.append(iso_t)
        where = f"WHERE {' AND '.join(clauses)}"
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM entity_relations {where} ORDER BY event_time DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            return [self._row_to_relation(r) for r in rows]

    # ==================== AI Identity, Snapshots, Tombstones, Audits ====================
    def save_identity(self, profile: AIIdentityProfile) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ai_identity_versions(
                    identity_id, ai_name, created_at, updated_at, version, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    profile.identity_id,
                    profile.ai_name,
                    _iso(profile.created_at),
                    _iso(profile.updated_at),
                    profile.version,
                    profile.model_dump_json(),
                ),
            )

    def get_latest_identity(self) -> AIIdentityProfile | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT payload_json FROM ai_identity_versions ORDER BY version DESC LIMIT 1"
            ).fetchone()
            return AIIdentityProfile.model_validate_json(row["payload_json"]) if row else None

    def list_identity_history(self) -> list[AIIdentityProfile]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM ai_identity_versions ORDER BY version ASC"
            ).fetchall()
            return [AIIdentityProfile.model_validate_json(r["payload_json"]) for r in rows]

    def save_snapshot(self, snap: EraSnapshot) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO era_snapshots(
                    snapshot_id, label, cutoff_time, start_time, created_at, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    snap.snapshot_id,
                    snap.label,
                    _iso(snap.cutoff_time),
                    _iso(snap.start_time),
                    _iso(snap.created_at),
                    snap.model_dump_json(),
                ),
            )

    def list_snapshots(self) -> list[EraSnapshot]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT payload_json FROM era_snapshots ORDER BY cutoff_time ASC"
            ).fetchall()
            return [EraSnapshot.model_validate_json(r["payload_json"]) for r in rows]

    def save_tombstone(self, tb: TombstoneRecord) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO tombstones(tombstone_id, target_kind, target_id, deleted_at, reason) VALUES (?, ?, ?, ?, ?)",
                (tb.tombstone_id, tb.target_kind, tb.target_id, _iso(tb.deleted_at), tb.reason),
            )

    def save_audit(self, aud: AuditRecord) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audit_logs(
                    audit_id, timestamp, action, actor, privacy_level, provider_used, allowed, detail
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    aud.audit_id,
                    _iso(aud.timestamp),
                    aud.action,
                    aud.actor,
                    aud.privacy_level.value,
                    aud.provider_used,
                    1 if aud.allowed else 0,
                    aud.detail,
                ),
            )

    def save_import_checkpoint(
        self,
        job_id: str,
        source_path: str,
        source_type: str,
        processed: int,
        total: int,
        last_hash: str | None,
        status: str,
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO import_checkpoints(
                    import_job_id, source_path, source_type, processed_count, total_count,
                    last_item_hash, status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    source_path,
                    source_type,
                    processed,
                    total,
                    last_hash,
                    status,
                    _iso(datetime.now(timezone.utc)),
                ),
            )

    def get_import_checkpoint(self, job_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM import_checkpoints WHERE import_job_id=?", (job_id,)
            ).fetchone()
            return dict(row) if row else None

    # ==================== Rebuild SQLite Completely from Open Ledger ====================
    def rebuild_from_ledger(self, ledger: CanonicalLedger) -> dict[str, int]:
        """Wipe derived SQLite tables and reconstruct 100% deterministically from JSONL ledger."""
        state = ledger.load_active_state()
        with self.connect() as conn:
            for tbl in (
                "messages",
                "conversations",
                "memories",
                "entity_relations",
                "ai_identity_versions",
                "era_snapshots",
                "tombstones",
                "audit_logs",
            ):
                conn.execute(f"DELETE FROM {tbl}")

        for conv in state["conversations"].values():
            self.upsert_conversation(conv)
        for msg in state["messages"].values():
            self.upsert_message(msg)
        for mem in state["memories"].values():
            self.upsert_memory(mem)
        for rel in state["relations"].values():
            self.upsert_relation(rel)
        for ident in state["identities"]:
            self.save_identity(ident)
        for snap in state["snapshots"]:
            self.save_snapshot(snap)
        for tb in state["tombstones"]:
            self.save_tombstone(tb)
        for aud in state["audits"]:
            self.save_audit(aud)

        return {
            "conversations": len(state["conversations"]),
            "messages": len(state["messages"]),
            "memories": len(state["memories"]),
            "relations": len(state["relations"]),
            "identities": len(state["identities"]),
            "snapshots": len(state["snapshots"]),
        }

    # ==================== Row Converters ====================
    @staticmethod
    def _row_to_conv(r: sqlite3.Row) -> Conversation:
        return Conversation(
            conversation_id=r["conversation_id"],
            title=r["title"],
            source=r["source"],
            external_id=r["external_id"],
            source_created_at=_parse_dt(r["source_created_at"]),  # type: ignore[arg-type]
            imported_at=_parse_dt(r["imported_at"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(r["updated_at"]),  # type: ignore[arg-type]
            privacy_level=PrivacyLevel(r["privacy_level"]),
            branch_metadata=json.loads(r["branch_metadata_json"]),
            content_hash=r["content_hash"],
        )

    @staticmethod
    def _row_to_msg(r: sqlite3.Row) -> Message:
        return Message(
            message_id=r["message_id"],
            conversation_id=r["conversation_id"],
            parent_message_id=r["parent_message_id"],
            branch_id=r["branch_id"],
            role=RoleType(r["role"]),
            content=r["content"],
            timestamp=_parse_dt(r["timestamp"]),  # type: ignore[arg-type]
            source_created_at=_parse_dt(r["source_created_at"]),  # type: ignore[arg-type]
            imported_at=_parse_dt(r["imported_at"]),  # type: ignore[arg-type]
            attachments=json.loads(r["attachments_json"]),
            privacy_level=PrivacyLevel(r["privacy_level"]),
            is_untrusted_import=bool(r["is_untrusted_import"]),
            metadata=json.loads(r["metadata_json"]),
        )

    @staticmethod
    def _row_to_memory(r: sqlite3.Row) -> MemoryItem:
        return MemoryItem(
            memory_id=r["memory_id"],
            memory_type=MemoryType(r["memory_type"]),
            content=r["content"],
            summary=r["summary"],
            created_at=_parse_dt(r["created_at"]),  # type: ignore[arg-type]
            event_time=_parse_dt(r["event_time"]),  # type: ignore[arg-type]
            updated_at=_parse_dt(r["updated_at"]),  # type: ignore[arg-type]
            source_created_at=_parse_dt(r["source_created_at"]),  # type: ignore[arg-type]
            imported_at=_parse_dt(r["imported_at"]),  # type: ignore[arg-type]
            known_at=_parse_dt(r["known_at"]),  # type: ignore[arg-type]
            valid_from=_parse_dt(r["valid_from"]),  # type: ignore[arg-type]
            valid_to=_parse_dt(r["valid_to"]),
            importance=float(r["importance"]),
            confidence=float(r["confidence"]),
            origin_kind=OriginKind(r["origin_kind"]),
            status=MemoryStatus(r["status"]),
            privacy_level=PrivacyLevel(r["privacy_level"]),
            source_id=r["source_id"],
            source_quote=r["source_quote"],
            related_entities=json.loads(r["related_entities_json"]),
            tags=json.loads(r["tags_json"]),
            version=int(r["version"]),
            supersedes_id=r["supersedes_id"],
            linked_memory_ids=json.loads(r["linked_memory_ids_json"]),
            pinned=bool(r["pinned"]),
            recall_count=int(r["recall_count"]),
            last_recalled_at=_parse_dt(r["last_recalled_at"]),
            content_hash=r["content_hash"],
            extraction_reason=r["extraction_reason"] if "extraction_reason" in r.keys() else "",
            subject_scope=r["subject_scope"] if "subject_scope" in r.keys() else "self",
        )

    @staticmethod
    def _row_to_relation(r: sqlite3.Row) -> EntityRelation:
        return EntityRelation(
            relation_id=r["relation_id"],
            subject=r["subject"],
            predicate=r["predicate"],
            obj=r["obj"],
            description=r["description"],
            source_id=r["source_id"],
            event_time=_parse_dt(r["event_time"]),  # type: ignore[arg-type]
            known_at=_parse_dt(r["known_at"]),  # type: ignore[arg-type]
            valid_from=_parse_dt(r["valid_from"]),  # type: ignore[arg-type]
            valid_to=_parse_dt(r["valid_to"]),
            privacy_level=PrivacyLevel(r["privacy_level"]),
            confidence=float(r["confidence"]),
            status=MemoryStatus(r["status"]),
        )
