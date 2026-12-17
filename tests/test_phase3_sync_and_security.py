from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from memoryos.api.app import create_app
from memoryos.config import MemoryOSConfig
from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import MemoryItem
from memoryos.memory.service import MemoryService
from memoryos.providers.embedding import LocalHashEmbeddingProvider
from memoryos.providers.llm import MockLLMProvider
from scripts.release_privacy_audit import audit_directory_tree, audit_paths, collect_whitelisted_files


def _make_service(data_dir: Path) -> MemoryService:
    cfg = MemoryOSConfig(data_dir=data_dir)
    cfg.embedding.backend = "local-hash"
    cfg.embedding.hash_dim = 128
    return MemoryService(
        cfg,
        embedder=LocalHashEmbeddingProvider(dimension=128),
        llm_providers={
            "ollama_local": MockLLMProvider("ollama_local", "qwen-local", is_local=True, available=True),
            "zhipu": MockLLMProvider("zhipu", "glm-4-flash", is_local=False, available=True),
        },
    )


def test_lan_pairing_bidirectional_sync_conflict_preservation_and_revocation(tmp_path: Path):
    svc = _make_service(tmp_path / "desktop_user")
    app = create_app(service=svc)
    client = TestClient(app)

    # 1. Hardware profile & run mode switch (local_only forces allow_private_to_cloud=False)
    hw = client.get("/api/v1/system/hardware")
    assert hw.status_code == 200
    assert hw.json()["recommended_mode"] in ("light", "balanced", "local_only")

    rm = client.put("/api/v1/system/run-mode", json={"run_mode": "local_only"})
    assert rm.status_code == 200
    assert svc.settings_store.load().behavior.run_mode == "local_only"
    assert svc.settings_store.load().behavior.allow_private_to_cloud is False

    # 2. Untrusted external web Origin is blocked with 403
    evil = client.get("/api/v1/memories", headers={"Origin": "https://untrusted-site.example"})
    assert evil.status_code == 403

    # 3. One-time QR pairing code contains ZERO API keys and cannot be reused
    init_resp = client.post("/api/v1/sync/pair/init", json={"port": 8000, "ttl_seconds": 300})
    assert init_resp.status_code == 200
    pair_info = init_resp.json()
    qr_obj = json.loads(pair_info["qr_payload"])
    assert qr_obj["contains_api_keys"] is False
    assert set(qr_obj.keys()) == {"protocol", "server_url", "code", "expires_at", "contains_api_keys"}

    claim = client.post(
        "/api/v1/sync/pair/claim",
        json={"code": pair_info["code"], "device_id": "dev_phone_1", "device_name": "测试安卓手机", "platform": "android"},
    )
    assert claim.status_code == 200
    dev_token = claim.json()["device_token"]
    assert dev_token.startswith("mos_dev_")

    # Reusing the same one-time code MUST fail
    reuse = client.post(
        "/api/v1/sync/pair/claim",
        json={"code": pair_info["code"], "device_id": "dev_phone_2", "device_name": "冒充设备", "platform": "android"},
    )
    assert reuse.status_code == 400

    # 4. Unauthenticated sync rejected with 401
    assert client.post("/api/v1/sync/pull", json={}).status_code == 401
    assert client.post("/api/v1/sync/push", json={"memories": []}).status_code == 401

    auth_headers = {"X-MemoryOS-Device-Token": dev_token}

    # 5. Desktop creates a memory; Mobile pushes a new offline memory + pulls desktop memory
    desk_mem = svc.add_memory(
        MemoryItem(
            content="桌面端记录：我计划今年完成跨平台个人记忆系统的发布。",
            summary="计划完成跨平台记忆系统发布",
            memory_type=MemoryType.GOAL,
            privacy_level=PrivacyLevel.PRIVATE,
        )
    )

    push_resp = client.post(
        "/api/v1/sync/push",
        headers=auth_headers,
        json={
            "memories": [
                {
                    "memory_id": "mem_mobile_offline_01",
                    "memory_type": "episodic",
                    "content": "手机端离线记录：在公园散步时构思了时光回信功能。",
                    "summary": "公园散步构思时光回信",
                    "privacy_level": "private",
                    "version": 1,
                }
            ]
        },
    )
    assert push_resp.status_code == 200
    assert push_resp.json()["inserted"] == 1
    assert svc.db.get_memory("mem_mobile_offline_01") is not None

    pull_resp = client.post("/api/v1/sync/pull", headers=auth_headers, json={})
    assert pull_resp.status_code == 200
    pulled_ids = {m["memory_id"] for m in pull_resp.json()["memories"]}
    assert desk_mem.memory_id in pulled_ids
    assert "mem_mobile_offline_01" in pulled_ids

    # 6. Concurrent edit conflict preservation (NEVER silently overwrite existing record!)
    conflict_push = client.post(
        "/api/v1/sync/push",
        headers=auth_headers,
        json={
            "memories": [
                {
                    "memory_id": desk_mem.memory_id,
                    "memory_type": "goal",
                    "content": "手机端同时修改了同一条目标：希望年底前完成移动端上线。",
                    "summary": "并发修改版本",
                    "privacy_level": "private",
                    "version": 1,
                }
            ]
        },
    )
    assert conflict_push.status_code == 200
    cdata = conflict_push.json()
    assert len(cdata["conflicts"]) == 1
    # Original desktop memory content MUST remain intact!
    assert "跨平台个人记忆系统" in svc.db.get_memory(desk_mem.memory_id).content
    # Conflict branch MUST exist as a linked sibling!
    conflict_id = cdata["conflicts"][0]["conflict_memory_id"]
    conflict_mem = svc.db.get_memory(conflict_id)
    assert conflict_mem is not None
    assert "sync_conflict" in conflict_mem.tags

    # 7. Device revocation immediately blocks further sync access
    rev = client.delete("/api/v1/sync/devices/dev_phone_1")
    assert rev.status_code == 200
    assert client.post("/api/v1/sync/pull", headers=auth_headers, json={}).status_code == 401
    assert client.post("/api/v1/sync/push", headers=auth_headers, json={"memories": []}).status_code == 401


def test_two_independent_users_data_isolation(tmp_path: Path):
    svc_a = _make_service(tmp_path / "user_alpha")
    svc_b = _make_service(tmp_path / "user_beta")

    svc_a.add_memory(MemoryItem(content="用户A的私密日记：周末去爬山。", summary="周末去爬山", memory_type=MemoryType.EPISODIC))
    svc_b.add_memory(MemoryItem(content="用户B的读书笔记：学习分布式一致性。", summary="分布式一致性", memory_type=MemoryType.SEMANTIC))

    mems_a = [m.content for m in svc_a.db.list_memories()]
    mems_b = [m.content for m in svc_b.db.list_memories()]

    assert any("用户A" in c for c in mems_a)
    assert not any("用户B" in c for c in mems_a)
    assert any("用户B" in c for c in mems_b)
    assert not any("用户A" in c for c in mems_b)


def test_release_privacy_audit_passes_clean_repo_and_catches_leaks(tmp_path: Path):
    repo_root = Path(__file__).resolve().parents[1]
    clean_files = collect_whitelisted_files(repo_root)
    assert len(clean_files) > 30
    assert audit_paths(repo_root, clean_files) == []

    # Create a dirty staging folder and verify scanner blocks secrets, .env, sqlite, and personal data
    dirty = tmp_path / "dirty_release"
    dirty.mkdir()
    (dirty / ".env").write_text("ZHIPU_API_KEY=demo", encoding="utf-8")
    (dirty / "leaked.db").write_bytes(b"sqlite")
    (dirty / "app.py").write_text('KEY = "sk-1234567890abcdef1234567890abcdef"\nUSER = "杰少"\n', encoding="utf-8")

    findings = audit_directory_tree(dirty)
    categories = {f.category for f in findings}
    assert "FORBIDDEN_FILE" in categories
    assert "FORBIDDEN_EXTENSION" in categories
    assert "SECRET_LEAK" in categories
    assert "PERSONAL_DATA" in categories
