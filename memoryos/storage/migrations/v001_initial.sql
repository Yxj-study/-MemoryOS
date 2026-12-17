-- MemoryOS (拾忆) SQLite Schema v001
-- Designed to remain clean and portable to PostgreSQL in Phase 3

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    source TEXT NOT NULL,
    external_id TEXT,
    source_created_at TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    privacy_level TEXT NOT NULL,
    branch_metadata_json TEXT NOT NULL,
    content_hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_conv_external ON conversations(source, external_id);
CREATE INDEX IF NOT EXISTS idx_conv_hash ON conversations(content_hash);

CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    conversation_id TEXT NOT NULL,
    parent_message_id TEXT,
    branch_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    source_created_at TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    attachments_json TEXT NOT NULL,
    privacy_level TEXT NOT NULL,
    is_untrusted_import INTEGER NOT NULL DEFAULT 0,
    metadata_json TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(conversation_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_msg_conv_ts ON messages(conversation_id, timestamp);
CREATE INDEX IF NOT EXISTS idx_msg_ts ON messages(timestamp);

CREATE TABLE IF NOT EXISTS memories (
    memory_id TEXT PRIMARY KEY,
    memory_type TEXT NOT NULL,
    content TEXT NOT NULL,
    summary TEXT NOT NULL,
    created_at TEXT NOT NULL,
    event_time TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    source_created_at TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    known_at TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    importance REAL NOT NULL,
    confidence REAL NOT NULL,
    origin_kind TEXT NOT NULL,
    status TEXT NOT NULL,
    privacy_level TEXT NOT NULL,
    source_id TEXT,
    source_quote TEXT,
    related_entities_json TEXT NOT NULL,
    tags_json TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    supersedes_id TEXT,
    linked_memory_ids_json TEXT NOT NULL,
    pinned INTEGER NOT NULL DEFAULT 0,
    recall_count INTEGER NOT NULL DEFAULT 0,
    last_recalled_at TEXT,
    content_hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_mem_type_status ON memories(memory_type, status);
CREATE INDEX IF NOT EXISTS idx_mem_event_known ON memories(event_time, known_at);
CREATE INDEX IF NOT EXISTS idx_mem_privacy ON memories(privacy_level);
CREATE INDEX IF NOT EXISTS idx_mem_hash ON memories(content_hash);

CREATE TABLE IF NOT EXISTS entity_relations (
    relation_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    predicate TEXT NOT NULL,
    obj TEXT NOT NULL,
    description TEXT NOT NULL,
    source_id TEXT,
    event_time TEXT NOT NULL,
    known_at TEXT NOT NULL,
    valid_from TEXT NOT NULL,
    valid_to TEXT,
    privacy_level TEXT NOT NULL,
    confidence REAL NOT NULL,
    status TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rel_subj_obj ON entity_relations(subject, obj);
CREATE INDEX IF NOT EXISTS idx_rel_known ON entity_relations(known_at);

CREATE TABLE IF NOT EXISTS ai_identity_versions (
    identity_id TEXT PRIMARY KEY,
    ai_name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    version INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_identity_ver ON ai_identity_versions(version);

CREATE TABLE IF NOT EXISTS era_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    cutoff_time TEXT NOT NULL,
    start_time TEXT,
    created_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_snap_cutoff ON era_snapshots(cutoff_time);

CREATE TABLE IF NOT EXISTS tombstones (
    tombstone_id TEXT PRIMARY KEY,
    target_kind TEXT NOT NULL,
    target_id TEXT NOT NULL,
    deleted_at TEXT NOT NULL,
    reason TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id TEXT PRIMARY KEY,
    timestamp TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    privacy_level TEXT NOT NULL,
    provider_used TEXT,
    allowed INTEGER NOT NULL,
    detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_logs(timestamp);

CREATE TABLE IF NOT EXISTS import_checkpoints (
    import_job_id TEXT PRIMARY KEY,
    source_path TEXT NOT NULL,
    source_type TEXT NOT NULL,
    processed_count INTEGER NOT NULL,
    total_count INTEGER NOT NULL,
    last_item_hash TEXT,
    status TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
