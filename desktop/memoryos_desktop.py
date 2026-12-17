from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

# Prevent Windows OpenMP duplicate libiomp5md.dll abort when FAISS + PyTorch coexist
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")


def _ensure_std_streams() -> None:
    """In PyInstaller console=False windowed mode, sys.stdout/sys.stderr are None on double-click."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        log_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MemoryOS" / "data" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_fp = open(log_dir / "desktop.log", "a", encoding="utf-8", buffering=1)
    except Exception:
        log_fp = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = log_fp
    if sys.stderr is None:
        sys.stderr = log_fp


_ensure_std_streams()

import uvicorn

from memoryos.api.app import create_app
from memoryos.config import default_user_data_dir, load_config
from memoryos.memory.service import MemoryService


def _asset_path(rel: str) -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(getattr(sys, "_MEIPASS")) / rel
    return Path(__file__).resolve().parent / rel


def _pick_local_port(start: int = 18080, end: int = 18120) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("未找到可用的本地回环端口（18080-18120）。")


def _wait_health(port: int, timeout_sec: float = 20.0) -> bool:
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
    # Self-test mode for automated verification of frozen executable without blocking on GUI window
    smoke_mode = "--smoke-test" in sys.argv

    data_dir = default_user_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    port = _pick_local_port()

    cfg = load_config(data_dir=data_dir)
    if not os.environ.get("MEMORYOS_EMBEDDING_BACKEND"):
        cfg.embedding.backend = "local-hash"

    service = MemoryService(cfg)
    app = create_app(service=service)

    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_config=None,
            access_log=False,
        )
    )
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()

    if not _wait_health(port):
        print("[拾忆桌面端 · 错误] 本地记忆引擎启动超时。")
        return 1

    url = f"http://127.0.0.1:{port}"
    if smoke_mode:
        # Probe health + root HTML + stats, then exit cleanly with code 0
        with urllib.request.urlopen(f"{url}/api/v1/health", timeout=3.0) as r1:
            health_body = r1.read().decode("utf-8")
        with urllib.request.urlopen(f"{url}/", timeout=3.0) as r2:
            html_body = r2.read().decode("utf-8")
        print(f"SMOKE_OK port={port} data_dir={data_dir} health={health_body} html_ok={'拾忆' in html_body}")
        server.should_exit = True
        server_thread.join(timeout=3)
        return 0

    # Launch native Edge WebView2 desktop window + optional Windows System Tray
    try:
        import webview  # type: ignore[import-not-found]

        exiting = {"flag": False}
        window = webview.create_window(
            title="拾忆 · MemoryOS",
            url=url,
            width=1280,
            height=820,
            min_size=(960, 640),
            background_color="#FAF8F5",
        )

        tray_icon = None
        try:
            import pystray  # type: ignore[import-not-found]
            from PIL import Image  # type: ignore[import-not-found]

            ico_path = _asset_path("shiyi.ico")
            img = Image.open(str(ico_path)) if ico_path.is_file() else Image.new("RGB", (64, 64), (44, 109, 106))

            def on_show(icon, item):
                try:
                    window.show()
                except Exception:
                    pass

            def on_open_data(icon, item):
                try:
                    os.startfile(str(data_dir))  # type: ignore[attr-defined]
                except Exception:
                    pass

            def on_quit(icon, item):
                exiting["flag"] = True
                icon.stop()
                server.should_exit = True
                try:
                    window.destroy()
                except Exception:
                    pass

            menu = pystray.Menu(
                pystray.MenuItem("打开 拾忆 · MemoryOS", on_show, default=True),
                pystray.MenuItem("打开本地记忆目录", on_open_data),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("完全退出拾忆", on_quit),
            )
            tray_icon = pystray.Icon("MemoryOS_Shiyi", img, "拾忆 · MemoryOS", menu)
            threading.Thread(target=tray_icon.run, daemon=True).start()

            def on_closing():
                if not exiting["flag"]:
                    window.hide()
                    return False  # Minimize to tray instead of killing backend!
                return True

            window.events.closing += on_closing
        except Exception:
            pass

        webview.start(gui="edgechromium")
        if tray_icon is not None:
            try:
                tray_icon.stop()
            except Exception:
                pass
        server.should_exit = True
        return 0
    except ImportError:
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
        print(f"[拾忆] 本地服务已运行于 {url}")
        server_thread.join()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
