from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient

from memoryos.api.app import create_app


def test_fastapi_end_to_end_routes_and_web_ui(make_service, tmp_path: Path):
    svc, _, _ = make_service("api_e2e")
    app = create_app(service=svc)
    client = TestClient(app)

    # 1. Warm dark-mode Web UI & health
    r_ui = client.get("/")
    assert r_ui.status_code == 200
    assert "拾忆 · MemoryOS" in r_ui.text
    assert "往日的我" in r_ui.text

    assert client.get("/api/v1/health").json()["status"] == "ok"

    # 2. Create memory, pin, correct, search, timeline
    r_mem = client.post(
        "/api/v1/memories",
        json={
            "content": "2026年我希望顺利毕业并开始搭建MemoryOS。",
            "memory_type": "goal",
            "event_time": datetime(2026, 6, 1, tzinfo=timezone.utc).isoformat(),
            "privacy_level": "private",
            "importance": 0.9,
        },
    )
    assert r_mem.status_code == 200
    mid = r_mem.json()["memory_id"]

    assert client.post(f"/api/v1/memories/{mid}/pin", json={"pinned": True}).json()["pinned"] is True

    r_search = client.post("/api/v1/memories/search", json={"query": "顺利毕业 MemoryOS", "top_k": 5})
    assert r_search.status_code == 200
    assert any(x["memory"]["memory_id"] == mid for x in r_search.json()["results"])

    r_tl = client.get("/api/v1/timeline", params={"year": 2026})
    assert r_tl.status_code == 200
    assert "2026-06" in r_tl.json()

    # 3. Chat endpoint (private routes to local mock)
    r_chat = client.post("/api/v1/chat", json={"message": "我2026年的愿望是什么？", "privacy_level": "private"})
    assert r_chat.status_code == 200
    assert r_chat.json()["is_local"] is True

    # 4. Past Self snapshot, chat, and cross-time reply
    r_snap = client.post(
        "/api/v1/past-self/snapshot",
        json={"cutoff_time": "2026-12-31T23:59:59+00:00", "label": "2026年的我"},
    )
    assert r_snap.status_code == 200
    assert r_snap.json()["memory_count"] >= 1

    r_ps_chat = client.post(
        "/api/v1/past-self/chat",
        json={"question": "你现在最大的愿望是什么？", "cutoff_time": "2026-12-31T23:59:59+00:00"},
    )
    assert r_ps_chat.status_code == 200
    assert "MemoryOS" in r_ps_chat.json()["reply"] or "毕业" in r_ps_chat.json()["reply"]

    r_reply = client.post(
        "/api/v1/past-self/reply",
        json={
            "past_memory_id": mid,
            "reply_content": "十年后回信：你当时的愿望已经一步步实现了！",
            "reply_time": "2036-06-01T00:00:00+00:00",
        },
    )
    assert r_reply.status_code == 200
    assert r_reply.json()["memory_type"] == "growth"

    # 5. Identity evolution & model switching
    r_id = client.patch("/api/v1/identity", json={"user_address": "朋友", "change_note": "API测试更新"})
    assert r_id.status_code == 200
    assert r_id.json()["user_address"] == "朋友"

    r_sw = client.post("/api/v1/models/switch", json={"provider_name": "deepseek"})
    assert r_sw.status_code == 200

    # 6. Backup & verify via API
    bak_path = tmp_path / "api_backup.zip"
    r_bak = client.post("/api/v1/migration/backup", json={"output_path": str(bak_path)})
    assert r_bak.status_code == 200
    assert bak_path.exists()

    r_ver = client.post("/api/v1/migration/verify")
    assert r_ver.status_code == 200
    assert r_ver.json()["manifest_ok"] is True
