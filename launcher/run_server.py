from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def _default_data_dir() -> Path:
    if os.environ.get("MEMORYOS_DATA_DIR"):
        return Path(os.environ["MEMORYOS_DATA_DIR"])
    # Keep data in E:\MemoryOS\data during local dev, or %LOCALAPPDATA%\MemoryOS\data when frozen
    if getattr(sys, "frozen", False):
        base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MemoryOS" / "data"
        base.mkdir(parents=True, exist_ok=True)
        return base
    d = ROOT_DIR / "data"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _runtime_file(data_dir: Path) -> Path:
    return data_dir / ".runtime.json"


def _health_ok(port: int, timeout: float = 1.2) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _find_free_port(start: int = 8080, end: int = 8099) -> int:
    for port in range(start, end + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise RuntimeError("8080-8099 端口均被占用，请关闭其他占用端口的程序后重试。")


def _open_window(url: str, app_mode: bool = False) -> None:
    if app_mode:
        # Prefer Microsoft Edge / Chrome standalone desktop app window (zero address bar, native feel!)
        edge_candidates = [
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
        ]
        for exe in edge_candidates:
            if exe.is_file():
                subprocess.Popen([str(exe), f"--app={url}", "--window-size=1280,820"])
                return
    webbrowser.open(url)


def main() -> int:
    parser = argparse.ArgumentParser(description="MemoryOS（拾忆）一键启动器")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--data-dir", type=str, default="")
    parser.add_argument("--embedding-backend", type=str, default=os.environ.get("MEMORYOS_EMBEDDING_BACKEND", "local-hash"))
    parser.add_argument("--app-mode", action="store_true", help="以独立应用窗口模式打开（隐藏浏览器地址栏）")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    data_dir = Path(args.data_dir) if args.data_dir else _default_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    rt_path = _runtime_file(data_dir)

    # 1. Duplicate launch detection
    if rt_path.is_file():
        try:
            rt = json.loads(rt_path.read_text(encoding="utf-8"))
            existing_port = int(rt.get("port", args.port))
            if _health_ok(existing_port):
                url = f"http://127.0.0.1:{existing_port}"
                print(f"[拾忆] 检测到服务已在运行：{url}，正在为你直接打开窗口...")
                if not args.no_browser:
                    _open_window(url, app_mode=args.app_mode)
                return 0
        except Exception:
            pass

    # 2. Pick conflict-free local port (strictly 127.0.0.1)
    try:
        port = _find_free_port(args.port, args.port + 19)
    except RuntimeError as exc:
        print(f"[拾忆 · 错误] {exc}")
        return 1

    if port != args.port:
        print(f"[拾忆] 默认端口 {args.port} 已被占用，已自动切换至空闲端口 {port}。")

    # 3. Start FastAPI backend cleanly on 127.0.0.1
    env = os.environ.copy()
    env["MEMORYOS_DATA_DIR"] = str(data_dir)
    env["MEMORYOS_EMBEDDING_BACKEND"] = args.embedding_backend
    env["PYTHONPATH"] = str(ROOT_DIR) + os.pathsep + env.get("PYTHONPATH", "")

    log_dir = data_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = open(log_dir / "memoryos_server.log", "a", encoding="utf-8")

    cmd = [
        sys.executable,
        "-m",
        "memoryos.cli.main",
        "serve",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--data-dir",
        str(data_dir),
        "--embedding-backend",
        args.embedding_backend,
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(cmd, stdout=log_file, stderr=log_file, env=env, creationflags=creationflags)

    # 4. Wait for health check
    print(f"[拾忆] 正在启动本地记忆引擎（127.0.0.1:{port}）...")
    ready = False
    for _ in range(50):
        if proc.poll() is not None:
            print("[拾忆 · 错误] 后端服务提前退出，请运行「环境检查与修复.bat」或查看日志：", log_dir / "memoryos_server.log")
            return 1
        if _health_ok(port, timeout=1.0):
            ready = True
            break
        time.sleep(0.35)

    if not ready:
        print("[拾忆 · 错误] 等待服务启动超时，请查看日志：", log_dir / "memoryos_server.log")
        proc.terminate()
        return 1

    rt_path.write_text(
        json.dumps({"pid": proc.pid, "port": port, "data_dir": str(data_dir), "url": f"http://127.0.0.1:{port}"}, indent=2),
        encoding="utf-8",
    )

    url = f"http://127.0.0.1:{port}"
    print(f"[拾忆] 启动成功！访问地址：{url}")
    if not args.no_browser:
        _open_window(url, app_mode=args.app_mode)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
