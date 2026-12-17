from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ImportPreview:
    source_type: str
    source_path: str
    total_conversations: int = 0
    total_messages: int = 0
    new_conversations: int = 0
    duplicate_conversations: int = 0
    branches_detected: int = 0
    attachments_detected: int = 0
    injection_warnings: int = 0
    sample_titles: list[str] = field(default_factory=list)


@dataclass
class ImportReport:
    job_id: str
    source_type: str
    source_path: str
    dry_run: bool = False
    conversations_imported: int = 0
    conversations_skipped_duplicate: int = 0
    messages_imported: int = 0
    memories_extracted: int = 0
    relations_extracted: int = 0
    branches_preserved: int = 0
    attachments_preserved: int = 0
    injection_warnings: int = 0
    resumed_from_checkpoint: bool = False
    errors: list[str] = field(default_factory=list)
