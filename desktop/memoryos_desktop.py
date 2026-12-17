from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import uvicorn

from memoryos.api.app import create_app
from memoryos.config import load_config
from memoryos.memory.service import MemoryService


def _resolve_desktop_data_dir() -> Path:
    if os.environ.get("MEMORYOS_DATA_DIR"):
        p = Path(os.environ["MEMORYOS_DATA_DIR"])
    else:
        # Independent per-user data directory so software upgrades preserve all memories!
        p = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MemoryOS" / "data"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pick_local_port(start: int = 18080, end: int = 18120) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("未找到可用的本地回环端口（18080-18120）。")


def _wait_health(port: int, timeout_sec: float = 15.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=1.0) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.25)
    return False


def main() -> int:
    data_dir = _resolve_desktop_data_dir()
    port = _pick_local_port()

    cfg = load_config(data_dir=data_dir)
    if not os.environ.get("MEMORYOS_EMBEDDING_BACKEND"):
        cfg.embedding.backend = "local-hash"

    service = MemoryService(cfg)
    app = create_app(service=service)

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    )
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not _wait_health(port):
        print("[拾忆桌面端 · 错误] 本地记忆引擎启动超时。")
        return 1

    url = f"http://127.0.0.1:{port}"

    # Preferred native path: Edge WebView2 via pywebview
    try:
        import webview  # type: ignore[import-not-found]

        window = webview.create_window(
            title="拾忆 · MemoryOS",
            url=url,
            width=1280,
            height=820,
            min_size=(960, 640),
            background_color="#FAF8F5",
        )
        webview.start(gui="edgechromium")
        server.should_exit = True
        return 0
    except ImportError:
        # Clean zero-dependency fallback: Microsoft Edge standalone desktop app window
        edge_paths = [
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
        ]
        for exe in edge_paths:
            if exe.is_file():
                proc = subprocess.Popen([str(exe), f"--app={url}", "--window-size=1280,820"])
                proc.wait()
                server.should_exit = True
                return 0
        print(f"[拾忆] 本地服务已运行于 {url}（按 Ctrl+C 退出）")
        try:
            while server_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            server.should_exit = True
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
