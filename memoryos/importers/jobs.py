from __future__ import annotations

import asyncio
import io
import json
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from memoryos.domain.enums import PrivacyLevel
from memoryos.domain.models import new_id, utc_now
from memoryos.importers.chatgpt import ChatGPTImporter
from memoryos.memory.service import MemoryService

# Security limits against Zip Slip & Zip Bomb attacks
MAX_ZIP_FILES = 2000
MAX_ZIP_UNCOMPRESSED_BYTES = 512 * 1024 * 1024  # 512 MB


def extract_chatgpt_json_safely(raw_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """
    Safely parse uploaded ChatGPT `.zip` or `.json` file:
      - Blocks path traversal (Zip Slip)
      - Enforces file count and total uncompressed byte caps (Zip Bomb defense)
      - Locates `conversations.json` inside ZIP archives
    """
    lower = filename.lower()
    if lower.endswith(".zip") or raw_bytes[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_FILES:
                raise ValueError(f"压缩包内文件数量过多（超过 {MAX_ZIP_FILES} 个），已安全拦截。")
            total_uncompressed = 0
            target_info: zipfile.ZipInfo | None = None
            for info in infos:
                name = info.filename
                if name.startswith("/") or name.startswith("\\") or ".." in Path(name).parts:
                    raise ValueError(f"检测到非法路径越界条目（Zip Slip）：{name}")
                total_uncompressed += max(0, info.file_size)
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise ValueError("压缩包解压总大小超过 512MB 安全上限，已中止解压。")
                if Path(name).name.lower() == "conversations.json":
                    target_info = info

            if target_info is None:
                raise ValueError("压缩包中未找到 conversations.json 文件，请确认是否为 ChatGPT 官方导出包。")

            with zf.open(target_info, "r") as f:
                data = json.loads(f.read().decode("utf-8"))
    else:
        data = json.loads(raw_bytes.decode("utf-8"))

    if isinstance(data, list):
        return data
    if isinstance(data, dict) and "conversations" in data:
        return list(data["conversations"])
    return [data]


@dataclass
class ImportJobState:
    job_id: str
    status: str = "queued"  # queued | running | paused | cancelled | completed | failed
    total: int = 0
    processed: int = 0
    succeeded: int = 0
    duplicates: int = 0
    failed: int = 0
    messages_imported: int = 0
    memories_extracted: int = 0
    relations_extracted: int = 0
    injection_warnings: int = 0
    errors: list[str] = field(default_factory=list)
    created_at: str = field(default_factory=lambda: utc_now().isoformat())
    updated_at: str = field(default_factory=lambda: utc_now().isoformat())

    # Internal resumable execution state
    _raw_items: list[dict[str, Any]] = field(default_factory=list, repr=False)
    _privacy_level: PrivacyLevel = field(default=PrivacyLevel.PRIVATE, repr=False)
    _extract_memories: bool = field(default=True, repr=False)
    _pause_flag: bool = field(default=False, repr=False)
    _cancel_flag: bool = field(default=False, repr=False)

    def to_public_dict(self) -> dict[str, Any]:
        pct = round((self.processed / self.total) * 100.0, 1) if self.total > 0 else 100.0
        return {
            "job_id": self.job_id,
            "status": self.status,
            "total": self.total,
            "processed": self.processed,
            "progress_pct": pct,
            "succeeded": self.succeeded,
            "duplicates": self.duplicates,
            "failed": self.failed,
            "messages_imported": self.messages_imported,
            "memories_extracted": self.memories_extracted,
            "relations_extracted": self.relations_extracted,
            "injection_warnings": self.injection_warnings,
            "errors": self.errors[-20:],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class ImportJobManager:
    """
    Manages uploaded ChatGPT previews and controllable async import jobs
    with pause, resume, cancel, and retry semantics.
    """

    def __init__(self, service: MemoryService) -> None:
        self.service = service
        self._uploads: dict[str, list[dict[str, Any]]] = {}
        self._jobs: dict[str, ImportJobState] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def stage_chatgpt_upload(self, raw_bytes: bytes, filename: str, privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE) -> dict[str, Any]:
        raw_list = extract_chatgpt_json_safely(raw_bytes, filename)
        token = new_id("upl")
        self._uploads[token] = raw_list

        importer = ChatGPTImporter(self.service)
        now = utc_now()
        items_preview: list[dict[str, Any]] = []
        total_msgs = 0
        dup_cnt = 0
        inj_cnt = 0
        for idx, raw_conv in enumerate(raw_list):
            conv, msgs, branches, atts, inj = importer._parse_single_conversation(
                raw_conv, imported_at=now, privacy_level=privacy_level
            )
            is_dup = importer._is_duplicate(conv)
            if is_dup:
                dup_cnt += 1
            total_msgs += len(msgs)
            inj_cnt += inj
            items_preview.append(
                {
                    "index": idx,
                    "external_id": conv.external_id or f"idx_{idx}",
                    "title": conv.title,
                    "created_at": conv.source_created_at.isoformat(),
                    "message_count": len(msgs),
                    "branch_count": branches,
                    "attachment_count": atts,
                    "is_duplicate": is_dup,
                    "injection_flagged": inj > 0,
                }
            )

        return {
            "upload_token": token,
            "filename": filename,
            "total_conversations": len(raw_list),
            "new_conversations": len(raw_list) - dup_cnt,
            "duplicate_conversations": dup_cnt,
            "total_messages": total_msgs,
            "injection_warnings": inj_cnt,
            "conversations": items_preview,
        }

    def start_chatgpt_job(
        self,
        upload_token: str,
        *,
        selected_indices: list[int] | None = None,
        privacy_level: PrivacyLevel = PrivacyLevel.PRIVATE,
        extract_memories: bool = True,
    ) -> dict[str, Any]:
        raw_list = self._uploads.get(upload_token)
        if raw_list is None:
            raise ValueError("导入会话预览已过期，请重新选择文件。")

        if selected_indices is not None:
            selected_set = set(selected_indices)
            chosen = [item for idx, item in enumerate(raw_list) if idx in selected_set]
        else:
            chosen = list(raw_list)

        job = ImportJobState(
            job_id=new_id("job"),
            status="running",
            total=len(chosen),
            _raw_items=chosen,
            _privacy_level=privacy_level,
            _extract_memories=extract_memories,
        )
        self._jobs[job.job_id] = job
        self._tasks[job.job_id] = asyncio.create_task(self._run_job(job))
        return job.to_public_dict()

    def get_job(self, job_id: str) -> dict[str, Any]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(f"未找到导入任务: {job_id}")
        return job.to_public_dict()

    def list_jobs(self) -> list[dict[str, Any]]:
        return [j.to_public_dict() for j in reversed(list(self._jobs.values()))]

    def pause_job(self, job_id: str) -> dict[str, Any]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.status == "running":
            job._pause_flag = True
            job.status = "paused"
            job.updated_at = utc_now().isoformat()
        return job.to_public_dict()

    def resume_job(self, job_id: str) -> dict[str, Any]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        if job.status in ("paused", "failed"):
            job._pause_flag = False
            job._cancel_flag = False
            job.status = "running"
            job.updated_at = utc_now().isoformat()
            self._tasks[job.job_id] = asyncio.create_task(self._run_job(job))
        return job.to_public_dict()

    def cancel_job(self, job_id: str) -> dict[str, Any]:
        job = self._jobs.get(job_id)
        if job is None:
            raise KeyError(job_id)
        job._cancel_flag = True
        job._pause_flag = False
        if job.status in ("queued", "running", "paused"):
            job.status = "cancelled"
            job.updated_at = utc_now().isoformat()
        return job.to_public_dict()

    async def _run_job(self, job: ImportJobState) -> None:
        importer = ChatGPTImporter(self.service)
        existing_mems = self.service.db.list_memories(limit=5000)
        now = utc_now()

        try:
            while job.processed < job.total:
                if job._cancel_flag:
                    job.status = "cancelled"
                    job.updated_at = utc_now().isoformat()
                    return
                if job._pause_flag:
                    job.status = "paused"
                    job.updated_at = utc_now().isoformat()
                    return

                idx = job.processed
                raw_conv = job._raw_items[idx]
                try:
                    conv, msgs, _, _, inj = importer._parse_single_conversation(
                        raw_conv, imported_at=now, privacy_level=job._privacy_level
                    )
                    job.injection_warnings += inj
                    if importer._is_duplicate(conv):
                        job.duplicates += 1
                    else:
                        self.service.ledger.append("conversations", conv)
                        self.service.db.upsert_conversation(conv)
                        for m in msgs:
                            self.service.ledger.append("messages", m)
                            self.service.db.upsert_message(m)
                        job.succeeded += 1
                        job.messages_imported += len(msgs)

                        if job._extract_memories and msgs:
                            ext_res = await self.service.extractor.extract_from_messages(
                                msgs, existing_mems, use_llm=False, is_untrusted_import=True
                            )
                            for old_m, _ in ext_res.conflicts_detected:
                                self.service.ledger.append("memories", old_m)
                                self.service.db.upsert_memory(old_m)
                            for nm in ext_res.memories:
                                self.service.add_memory(nm, index_now=True)
                                existing_mems.append(nm)
                                job.memories_extracted += 1
                            for rel in ext_res.relations:
                                self.service.add_relation(rel)
                                job.relations_extracted += 1
                except Exception as exc:
                    job.failed += 1
                    job.errors.append(f"第 {idx + 1} 条会话失败: {exc}")

                job.processed += 1
                job.updated_at = utc_now().isoformat()
                # Yield to event loop so progress polling & pause/cancel are responsive
                await asyncio.sleep(0)

            job.status = "completed"
            job.updated_at = utc_now().isoformat()
            self.service.ledger.write_manifest()
            self.service.log_audit(
                "import_chatgpt_wizard",
                privacy_level=job._privacy_level,
                detail=f"job={job.job_id} ok={job.succeeded} dup={job.duplicates} fail={job.failed}",
            )
        except Exception as exc:
            job.status = "failed"
            job.errors.append(str(exc))
            job.updated_at = utc_now().isoformat()
