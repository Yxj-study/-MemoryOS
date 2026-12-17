from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memoryos.domain.enums import PrivacyLevel, RoleType
from memoryos.domain.models import Conversation, Message, new_id, utc_now
from memoryos.importers.base import ImportPreview, ImportReport
from memoryos.memory.service import MemoryService
from memoryos.security.injection import InjectionGuard


def _from_unix(ts: float | int | None, fallback: datetime) -> datetime:
    if ts is None:
        return fallback
    try:
        return datetime.fromtimestamp(float(ts), tz=timezone.utc)
    except Exception:
        return fallback


def _extract_content_and_attachments(msg_obj: dict[str, Any]) -> tuple[str, list[dict[str, Any]]]:
    content_obj = msg_obj.get("content") or {}
    parts = content_obj.get("parts")
    text_chunks: list[str] = []
    attachments: list[dict[str, Any]] = []

    if isinstance(parts, list):
        for p in parts:
            if isinstance(p, str):
                if p.strip():
                    text_chunks.append(p)
            elif isinstance(p, dict):
                if p.get("text"):
                    text_chunks.append(str(p["text"]))
                else:
                    attachments.append(
                        {
                            "content_type": p.get("content_type", "binary_part"),
                            "asset_pointer": p.get("asset_pointer"),
                            "name": p.get("name"),
                        }
                    )
    elif isinstance(content_obj.get("text"), str):
        text_chunks.append(content_obj["text"])

    meta = msg_obj.get("metadata") or {}
    for att in meta.get("attachments") or []:
        if isinstance(att, dict):
            attachments.append(
                {
                    "id": att.get("id"),
                    "name": att.get("name"),
                    "mime_type": att.get("mimeType") or att.get("mime_type"),
                    "size": att.get("size"),
                }
            )
    return "\n".join(text_chunks).strip(), attachments


def _map_role(raw_role: str | None) -> RoleType:
    r = (raw_role or "user").lower()
    if r == "assistant":
        return RoleType.ASSISTANT
    if r == "system":
        return RoleType.SYSTEM
    if r == "tool":
        return RoleType.TOOL
    return RoleType.USER


class ChatGPTImporter:
    """
    Full-fidelity ChatGPT `conversations.json` importer:
      - Parses full `mapping` tree preserving ALL conversation branches (`main` + side branches)
      - Preserves timestamps (`create_time`), roles, titles, attachments, and verbatim raw content
      - Preserves `source_created_at` independently from `imported_at` (crucial for Past Self!)
      - Supports dry-run preview, SHA-256 + external_id deduplication, checkpoint/resume,
        and InjectionGuard isolation so imported text is NEVER treated as system commands.
    """

    def __init__(self, service: MemoryService) -> None:
        self.service = service

    @staticmethod
    def _parse_single_conversation(
        raw_conv: dict[str, Any],
        *,
        imported_at: datetime,
        privacy_level: PrivacyLevel,
    ) -> tuple[Conversation, list[Message], int, int, int]:
        ext_id = str(raw_conv.get("id") or raw_conv.get("conversation_id") or "")
        title = str(raw_conv.get("title") or "未命名 ChatGPT 对话")
        created_dt = _from_unix(raw_conv.get("create_time"), imported_at)
        updated_dt = _from_unix(raw_conv.get("update_time"), created_dt)
        mapping: dict[str, Any] = raw_conv.get("mapping") or {}
        current_node: str | None = raw_conv.get("current_node")

        # Trace main branch path from current_node back to root
        main_nodes: set[str] = set()
        cursor = current_node
        visited_guard: set[str] = set()
        while cursor and cursor in mapping and cursor not in visited_guard:
            visited_guard.add(cursor)
            main_nodes.add(cursor)
            cursor = mapping[cursor].get("parent")

        # Count branches: any node with >1 children creates extra branches
        branch_count = 1
        branch_map: dict[str, str] = {}
        node_to_msg_id: dict[str, str] = {}

        # Topological BFS traversal from roots
        roots = [nid for nid, node in mapping.items() if not node.get("parent") or node.get("parent") not in mapping]
        queue: list[tuple[str, str]] = [(r, "main") for r in roots]
        ordered_nodes: list[tuple[str, str]] = []
        seen: set[str] = set()

        while queue:
            nid, bname = queue.pop(0)
            if nid in seen or nid not in mapping:
                continue
            seen.add(nid)
            branch_map[nid] = "main" if (main_nodes and nid in main_nodes) else bname
            ordered_nodes.append((nid, branch_map[nid]))
            children = mapping[nid].get("children") or []
            if len(children) > 1:
                branch_count += len(children) - 1
            for idx, cid in enumerate(children):
                if main_nodes and cid in main_nodes:
                    child_branch = "main"
                elif idx == 0 and bname == "main" and not main_nodes:
                    child_branch = "main"
                else:
                    child_branch = f"branch_{branch_count}_{idx}" if len(children) > 1 else bname
                queue.append((cid, child_branch))

        conv_hash = hashlib.sha256(
            json.dumps({"id": ext_id, "title": title, "mapping_keys": sorted(mapping.keys())}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()

        conv = Conversation(
            title=title,
            source="chatgpt",
            external_id=ext_id or None,
            source_created_at=created_dt,
            imported_at=imported_at,
            updated_at=updated_dt,
            privacy_level=privacy_level,
            branch_metadata={
                "branch_count": branch_count,
                "current_node": current_node,
                "total_nodes": len(mapping),
            },
            content_hash=conv_hash,
        )

        messages: list[Message] = []
        attachments_total = 0
        injection_warnings = 0

        for nid, bname in ordered_nodes:
            node = mapping[nid]
            msg_obj = node.get("message")
            if not isinstance(msg_obj, dict):
                continue
            author = msg_obj.get("author") or {}
            role = _map_role(author.get("role"))
            text, attachments = _extract_content_and_attachments(msg_obj)
            if not text and not attachments:
                continue

            msg_time = _from_unix(msg_obj.get("create_time"), created_dt)
            parent_nid = node.get("parent")
            parent_mid = node_to_msg_id.get(parent_nid) if parent_nid else None

            flagged = InjectionGuard.detect_injection(text)
            if flagged:
                injection_warnings += 1

            msg_id = f"msg_cgpt_{hashlib.sha256(f'{ext_id}:{nid}'.encode('utf-8')).hexdigest()[:16]}"
            node_to_msg_id[nid] = msg_id
            attachments_total += len(attachments)

            messages.append(
                Message(
                    message_id=msg_id,
                    conversation_id=conv.conversation_id,
                    parent_message_id=parent_mid,
                    branch_id=bname,
                    role=role,
                    content=text,
                    timestamp=msg_time,
                    source_created_at=msg_time,
                    imported_at=imported_at,
                    attachments=attachments,
                    privacy_level=privacy_level,
                    is_untrusted_import=True,
                    metadata={
                        "chatgpt_node_id": nid,
                        "injection_flagged": bool(flagged),
                        "injection_patterns": flagged,
                    },
                )
            )

        messages.sort(key=lambda m: m.timestamp)
        return conv, messages, branch_count, attachments_total, injection_warnings

    def preview(self, json_path: Path, privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE) -> ImportPreview:
        raw_list = self._load_json(json_path)
        now = utc_now()
        pv = ImportPreview(source_type="chatgpt", source_path=str(json_path), total_conversations=len(raw_list))
        for raw_conv in raw_list:
            conv, msgs, branches, atts, inj = self._parse_single_conversation(
                raw_conv, imported_at=now, privacy_level=privacy_level
            )
            pv.total_messages += len(msgs)
            pv.branches_detected += branches
            pv.attachments_detected += atts
            pv.injection_warnings += inj
            if len(pv.sample_titles) < 10:
                pv.sample_titles.append(conv.title)
            dup = self._is_duplicate(conv)
            if dup:
                pv.duplicate_conversations += 1
            else:
                pv.new_conversations += 1
        return pv

    async def import_file(
        self,
        json_path: Path,
        *,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
        extract_memories: bool = True,
        dry_run: bool = False,
        job_id: str | None = None,
        imported_at: datetime | None = None,
        fail_after_n: int | None = None,  # Hook for testing resume-after-failure deterministically
    ) -> ImportReport:
        raw_list = self._load_json(json_path)
        now = imported_at or utc_now()
        jid = job_id or new_id("imp_cgpt")
        report = ImportReport(job_id=jid, source_type="chatgpt", source_path=str(json_path), dry_run=dry_run)

        ckpt = self.service.db.get_import_checkpoint(jid)
        start_idx = 0
        if ckpt and ckpt.get("status") != "completed":
            start_idx = int(ckpt.get("processed_count", 0))
            report.resumed_from_checkpoint = start_idx > 0

        existing_mems = self.service.db.list_memories(limit=5000)

        for idx in range(start_idx, len(raw_list)):
            raw_conv = raw_list[idx]
            try:
                conv, msgs, branches, atts, inj = self._parse_single_conversation(
                    raw_conv, imported_at=now, privacy_level=privacy_level
                )
                report.injection_warnings += inj

                if self._is_duplicate(conv):
                    report.conversations_skipped_duplicate += 1
                    if not dry_run:
                        self.service.db.save_import_checkpoint(
                            jid, str(json_path), "chatgpt", idx + 1, len(raw_list), conv.content_hash, "running"
                        )
                    continue

                if dry_run:
                    report.conversations_imported += 1
                    report.messages_imported += len(msgs)
                    report.branches_preserved += branches
                    report.attachments_preserved += atts
                    continue

                # Persist conversation & verbatim raw messages to Ledger + SQLite
                self.service.ledger.append("conversations", conv)
                self.service.db.upsert_conversation(conv)
                for m in msgs:
                    self.service.ledger.append("messages", m)
                    self.service.db.upsert_message(m)

                report.conversations_imported += 1
                report.messages_imported += len(msgs)
                report.branches_preserved += branches
                report.attachments_preserved += atts

                if extract_memories and msgs:
                    ext_res = await self.service.extractor.extract_from_messages(
                        msgs,
                        existing_mems,
                        use_llm=False,
                        is_untrusted_import=True,
                    )
                    for old_m, _ in ext_res.conflicts_detected:
                        self.service.ledger.append("memories", old_m)
                        self.service.db.upsert_memory(old_m)
                    for new_m in ext_res.memories:
                        self.service.add_memory(new_m, index_now=True)
                        existing_mems.append(new_m)
                        report.memories_extracted += 1
                    for rel in ext_res.relations:
                        self.service.add_relation(rel)
                        report.relations_extracted += 1

                self.service.db.save_import_checkpoint(
                    jid, str(json_path), "chatgpt", idx + 1, len(raw_list), conv.content_hash, "running"
                )
                if fail_after_n is not None and report.conversations_imported >= fail_after_n:
                    self.service.db.save_import_checkpoint(
                        jid, str(json_path), "chatgpt", idx + 1, len(raw_list), conv.content_hash, "interrupted"
                    )
                    raise RuntimeError(f"模拟断点中断于第 {idx + 1} 条对话")
            except RuntimeError:
                raise
            except Exception as exc:
                report.errors.append(f"对话 #{idx} 导入失败: {exc}")

        if not dry_run:
            self.service.db.save_import_checkpoint(
                jid, str(json_path), "chatgpt", len(raw_list), len(raw_list), None, "completed"
            )
            self.service.log_audit(
                "import_chatgpt",
                privacy_level=privacy_level,
                detail=f"imported={report.conversations_imported} msgs={report.messages_imported} skipped={report.conversations_skipped_duplicate}",
            )
        return report

    def _is_duplicate(self, conv: Conversation) -> bool:
        if conv.external_id and self.service.db.find_conversation_by_external("chatgpt", conv.external_id):
            return True
        if conv.content_hash and self.service.db.find_conversation_by_hash(conv.content_hash):
            return True
        return False

    @staticmethod
    def _load_json(path: Path) -> list[dict[str, Any]]:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        if isinstance(data, dict) and "conversations" in data:
            return list(data["conversations"])
        return [data]
