from __future__ import annotations

import io
import json
import time
import zipfile
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from memoryos.api.app import create_app


def test_phase2_keyring_settings_onboarding_albums_milestones_graph(make_service):
    svc, _, _ = make_service("phase2_core")
    app = create_app(service=svc)
    client = TestClient(app)

    # 1. Fresh Home summary MUST contain ZERO fake data
    r_home0 = client.get("/api/v1/home/summary")
    assert r_home0.status_code == 200
    assert r_home0.json()["has_any_data"] is False
    assert r_home0.json()["recent_memories"] == []
    assert r_home0.json()["recent_conversations"] == []

    # 2. Onboarding completion persists display_name & AI name
    r_ob = client.post(
        "/api/v1/onboarding/complete",
        json={"user_name": "杰少", "ai_name": "拾忆", "user_address": "杰少"},
    )
    assert r_ob.status_code == 200
    assert client.get("/api/v1/onboarding").json()["completed"] is True
    assert client.get("/api/v1/home/summary").json()["user_display_name"] == "杰少"

    # 3. Provider API Key stored safely via SecretStore, NEVER leaked in settings.json or GET /models
    r_prov = client.put(
        "/api/v1/models/providers/zhipu",
        json={
            "kind": "openai_compatible",
            "label": "智谱 GLM",
            "base_url": "https://open.bigmodel.cn/api/paas/v4",
            "model": "glm-4-flash",
            "api_key": "sk-TEST-KEYRING-SECRET-8899",
        },
    )
    assert r_prov.status_code == 200
    assert r_prov.json()["has_api_key"] is True
    assert "sk-TEST-KEYRING-SECRET-8899" not in r_prov.json()["masked_api_key"]

    settings_raw = (svc.config.data_dir / "settings.json").read_text(encoding="utf-8")
    assert "sk-TEST-KEYRING-SECRET-8899" not in settings_raw

    # Clean up key from OS keyring after verification
    client.delete("/api/v1/models/providers/zhipu/key")

    # 4. Create 2 memories, inspect version history & merge them non-destructively
    m1 = client.post(
        "/api/v1/memories",
        json={
            "content": "2026年准备开发拾忆个人记忆系统。",
            "memory_type": "goal",
            "event_time": datetime(2026, 3, 1, tzinfo=timezone.utc).isoformat(),
            "related_entities": ["拾忆", "机器人"],
        },
    ).json()
    m2 = client.post(
        "/api/v1/memories",
        json={
            "content": "2026年希望用拾忆记录长期成长和人生节点。",
            "memory_type": "goal",
            "event_time": datetime(2026, 4, 1, tzinfo=timezone.utc).isoformat(),
            "related_entities": ["拾忆"],
        },
    ).json()

    merged = client.post(
        "/api/v1/memories/merge",
        json={
            "memory_ids": [m1["memory_id"], m2["memory_id"]],
            "merged_content": "2026年开发拾忆系统，长期记录个人成长与机器人计划。",
        },
    )
    assert merged.status_code == 200
    merged_id = merged.json()["memory_id"]

    detail = client.get(f"/api/v1/memories/{merged_id}").json()
    assert len(detail["versions"]) >= 2
    assert len(detail["linked_memories"]) == 2

    # 5. Favorite memory, create album & milestone, verify Knowledge Graph
    client.post(f"/api/v1/memories/{merged_id}/favorite", json={"favorited": True})
    favs = client.get("/api/v1/memories", params={"favorited_only": True}).json()
    assert any(x["memory_id"] == merged_id for x in favs)

    alb = client.post("/api/v1/albums", json={"title": "拾忆的诞生", "description": "记录系统从0到1"}).json()
    assert alb["title"] == "拾忆的诞生"
    ms = client.post("/api/v1/milestones", json={"year": 2026, "month": 12, "title": "发布拾忆第二阶段"}).json()
    assert ms["title"] == "发布拾忆第二阶段"

    graph = client.get("/api/v1/graph").json()
    assert len(graph["nodes"]) >= 3
    assert len(graph["edges"]) >= 2


def test_phase2_sse_stream_ephemeral_and_safe_zip_wizard(make_service):
    svc, _, _ = make_service("phase2_stream_zip")
    app = create_app(service=svc)
    client = TestClient(app)

    # 1. SSE Streaming chat (ephemeral mode must NOT persist conversation)
    with client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={"message": "临时测试一下流式输出", "privacy_level": "private", "ephemeral": True},
    ) as resp:
        assert resp.status_code == 200
        lines = [ln for ln in resp.iter_lines() if ln.startswith("data:")]
    assert any('"type": "meta"' in ln for ln in lines)
    assert any('"type": "delta"' in ln for ln in lines)
    assert any('"type": "done"' in ln for ln in lines)
    assert len(client.get("/api/v1/conversations").json()) == 0

    # 2. Normal SSE stream persists conversation & supports rename + save-memory
    with client.stream(
        "POST",
        "/api/v1/chat/stream",
        json={"message": "我希望以后做一个陪我聊天的小机器人。", "privacy_level": "private", "ephemeral": False},
    ) as resp:
        assert resp.status_code == 200
        events = [json.loads(ln[5:].strip()) for ln in resp.iter_lines() if ln.startswith("data:")]
    meta_evt = next(e for e in events if e["type"] == "meta")
    conv_id = meta_evt["conversation_id"]
    user_msg_id = meta_evt["user_message_id"]
    assert conv_id is not None

    r_ren = client.patch(f"/api/v1/conversations/{conv_id}", json={"title": "机器人梦想对话"})
    assert r_ren.status_code == 200
    assert r_ren.json()["title"] == "机器人梦想对话"

    r_sav = client.post(f"/api/v1/messages/{user_msg_id}/save-memory", json={"memory_type": "goal"})
    assert r_sav.status_code == 200

    # 3. Zip Slip attack MUST be blocked by safe ZIP extractor!
    evil_buf = io.BytesIO()
    with zipfile.ZipFile(evil_buf, "w") as zf:
        zf.writestr("../evil.txt", "malicious")
        zf.writestr("conversations.json", "[]")
    r_evil = client.post(
        "/api/v1/import/chatgpt/upload-preview",
        files={"file": ("evil.zip", evil_buf.getvalue(), "application/zip")},
        data={"privacy_level": "private"},
    )
    assert r_evil.status_code == 400
    assert "越界" in r_evil.json()["detail"]

    # 4. Valid ZIP ChatGPT upload preview + background import job completion
    good_buf = io.BytesIO()
    t_2026 = datetime(2026, 8, 1, tzinfo=timezone.utc).timestamp()
    sample = [
        {
            "id": "zip-conv-001",
            "title": "ZIP向导实测会话",
            "create_time": t_2026,
            "update_time": t_2026,
            "current_node": "n1",
            "mapping": {
                "n1": {
                    "id": "n1",
                    "parent": None,
                    "children": [],
                    "message": {
                        "id": "n1",
                        "author": {"role": "user"},
                        "create_time": t_2026,
                        "content": {"parts": ["今天通过ZIP向导成功导入了历史聊天记录。"]},
                    },
                }
            },
        }
    ]
    with zipfile.ZipFile(good_buf, "w") as zf:
        zf.writestr("conversations.json", json.dumps(sample, ensure_ascii=False))

    r_pv = client.post(
        "/api/v1/import/chatgpt/upload-preview",
        files={"file": ("chatgpt_export.zip", good_buf.getvalue(), "application/zip")},
        data={"privacy_level": "private"},
    )
    assert r_pv.status_code == 200
    pv = r_pv.json()
    assert pv["total_conversations"] == 1

    r_start = client.post(
        "/api/v1/import/chatgpt/start",
        json={"upload_token": pv["upload_token"], "selected_indices": [0], "extract_memories": True},
    )
    assert r_start.status_code == 200
    job_id = r_start.json()["job_id"]

    for _ in range(30):
        st = client.get(f"/api/v1/jobs/{job_id}").json()
        if st["status"] in ("completed", "failed", "cancelled"):
            break
        time.sleep(0.05)
    assert st["status"] == "completed"
    assert st["succeeded"] == 1

    # 5. Storage breakdown & downloadable backup pack
    st_info = client.get("/api/v1/migration/storage-info").json()
    assert st_info["total_bytes"] > 0

    r_dl = client.post("/api/v1/migration/export-download", json={"passphrase": "PackPass2026"})
    assert r_dl.status_code == 200
    assert r_dl.content.startswith(b"MEMOSENC01")
