from __future__ import annotations

import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from memoryos.config import MemoryOSConfig
from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import EntityRelation, MemoryItem
from memoryos.memory.service import MemoryService
from memoryos.migration.manager import MigrationManager
from memoryos.providers.embedding import LocalHashEmbeddingProvider
from memoryos.providers.llm import MockLLMProvider


@pytest.mark.asyncio
async def test_simulated_new_computer_migration_encrypted_and_plain(make_service, tmp_path: Path):
    """
    Mandatory Simulated New-PC Migration Verification:
      - Populate Machine A with conversations, memories, relations, AI identity,
        era snapshot, and a media file.
      - Export encrypted digital memory package (with simulated secret in config to prove redaction).
      - Restore into a completely BLANK Machine B directory.
      - Verify conversations, raw messages, memories, relations, AI identity, snapshots,
        media files, and retrieval results match Machine A.
    """
    svc_a, _, _ = make_service("machine_a_data", dim=256)

    # Populate rich personal state on Machine A
    t_2026 = datetime(2026, 6, 1, 10, 0, tzinfo=timezone.utc)
    await svc_a.chat(
        "我希望今年顺利毕业，以后亲手做一个陪伴聊天小机器人。",
        privacy_level=PrivacyLevel.PRIVATE,
        auto_extract=True,
    )
    m_manual = svc_a.add_memory(
        MemoryItem(
            memory_type=MemoryType.SEMANTIC,
            content="我选择从事AI系统工程是因为热爱把长期记忆与具身机器人结合起来。",
            event_time=t_2026,
            source_created_at=t_2026,
            known_at=t_2026,
            valid_from=t_2026,
            importance=0.92,
            pinned=True,
        )
    )
    svc_a.add_relation(
        EntityRelation(subject="我", predicate="导师", obj="王教授", event_time=t_2026, known_at=t_2026, valid_from=t_2026)
    )
    svc_a.identity.evolve(
        ai_name="拾忆·星火",
        user_address="老朋友",
        add_shared_expression="慢慢来，记忆都在",
        add_shared_experience={"event": "在2026年共同启动MemoryOS"},
        change_note="个性化人格档案",
    )
    svc_a.build_era_snapshot(datetime(2026, 12, 31, tzinfo=timezone.utc), label="2026年的我")
    # Write a media attachment file
    media_file = svc_a.config.media_dir / "sketch_note.txt"
    media_file.write_text("robot blueprint v1", encoding="utf-8")

    # Export encrypted package AND plain package (verify zero API key leakage)
    mgr_a = MigrationManager(svc_a.config.data_dir)
    enc_pkg = tmp_path / "exports" / "memoryos_full.mosenc"
    plain_pkg = tmp_path / "exports" / "memoryos_full.zip"
    fake_cfg_with_secret = {
        "llm": {"default_cloud_provider": "zhipu", "api_key": "sk-SUPER-SECRET-NEVER-PACK"},
        "api_key_env": "ZHIPU_API_KEY",
    }

    res_plain = mgr_a.create_backup(plain_pkg, config_snapshot=fake_cfg_with_secret)
    res_enc = mgr_a.create_backup(enc_pkg, passphrase="MyStrongPassphrase!2026", config_snapshot=fake_cfg_with_secret)
    assert res_enc["encrypted"] is True

    # Inspect plain archive to verify RECOVERY_GUIDE.md, manifest.json, and NO plaintext API key
    with zipfile.ZipFile(plain_pkg, "r") as zf:
        names = set(zf.namelist())
        assert "RECOVERY_GUIDE.md" in names
        assert "manifest.json" in names
        assert "package_meta.json" in names
        for name in names:
            raw_content = zf.read(name).decode("utf-8", errors="ignore")
            assert "sk-SUPER-SECRET-NEVER-PACK" not in raw_content, f"密钥泄漏在归档文件: {name}"

    # ==================== Restore on Completely Blank Machine B ====================
    machine_b_dir = tmp_path / "brand_new_pc_blank_dir"
    assert not machine_b_dir.exists()

    cfg_b = MemoryOSConfig(data_dir=machine_b_dir)
    cfg_b.embedding.backend = "local-hash"
    cfg_b.embedding.hash_dim = 256
    mgr_b = MigrationManager(machine_b_dir)
    restore_res = mgr_b.restore_backup(
        enc_pkg,
        passphrase="MyStrongPassphrase!2026",
        config=cfg_b,
        embedder=LocalHashEmbeddingProvider(dimension=256),
    )
    assert restore_res["manifest_verified"] is True

    # Open fresh MemoryService on Machine B and verify EVERYTHING matches Machine A
    svc_b = MemoryService(
        cfg_b,
        embedder=LocalHashEmbeddingProvider(dimension=256),
        llm_providers={
            "ollama_local": MockLLMProvider("ollama_local", is_local=True),
            "zhipu": MockLLMProvider("zhipu", is_local=False),
        },
    )
    assert len(svc_b.db.list_conversations()) == len(svc_a.db.list_conversations())
    assert len(svc_b.db.list_messages()) == len(svc_a.db.list_messages())
    assert len(svc_b.db.list_memories()) == len(svc_a.db.list_memories())
    assert len(svc_b.db.list_relations()) == 1
    assert svc_b.db.list_relations()[0].obj == "王教授"
    assert svc_b.identity.get_or_create().ai_name == "拾忆·星火"
    assert svc_b.identity.get_or_create().user_address == "老朋友"
    assert len(svc_b.db.list_snapshots()) == 1
    assert (machine_b_dir / "media" / "sketch_note.txt").read_text(encoding="utf-8") == "robot blueprint v1"

    # Retrieval parity check on Machine B
    hits_b, _ = svc_b.retrieval.retrieve("为什么选择从事AI系统工程和具身机器人？", top_k=5)
    assert any(r.memory.memory_id == m_manual.memory_id for r in hits_b)

    # Verify CLI-equivalent verify check passes on Machine B
    v_res = mgr_b.verify()
    assert v_res["manifest_ok"] is True
    assert v_res["sqlite_exists"] is True
    assert v_res["faiss_exists"] is True


def test_corrupted_package_rollback_and_missing_index_rebuild(make_service, tmp_path: Path):
    svc, _, _ = make_service("resilience_data", dim=256)
    m = svc.add_memory(MemoryItem(memory_type=MemoryType.GOAL, content="保留原数据的关键记忆"))

    mgr = MigrationManager(svc.config.data_dir)
    good_zip = tmp_path / "good.zip"
    mgr.create_backup(good_zip)

    # 1. Corrupt a file inside the zip so manifest SHA-256 fails -> existing data MUST stay intact!
    tampered_zip = tmp_path / "tampered.zip"
    with zipfile.ZipFile(good_zip, "r") as zin, zipfile.ZipFile(tampered_zip, "w") as zout:
        for item in zin.infolist():
            content = zin.read(item.filename)
            if item.filename == "ledger/memories.jsonl":
                content = content + b'{"tampered": true}\n'
            zout.writestr(item, content)

    with pytest.raises(ValueError, match="完整性校验失败"):
        mgr.restore_backup(tampered_zip, config=svc.config, embedder=LocalHashEmbeddingProvider(dimension=256))

    # Original memory must still be untouched!
    assert svc.db.get_memory(m.memory_id) is not None

    # 2. Missing FAISS index rebuild test: delete index files completely and rebuild
    (svc.config.index_dir / "faiss.index").unlink()
    (svc.config.index_dir / "index_meta.json").unlink()
    rebuild_res = mgr.rebuild_all_derived(config=svc.config, embedder=LocalHashEmbeddingProvider(dimension=256))
    assert rebuild_res["vector_index"]["count"] == 1
    assert (svc.config.index_dir / "faiss.index").exists()


def test_embedding_dimension_swap_atomic_and_llm_model_switch(make_service):
    svc, _, _ = make_service("model_decouple", dim=256)
    m = svc.add_memory(MemoryItem(memory_type=MemoryType.SEMANTIC, content="向量维度切换测试记忆内容"))
    assert svc.vector_index.meta["dimension"] == 256

    # 1. Failing embedder during staging rebuild must leave old 256-dim index intact!
    class BrokenEmbedder(LocalHashEmbeddingProvider):
        def embed(self, texts: list[str]):
            raise RuntimeError("模拟新 Embedding 模型显存不足")

    with pytest.raises(RuntimeError, match="显存不足"):
        svc.rebuild_vector_index(new_embedder=BrokenEmbedder(model_name="broken-768", dimension=768))
    assert svc.vector_index.meta["dimension"] == 256
    hits_still_ok, _ = svc.retrieval.retrieve("向量维度切换", top_k=3)
    assert any(r.memory.memory_id == m.memory_id for r in hits_still_ok)

    # 2. Successful atomic swap to new 384-dim Embedding model
    new_emb = LocalHashEmbeddingProvider(model_name="local-hash-384-v2", dimension=384)
    meta = svc.rebuild_vector_index(new_embedder=new_emb)
    assert meta["dimension"] == 384
    assert meta["embedding_model"] == "local-hash-384-v2"
    hits_new, _ = svc.retrieval.retrieve("向量维度切换", top_k=3)
    assert any(r.memory.memory_id == m.memory_id for r in hits_new)

    # 3. Switch LLM across zhipu -> deepseek -> qwen without losing memories or persona
    p1 = svc.switch_llm("deepseek", reason="测试切换至 DeepSeek")
    p2 = svc.switch_llm("qwen", reason="测试切换至 Qwen")
    assert svc.config.llm.default_cloud_provider == "qwen"
    assert len(p2.model_history) == 2
    assert p2.version > p1.version
    assert svc.db.get_memory(m.memory_id) is not None
