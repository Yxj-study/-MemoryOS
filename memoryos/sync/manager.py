"""LAN pairing, device authorization, revocation, and Local-First bidirectional sync (Phase 3)."""

from __future__ import annotations

import hashlib
import json
import secrets
import socket
from datetime import datetime, timedelta, timezone
from typing import Any

from memoryos.domain.enums import MemoryStatus, MemoryType, OriginKind, PrivacyLevel
from memoryos.domain.models import MemoryItem, utc_now
from memoryos.storage.database import MemoryDatabase


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def compute_memory_hash(content: str, summary: str = "", tags: list[str] | None = None) -> str:
    canonical = json.dumps(
        {"content": content.strip(), "summary": summary.strip(), "tags": sorted(tags or [])},
        ensure_ascii=False,
        sort_keys=True,
    )
    return _sha256_hex(canonical)


def get_lan_ipv4() -> str:
    """Best-effort local LAN IPv4 discovery for QR pairing display (never opens sockets externally)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            ip = s.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except Exception:
        pass
    return "127.0.0.1"


class SyncManager:
    """Manages one-time QR pairing codes, revocable device tokens, and conflict-preserving sync."""

    def __init__(self, db: MemoryDatabase):
        self.db = db

    # ------------------------------------------------------------------ #
    # 1. One-time Pairing & Device Auth (ZERO LLM API keys in QR!)
    # ------------------------------------------------------------------ #
    def create_pairing_code(self, server_url: str, ttl_seconds: int = 300) -> dict[str, Any]:
        now = utc_now()
        expires = now + timedelta(seconds=ttl_seconds)
        # Human-friendly 6-digit + random hex short code
        code = f"{secrets.randbelow(900000) + 100000}-{secrets.token_hex(3).upper()}"
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO pairing_codes(code, created_at, expires_at, used) VALUES (?, ?, ?, 0)",
                (code, now.isoformat(), expires.isoformat()),
            )
            conn.commit()
        payload = {
            "protocol": "memoryos-pair-v1",
            "server_url": server_url.rstrip("/"),
            "code": code,
            "expires_at": expires.isoformat(),
            # Explicitly no API keys or private data in QR
            "contains_api_keys": False,
        }
        return {
            "code": code,
            "server_url": server_url.rstrip("/"),
            "expires_at": expires.isoformat(),
            "ttl_seconds": ttl_seconds,
            "qr_payload": json.dumps(payload, ensure_ascii=False),
        }

    def claim_pairing_code(
        self,
        code: str,
        device_id: str,
        device_name: str,
        platform: str = "mobile",
    ) -> dict[str, Any]:
        now = utc_now()
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM pairing_codes WHERE code = ?", (code.strip(),)).fetchone()
            if not row:
                raise ValueError("配对码无效或不存在")
            if int(row["used"]) == 1:
                raise ValueError("该一次性配对码已被使用，请在电脑端重新生成")
            exp = datetime.fromisoformat(row["expires_at"])
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            if now > exp:
                raise ValueError("配对码已过期，请在电脑端重新生成")

            raw_token = f"mos_dev_{secrets.token_urlsafe(32)}"
            token_hash = _sha256_hex(raw_token)
            conn.execute(
                "UPDATE pairing_codes SET used = 1, used_by_device_id = ? WHERE code = ?",
                (device_id, code.strip()),
            )
            conn.execute(
                """
                INSERT INTO paired_devices(device_id, device_name, platform, token_hash, paired_at, last_seen_at, revoked, revoked_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, NULL)
                ON CONFLICT(device_id) DO UPDATE SET
                    device_name = excluded.device_name,
                    platform = excluded.platform,
                    token_hash = excluded.token_hash,
                    last_seen_at = excluded.last_seen_at,
                    revoked = 0,
                    revoked_at = NULL
                """,
                (device_id, device_name.strip() or "移动设备", platform, token_hash, now.isoformat(), now.isoformat()),
            )
            conn.commit()
        return {
            "device_id": device_id,
            "device_name": device_name.strip() or "移动设备",
            "platform": platform,
            "device_token": raw_token,
            "paired_at": now.isoformat(),
        }

    def verify_device_token(self, token: str | None) -> dict[str, Any] | None:
        if not token or not token.strip():
            return None
        token_hash = _sha256_hex(token.strip())
        now_iso = utc_now().isoformat()
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM paired_devices WHERE token_hash = ? AND revoked = 0",
                (token_hash,),
            ).fetchone()
            if not row:
                return None
            conn.execute(
                "UPDATE paired_devices SET last_seen_at = ? WHERE device_id = ?",
                (now_iso, row["device_id"]),
            )
            conn.commit()
            return dict(row)

    def list_devices(self) -> list[dict[str, Any]]:
        with self.db.connect() as conn:
            rows = conn.execute(
                """
                SELECT d.device_id, d.device_name, d.platform, d.paired_at, d.last_seen_at, d.revoked, d.revoked_at,
                       c.last_push_at, c.last_pull_at, c.pushed_count, c.pulled_count
                FROM paired_devices d
                LEFT JOIN sync_checkpoints c ON d.device_id = c.device_id
                ORDER BY d.revoked ASC, d.last_seen_at DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def revoke_device(self, device_id: str) -> bool:
        now_iso = utc_now().isoformat()
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE paired_devices SET revoked = 1, revoked_at = ? WHERE device_id = ?",
                (now_iso, device_id),
            )
            conn.commit()
            return cur.rowcount > 0

    # ------------------------------------------------------------------ #
    # 2. Bidirectional Incremental Sync with Conflict Preservation
    # ------------------------------------------------------------------ #
    def pull_delta(self, since: str | None = None, limit: int = 500) -> dict[str, Any]:
        """Return memories updated after `since` (ISO timestamp) with content hashes."""
        all_mems = self.db.list_memories(
            statuses=[MemoryStatus.ACTIVE, MemoryStatus.SUPERSEDED, MemoryStatus.PENDING_REVIEW, MemoryStatus.DELETED],
            include_unconfirmed_inferences=True,
            limit=max(limit, 2000),
        )
        since_dt: datetime | None = None
        if since:
            try:
                since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
                if since_dt.tzinfo is None:
                    since_dt = since_dt.replace(tzinfo=timezone.utc)
            except Exception:
                since_dt = None

        items: list[dict[str, Any]] = []
        for m in all_mems:
            if since_dt is not None and m.updated_at <= since_dt:
                continue
            d = m.model_dump(mode="json")
            d["content_hash"] = compute_memory_hash(m.content, m.summary, m.tags)
            d["deleted"] = m.status == MemoryStatus.DELETED
            items.append(d)
            if len(items) >= limit:
                break

        return {
            "server_time": utc_now().isoformat(),
            "count": len(items),
            "memories": items,
        }

    def push_delta(
        self,
        service: Any,
        device_id: str,
        incoming_memories: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Apply incoming device changes idempotently; preserve conflict versions instead of overwriting."""
        inserted = 0
        updated = 0
        skipped = 0
        conflicts: list[dict[str, Any]] = []
        deleted = 0

        for item in incoming_memories:
            mid = str(item.get("memory_id") or "").strip()
            if not mid:
                skipped += 1
                continue

            is_deleted = bool(item.get("deleted")) or item.get("status") == "deleted"
            existing = self.db.get_memory(mid)
            incoming_content = str(item.get("content") or "").strip()
            incoming_summary = str(item.get("summary") or incoming_content[:140]).strip()
            incoming_tags = list(item.get("tags") or [])
            incoming_hash = str(item.get("content_hash") or compute_memory_hash(incoming_content, incoming_summary, incoming_tags))

            if is_deleted:
                if existing and existing.status != MemoryStatus.DELETED:
                    service.delete_memory_permanently(mid, reason=f"sync_delete_from_{device_id}", compact_ledger=False)
                    deleted += 1
                else:
                    skipped += 1
                continue

            if not incoming_content:
                skipped += 1
                continue

            if existing is None:
                # Brand new memory from remote device -> preserve its global memory_id
                rec = MemoryItem(
                    memory_id=mid,
                    memory_type=MemoryType(item.get("memory_type", "episodic")),
                    content=incoming_content,
                    summary=incoming_summary,
                    created_at=self._parse_dt(item.get("created_at")),
                    event_time=self._parse_dt(item.get("event_time")),
                    updated_at=self._parse_dt(item.get("updated_at")),
                    source_created_at=self._parse_dt(item.get("source_created_at")),
                    imported_at=utc_now(),
                    known_at=self._parse_dt(item.get("known_at")),
                    valid_from=self._parse_dt(item.get("valid_from")),
                    importance=float(item.get("importance", 0.6)),
                    confidence=float(item.get("confidence", 0.9)),
                    origin_kind=OriginKind(item.get("origin_kind", "user_stated")),
                    status=MemoryStatus(item.get("status", "active")),
                    privacy_level=PrivacyLevel(item.get("privacy_level", "private")),
                    source_id=item.get("source_id"),
                    source_quote=item.get("source_quote"),
                    related_entities=list(item.get("related_entities") or []),
                    tags=list(dict.fromkeys([*incoming_tags, f"device:{device_id}"])),
                    version=int(item.get("version", 1)),
                    pinned=bool(item.get("pinned", False)),
                    extraction_reason=str(item.get("extraction_reason") or f"从设备 {device_id} 同步"),
                    subject_scope=str(item.get("subject_scope") or "self"),
                )
                service.add_memory(rec)
                inserted += 1
                continue

            # Existing record present -> check hash for idempotency
            existing_hash = compute_memory_hash(existing.content, existing.summary, existing.tags)
            if existing_hash == incoming_hash:
                skipped += 1
                continue

            incoming_ver = int(item.get("version", 1))
            if incoming_ver > existing.version and item.get("supersedes_id") == existing.memory_id:
                # Linear fast-forward update
                service.correct_memory(
                    existing.memory_id,
                    incoming_content,
                    new_summary=incoming_summary,
                )
                updated += 1
            else:
                # Concurrent modification on two devices -> NEVER overwrite by clock!
                # Preserve existing version intact and append a conflict branch linked to existing.
                conflict_rec = MemoryItem(
                    memory_type=existing.memory_type,
                    content=incoming_content,
                    summary=incoming_summary,
                    event_time=self._parse_dt(item.get("event_time")),
                    source_created_at=self._parse_dt(item.get("source_created_at")),
                    known_at=self._parse_dt(item.get("known_at")),
                    importance=max(existing.importance, float(item.get("importance", 0.6))),
                    confidence=existing.confidence,
                    origin_kind=existing.origin_kind,
                    status=MemoryStatus.ACTIVE,
                    privacy_level=existing.privacy_level,
                    related_entities=list(dict.fromkeys([*existing.related_entities, *(item.get("related_entities") or [])])),
                    tags=list(dict.fromkeys([*incoming_tags, "sync_conflict", f"conflict_of:{existing.memory_id}"])),
                    version=max(existing.version, incoming_ver) + 1,
                    supersedes_id=existing.memory_id,
                    linked_memory_ids=[existing.memory_id],
                    pinned=existing.pinned or bool(item.get("pinned", False)),
                    extraction_reason=f"多设备并发编辑冲突保留（来源设备 {device_id}，未覆盖原记录）",
                    subject_scope=existing.subject_scope,
                )
                service.add_memory(conflict_rec)
                conflicts.append(
                    {
                        "original_memory_id": existing.memory_id,
                        "conflict_memory_id": conflict_rec.memory_id,
                        "reason": "检测到两端并发修改，已保留双方版本供手动核对",
                    }
                )

        now_iso = utc_now().isoformat()
        with self.db.connect() as conn:
            conn.execute(
                """
                INSERT INTO sync_checkpoints(device_id, last_push_at, pushed_count)
                VALUES (?, ?, ?)
                ON CONFLICT(device_id) DO UPDATE SET
                    last_push_at = excluded.last_push_at,
                    pushed_count = sync_checkpoints.pushed_count + excluded.pushed_count
                """,
                (device_id, now_iso, inserted + updated + len(conflicts) + deleted),
            )
            conn.commit()

        return {
            "server_time": now_iso,
            "inserted": inserted,
            "updated": updated,
            "deleted": deleted,
            "skipped": skipped,
            "conflicts": conflicts,
        }

    @staticmethod
    def _parse_dt(val: Any) -> datetime:
        if isinstance(val, datetime):
            return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
        if isinstance(val, str) and val.strip():
            try:
                dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except Exception:
                pass
        return utc_now()
