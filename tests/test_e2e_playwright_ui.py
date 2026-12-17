from __future__ import annotations

import io
import json
import socket
import threading
import time
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest
import uvicorn

from memoryos.api.app import create_app
from memoryos.config import MemoryOSConfig
from memoryos.memory.service import MemoryService
from memoryos.providers.embedding import LocalHashEmbeddingProvider
from memoryos.providers.llm import MockLLMProvider

SCREENSHOT_DIR = Path(__file__).resolve().parents[1] / "docs" / "screenshots"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_ready(url: str, timeout: float = 15.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"{url}/api/v1/health", timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not become ready at {url}")


def test_playwright_full_gui_user_journey(tmp_path: Path):
    playwright_sync = pytest.importorskip("playwright.sync_api")
    dist_dir = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if not (dist_dir / "index.html").is_file():
        pytest.skip("frontend/dist not built yet")

    # 1. Start isolated live FastAPI server hosting built React frontend
    data_dir = tmp_path / "e2e_gui_data"
    cfg = MemoryOSConfig(data_dir=data_dir)
    cfg.embedding.backend = "local-hash"
    cfg.embedding.hash_dim = 256
    svc = MemoryService(
        cfg,
        embedder=LocalHashEmbeddingProvider(dimension=256),
        llm_providers={
            "ollama_local": MockLLMProvider("ollama_local", "qwen2.5:7b-local", is_local=True, available=True),
            "zhipu": MockLLMProvider("zhipu", "glm-4-flash", is_local=False, available=True),
            "deepseek": MockLLMProvider("deepseek", "deepseek-chat", is_local=False, available=True),
            "qwen": MockLLMProvider("qwen", "qwen-plus", is_local=False, available=True),
        },
    )
    app = create_app(service=svc)
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    _wait_ready(base_url)

    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []

    # Prepare a sample ChatGPT export ZIP for wizard E2E test (includes a past-year same-day entry for On This Day)
    zip_path = tmp_path / "sample_chatgpt_export.zip"
    now_utc = datetime.now(timezone.utc)
    t_2026 = datetime(2026, 5, 18, 9, 0, tzinfo=timezone.utc).timestamp()
    t_last_year_today = datetime(
        max(2020, now_utc.year - 1),
        now_utc.month,
        min(now_utc.day, 28),
        14,
        30,
        tzinfo=timezone.utc,
    ).timestamp()
    cgpt_sample = [
        {
            "id": "pw-conv-2026",
            "title": "2026年关于毕业与小机器人的畅想",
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
                        "content": {
                            "parts": [
                                "我希望2026年顺利毕业，工作顺利，等忙完了想亲手做一个能陪我聊天的小机器人。我的导师叫林老师。"
                            ]
                        },
                    },
                }
            },
        },
        {
            "id": "pw-conv-on-this-day",
            "title": "去年的今天写下的记录",
            "create_time": t_last_year_today,
            "update_time": t_last_year_today,
            "current_node": "n2",
            "mapping": {
                "n2": {
                    "id": "n2",
                    "parent": None,
                    "children": [],
                    "message": {
                        "id": "n2",
                        "author": {"role": "user"},
                        "create_time": t_last_year_today,
                        "content": {
                            "parts": [
                                "去年今天在图书馆整理了大语言模型和长期记忆架构的笔记，决定将来做一个真正能陪伴自己的系统。"
                            ]
                        },
                    },
                }
            },
        },
    ]
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("conversations.json", json.dumps(cgpt_sample, ensure_ascii=False))

    try:
        with playwright_sync.sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # Step A: Load root & complete 8-step Universal Onboarding Wizard (using neutral demo data)
            page.goto(base_url, wait_until="networkidle")
            page.get_by_test_id("onboarding-modal").wait_for(state="visible", timeout=8000)
            page.wait_for_timeout(250)
            page.screenshot(path=str(SCREENSHOT_DIR / "01_onboarding.png"))

            page.get_by_test_id("onboarding-next").click()  # Step 1 -> 2
            page.get_by_test_id("onboarding-username").fill("小林")
            page.get_by_test_id("onboarding-next").click()  # Step 2 -> 3
            page.get_by_test_id("onboarding-ainame").fill("拾光")
            page.get_by_test_id("onboarding-ainickname").fill("小光")
            page.get_by_test_id("onboarding-next").click()  # Step 3 -> 4 (Avatar & speaking style)
            page.wait_for_timeout(250)
            page.screenshot(path=str(SCREENSHOT_DIR / "01b_onboarding_avatar.png"))

            page.get_by_test_id("onboarding-next").click()  # Step 4 -> 5 (Run mode & brain selection + live probe)
            page.wait_for_timeout(600)
            playwright_sync.expect(page.get_by_test_id("onboarding-modal")).to_contain_text("为 拾光 选择运行模式与模型")
            page.screenshot(path=str(SCREENSHOT_DIR / "01c_onboarding_models.png"))

            page.get_by_test_id("onboarding-next").click()  # Step 5 -> 6 (Configure model)
            page.get_by_test_id("onboarding-next").click()  # Step 6 -> 7 (Import)
            page.get_by_test_id("onboarding-next").click()  # Step 7 -> 8 (Welcome)
            page.wait_for_timeout(250)
            playwright_sync.expect(page.get_by_test_id("onboarding-modal")).to_contain_text("欢迎回家，小林")
            page.screenshot(path=str(SCREENSHOT_DIR / "01d_onboarding_welcome.png"))

            page.get_by_test_id("onboarding-finish").click()
            page.get_by_test_id("onboarding-modal").wait_for(state="hidden", timeout=5000)

            # Verify personalized greeting with dynamic user + AI name & clean empty guide (ZERO fake data)
            playwright_sync.expect(page.get_by_test_id("home-greeting")).to_contain_text("小林", timeout=5000)
            page.get_by_test_id("home-empty-guide").wait_for(state="visible")
            page.screenshot(path=str(SCREENSHOT_DIR / "02_home_empty_light.png"))

            # Step B: 7-Step ChatGPT ZIP Import Wizard in Data Management
            page.get_by_test_id("nav-data").click()
            page.get_by_test_id("open-chatgpt-wizard").click()
            page.get_by_test_id("wizard-step1-next").click()
            page.get_by_test_id("chatgpt-file-input").set_input_files(str(zip_path))
            page.get_by_test_id("wizard-step3-next").wait_for(state="visible", timeout=8000)
            page.get_by_test_id("wizard-step3-next").click()
            page.get_by_test_id("wizard-step4-next").click()
            page.get_by_test_id("wizard-start-import").click()
            page.get_by_test_id("wizard-summary").wait_for(state="visible", timeout=10000)
            page.screenshot(path=str(SCREENSHOT_DIR / "03_data_chatgpt_wizard.png"))
            page.get_by_test_id("verify-btn").click()
            page.wait_for_timeout(400)

            # Step C: Home now displays REAL imported memories & goals
            page.get_by_test_id("nav-home").click()
            page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOT_DIR / "04_home_with_data_light.png"))

            # Step D: AI Chat SSE streaming + Cited memory + Right Drawer
            page.get_by_test_id("nav-chat").click()
            page.get_by_test_id("chat-input").fill("我2026年最大的愿望是什么？")
            page.get_by_test_id("chat-send").click()
            page.wait_for_timeout(1200)
            # Open right detail drawer by clicking first cited memory button if visible
            cited_btns = page.locator("button[title='点击查看完整记忆原文与版本']")
            if cited_btns.count() > 0:
                cited_btns.first.click()
                page.wait_for_timeout(400)
            page.screenshot(path=str(SCREENSHOT_DIR / "05_chat_stream_and_provenance.png"))
            close_drawer = page.get_by_test_id("close-detail-drawer")
            if close_drawer.count() > 0:
                close_drawer.click()
                page.wait_for_timeout(200)

            # Step E: Past Self (往日的我) snapshot & historical chat
            page.get_by_test_id("nav-pastself").click()
            page.get_by_test_id("build-snapshot-btn").click()
            page.get_by_test_id("era-snapshot-card").wait_for(state="visible", timeout=8000)
            page.get_by_test_id("pastself-question-input").fill("你现在最大的愿望是什么？")
            page.get_by_test_id("pastself-send-btn").click()
            page.wait_for_timeout(800)
            page.screenshot(path=str(SCREENSHOT_DIR / "06_past_self_capsule.png"))

            # Step F: Timeline (add milestone) & Knowledge Graph (D3 star map)
            page.get_by_test_id("nav-timeline").click()
            page.get_by_test_id("add-milestone-btn").click()
            page.get_by_test_id("milestone-title-input").fill("开发拾忆个人记忆系统")
            page.get_by_test_id("milestone-submit-btn").click()
            page.wait_for_timeout(400)
            page.screenshot(path=str(SCREENSHOT_DIR / "07_life_timeline.png"))

            page.get_by_test_id("nav-graph").click()
            page.get_by_test_id("graph-svg").wait_for(state="visible", timeout=8000)
            page.wait_for_timeout(900)
            page.screenshot(path=str(SCREENSHOT_DIR / "08_memory_star_map.png"))

            # Step G: Model Settings, System Settings & Dark Mode Verification
            page.get_by_test_id("nav-models").click()
            page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOT_DIR / "09_models_settings.png"))

            page.get_by_test_id("nav-settings").click()
            page.wait_for_timeout(400)
            page.screenshot(path=str(SCREENSHOT_DIR / "11_settings_ai_avatar.png"))

            page.get_by_test_id("theme-toggle").click()
            page.get_by_test_id("nav-home").click()
            page.wait_for_timeout(400)
            page.screenshot(path=str(SCREENSHOT_DIR / "10_home_dark_mode.png"))

            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)

    assert not page_errors, f"Uncaught frontend page errors: {page_errors}"
    for name in (
        "01_onboarding.png",
        "01b_onboarding_avatar.png",
        "01c_onboarding_models.png",
        "01d_onboarding_welcome.png",
        "04_home_with_data_light.png",
        "05_chat_stream_and_provenance.png",
        "06_past_self_capsule.png",
        "07_life_timeline.png",
        "08_memory_star_map.png",
        "09_models_settings.png",
        "10_home_dark_mode.png",
        "11_settings_ai_avatar.png",
    ):
        assert (SCREENSHOT_DIR / name).is_file(), f"Missing screenshot: {name}"
