from __future__ import annotations

import functools
import http.server
import socket
import threading
import time
import urllib.request
from pathlib import Path

import pytest
import uvicorn

from memoryos.api.app import create_app
from memoryos.config import MemoryOSConfig
from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import MemoryItem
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
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.15)
    raise RuntimeError(f"Server did not become ready at {url}")


class _QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def test_mobile_serverless_offline_and_desktop_sync(tmp_path: Path):
    """
    Proves the Phase 3 Serverless Local-First Architecture in a real headless Edge mobile viewport (390x844):
      1. Serves ONLY static frontend/dist (NO FastAPI backend!) -> app auto-activates standalone IndexedDB engine.
      2. Completes 8-step universal onboarding (with random AI name generator, ZERO developer personal data).
      3. Creates & persists memories 100% offline in IndexedDB (verified across full page reload).
      4. Verifies dedicated mobile 5-tab bottom navigation (首页/记忆/对话/时光/我的) and offline Past Self.
      5. Starts a separate Desktop FastAPI server, pairs via one-time code, runs real bidirectional sync,
         then SHUTS DOWN the Desktop server and verifies Mobile continues browsing both memories offline!
    """
    playwright_sync = pytest.importorskip("playwright.sync_api")
    dist_dir = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if not (dist_dir / "index.html").is_file():
        pytest.skip("frontend/dist not built yet")

    # 1. Pure static file server for PWA/Mobile (NO FastAPI backend!)
    static_port = _free_port()
    handler = functools.partial(_QuietStaticHandler, directory=str(dist_dir))
    static_srv = http.server.ThreadingHTTPServer(("127.0.0.1", static_port), handler)
    static_thread = threading.Thread(target=static_srv.serve_forever, daemon=True)
    static_thread.start()
    mobile_url = f"http://127.0.0.1:{static_port}"

    # 2. Separate Desktop FastAPI server (on a different port) for optional LAN pairing & sync test
    desk_cfg = MemoryOSConfig(data_dir=tmp_path / "desktop_pc")
    desk_cfg.embedding.backend = "local-hash"
    desk_cfg.embedding.hash_dim = 128
    desk_svc = MemoryService(
        desk_cfg,
        embedder=LocalHashEmbeddingProvider(dimension=128),
        llm_providers={"ollama_local": MockLLMProvider("ollama_local", "qwen-local", is_local=True, available=True)},
    )
    desk_svc.add_memory(
        MemoryItem(
            content="电脑端原有记忆：2026年在书房完成了长期记忆架构初稿。",
            summary="完成长期记忆架构初稿",
            memory_type=MemoryType.EPISODIC,
            privacy_level=PrivacyLevel.PRIVATE,
        )
    )
    desk_app = create_app(service=desk_svc)
    desk_port = _free_port()
    desk_url = f"http://127.0.0.1:{desk_port}"
    desk_server = uvicorn.Server(uvicorn.Config(desk_app, host="127.0.0.1", port=desk_port, log_level="error"))
    desk_thread = threading.Thread(target=desk_server.run, daemon=True)
    desk_thread.start()
    _wait_ready(f"{desk_url}/api/v1/health")

    pair_data = desk_app.state.sync_manager.create_pairing_code(server_url=desk_url, ttl_seconds=300)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    page_errors: list[str] = []

    try:
        with playwright_sync.sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge", headless=True)
            context = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
            page = context.new_page()
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            # Step 1: Open pure static PWA (zero backend!) -> 8-step universal onboarding
            page.goto(mobile_url, wait_until="networkidle")
            page.get_by_test_id("onboarding-modal").wait_for(state="visible", timeout=10000)
            page.wait_for_timeout(250)
            page.screenshot(path=str(SCREENSHOT_DIR / "mobile_01_onboarding.png"))

            page.get_by_test_id("onboarding-next").click()  # 1 -> 2
            page.get_by_test_id("onboarding-username").fill("林同学")
            page.get_by_test_id("onboarding-next").click()  # 2 -> 3
            page.get_by_test_id("onboarding-random-name").click()  # Test random AI name generator
            page.wait_for_timeout(150)
            ai_val = page.get_by_test_id("onboarding-ainame").input_value()
            assert ai_val.strip() != "", "Random AI name generator did not populate a name"

            for _ in range(5):  # 3->4->5->6->7->8
                page.get_by_test_id("onboarding-next").click()
                page.wait_for_timeout(150)

            page.get_by_test_id("onboarding-finish").click()
            page.get_by_test_id("onboarding-modal").wait_for(state="hidden", timeout=6000)

            # Verify dedicated Mobile Top Bar & 5-Tab Bottom Nav
            page.get_by_test_id("mobile-topbar").wait_for(state="visible")
            page.get_by_test_id("mobile-bottom-nav").wait_for(state="visible")
            playwright_sync.expect(page.get_by_test_id("home-greeting")).to_contain_text("林同学", timeout=5000)

            # Step 2: Record a memory 100% OFFLINE in IndexedDB (no FastAPI!)
            page.get_by_role("button", name="记录记忆").click()
            page.get_by_test_id("home-composer").fill("手机端纯离线日记：希望明年能去海边看一次完整的日出。")
            page.get_by_test_id("home-submit").click()
            page.wait_for_timeout(500)

            # Reload browser completely to prove true IndexedDB persistence with zero server!
            page.reload(wait_until="networkidle")
            page.get_by_test_id("mobile-bottom-nav").wait_for(state="visible", timeout=8000)
            playwright_sync.expect(page.locator("body")).to_contain_text("海边看一次完整的日出", timeout=6000)
            page.screenshot(path=str(SCREENSHOT_DIR / "mobile_02_home_offline.png"))

            # Step 3: Navigate to Mobile 「时光」Hub (Past Self) & capture screenshot
            page.get_by_test_id("mobile-nav-time").click()
            page.get_by_test_id("mobile-time-hub").wait_for(state="visible")
            page.wait_for_timeout(350)
            page.screenshot(path=str(SCREENSHOT_DIR / "mobile_03_time_hub.png"))

            # Step 4: Navigate to Mobile 「我的」Hub -> Pair with Desktop & Run Bidirectional Sync
            page.get_by_test_id("mobile-nav-me").click()
            page.get_by_test_id("mobile-me-page").wait_for(state="visible")
            page.get_by_test_id("open-pair-form-btn").click()
            page.get_by_test_id("pair-server-url").fill(desk_url)
            page.get_by_test_id("pair-code-input").fill(pair_data["code"])
            page.get_by_test_id("pair-confirm-btn").click()
            page.get_by_test_id("mobile-sync-now").wait_for(state="visible", timeout=6000)
            page.get_by_test_id("mobile-sync-now").click()
            page.wait_for_timeout(900)
            page.screenshot(path=str(SCREENSHOT_DIR / "mobile_04_me_synced.png"))

            # Verify Desktop received Mobile's offline memory!
            desk_texts = [m.content for m in desk_svc.db.list_memories()]
            assert any("海边看一次完整的日出" in t for t in desk_texts), f"Desktop missing mobile memory: {desk_texts}"

            # Step 5: SHUT DOWN Desktop server completely -> Mobile still browses BOTH memories offline!
            desk_server.should_exit = True
            desk_thread.join(timeout=5)

            page.get_by_test_id("mobile-nav-memories").click()
            page.wait_for_timeout(500)
            playwright_sync.expect(page.locator("body")).to_contain_text("海边看一次完整的日出", timeout=5000)
            playwright_sync.expect(page.locator("body")).to_contain_text("长期记忆架构初稿", timeout=5000)
            page.screenshot(path=str(SCREENSHOT_DIR / "mobile_05_memories_desktop_off.png"))

            browser.close()
    finally:
        desk_server.should_exit = True
        static_srv.shutdown()
        static_srv.server_close()

    assert not page_errors, f"Uncaught mobile standalone errors: {page_errors}"
    for fname in (
        "mobile_01_onboarding.png",
        "mobile_02_home_offline.png",
        "mobile_03_time_hub.png",
        "mobile_04_me_synced.png",
        "mobile_05_memories_desktop_off.png",
    ):
        assert (SCREENSHOT_DIR / fname).is_file(), f"Missing mobile screenshot: {fname}"
