-- MemoryOS Schema v002: Auto-Memory Explainability & Subject Attribution
ALTER TABLE memories ADD COLUMN extraction_reason TEXT NOT NULL DEFAULT '';
ALTER TABLE memories ADD COLUMN subject_scope TEXT NOT NULL DEFAULT 'self';
