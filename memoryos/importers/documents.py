from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memoryos.domain.enums import PrivacyLevel, RoleType
from memoryos.domain.models import Conversation, Message, new_id, utc_now
from memoryos.importers.base import ImportReport
from memoryos.memory.service import MemoryService
from memoryos.security.injection import InjectionGuard


class DocumentImporter:
    """
    Multi-format document & chat archive importer supporting:
      - Markdown (.md)
      - Plain text (.txt)
      - JSON / JSONL (.json / .jsonl)
      - Word (.docx)
      - PDF (.pdf, when pypdf is installed)

    Preserves raw content, deduplicates by SHA-256, isolates prompt injections,
    and supports optional structured memory extraction.
    """

    def __init__(self, service: MemoryService) -> None:
        self.service = service

    async def import_file(
        self,
        file_path: Path,
        *,
        source_time: datetime | None = None,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
        extract_memories: bool = True,
        dry_run: bool = False,
    ) -> ImportReport:
        path = Path(file_path)
        if not path.is_file():
            raise FileNotFoundError(f"导入文件不存在: {path}")

        suffix = path.suffix.lower()
        now = utc_now()
        file_mtime = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        src_time = source_time or file_mtime
        if src_time.tzinfo is None:
            src_time = src_time.replace(tzinfo=timezone.utc)

        report = ImportReport(
            job_id=new_id("imp_doc"),
            source_type=suffix.lstrip(".") or "txt",
            source_path=str(path),
            dry_run=dry_run,
        )

        text_blocks = self._read_blocks(path, suffix)
        full_text = "\n\n".join(text_blocks).strip()
        if not full_text:
            return report

        content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
        if self.service.db.find_conversation_by_hash(content_hash) is not None:
            report.conversations_skipped_duplicate = 1
            return report

        flagged = InjectionGuard.detect_injection(full_text)
        if flagged:
            report.injection_warnings += len(flagged)

        conv = Conversation(
            title=path.stem,
            source=suffix.lstrip(".") or "txt",
            external_id=str(path.name),
            source_created_at=src_time,
            imported_at=now,
            updated_at=src_time,
            privacy_level=privacy_level,
            content_hash=content_hash,
        )

        msgs: list[Message] = []
        for idx, block in enumerate(text_blocks):
            b = block.strip()
            if not b:
                continue
            msgs.append(
                Message(
                    conversation_id=conv.conversation_id,
                    role=RoleType.USER,
                    content=b,
                    timestamp=src_time,
                    source_created_at=src_time,
                    imported_at=now,
                    privacy_level=privacy_level,
                    is_untrusted_import=True,
                    metadata={
                        "file_name": path.name,
                        "chunk_index": idx,
                        "injection_flagged": bool(InjectionGuard.detect_injection(b)),
                    },
                )
            )

        if dry_run:
            report.conversations_imported = 1
            report.messages_imported = len(msgs)
            return report

        self.service.ledger.append("conversations", conv)
        self.service.db.upsert_conversation(conv)
        for m in msgs:
            self.service.ledger.append("messages", m)
            self.service.db.upsert_message(m)

        report.conversations_imported = 1
        report.messages_imported = len(msgs)

        if extract_memories and msgs:
            existing = self.service.db.list_memories(limit=5000)
            ext = await self.service.extractor.extract_from_messages(
                msgs, existing, use_llm=False, is_untrusted_import=True
            )
            for old_m, _ in ext.conflicts_detected:
                self.service.ledger.append("memories", old_m)
                self.service.db.upsert_memory(old_m)
            for nm in ext.memories:
                self.service.add_memory(nm, index_now=True)
                report.memories_extracted += 1
            for rel in ext.relations:
                self.service.add_relation(rel)
                report.relations_extracted += 1

        self.service.log_audit(
            "import_document",
            privacy_level=privacy_level,
            detail=f"file={path.name} chunks={len(msgs)} memories={report.memories_extracted}",
        )
        return report

    @staticmethod
    def _read_blocks(path: Path, suffix: str) -> list[str]:
        if suffix in (".md", ".txt"):
            raw = path.read_text(encoding="utf-8")
            return [p.strip() for p in raw.split("\n\n") if p.strip()]
        if suffix == ".jsonl":
            blocks: list[str] = []
            for line in path.read_text(encoding="utf-8").splitlines():
                s = line.strip()
                if not s:
                    continue
                obj = json.loads(s)
                blocks.append(str(obj.get("content") or obj.get("text") or json.dumps(obj, ensure_ascii=False)))
            return blocks
        if suffix == ".json":
            obj: Any = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(obj, list):
                return [
                    str(item.get("content") or item.get("text") or json.dumps(item, ensure_ascii=False))
                    if isinstance(item, dict)
                    else str(item)
                    for item in obj
                ]
            if isinstance(obj, dict):
                return [str(obj.get("content") or obj.get("text") or json.dumps(obj, ensure_ascii=False))]
            return [str(obj)]
        if suffix == ".docx":
            from docx import Document

            doc = Document(str(path))
            return [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError as exc:
                raise RuntimeError("导入 PDF 需要安装 pypdf：pip install pypdf") from exc
            reader = PdfReader(str(path))
            return [(page.extract_text() or "").strip() for page in reader.pages if (page.extract_text() or "").strip()]
        raise ValueError(f"暂不支持的文档格式: {suffix}")
