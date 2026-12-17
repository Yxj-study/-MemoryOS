from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]


def main() -> int:
    default_dir = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MemoryOS" / "data"
    data_dir = Path(os.environ.get("MEMORYOS_DATA_DIR", str(default_dir)))
    rt_path = data_dir / ".runtime.json"
    if not rt_path.is_file():
        print("[拾忆] 当前未检测到正在运行的拾忆服务。")
        return 0

    try:
        rt = json.loads(rt_path.read_text(encoding="utf-8"))
        pid = int(rt.get("pid", 0))
    except Exception:
        rt_path.unlink(missing_ok=True)
        print("[拾忆] 运行状态文件异常，已清理。")
        return 0

    if pid > 0:
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, check=False)
            else:
                os.kill(pid, signal.SIGTERM)
            print(f"[拾忆] 已安全停止后台服务（PID={pid}）。")
        except Exception as exc:
            print(f"[拾忆] 停止进程时出现提示：{exc}")

    rt_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
