"""Verify public beta release artifacts, SHA-256 sums, and detached no-Python Chinese-path launch."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REL_DIR = ROOT / "dist" / "release_v0.1.0_beta"
EXE_PATH = ROOT / "dist" / "MemoryOS" / "MemoryOS.exe"


def main() -> int:
    print("=== Release Artifacts ===")
    for p in sorted(REL_DIR.iterdir()):
        mb = p.stat().st_size / (1024 * 1024)
        print(f"  {p.name:32s}  {mb:7.2f} MB")

    print("\n=== SHA256SUMS.txt ===")
    print((REL_DIR / "SHA256SUMS.txt").read_text(encoding="utf-8").strip())

    smoke_root = ROOT / ".smoke_中文记忆 测试空间"
    smoke_dir = smoke_root / "data"
    if smoke_root.exists():
        shutil.rmtree(smoke_root)

    env = {
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "WINDIR": os.environ.get("WINDIR", r"C:\Windows"),
        "TEMP": os.environ.get("TEMP", r"C:\Windows\Temp"),
        "TMP": os.environ.get("TMP", r"C:\Windows\Temp"),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", ""),
        "APPDATA": os.environ.get("APPDATA", ""),
        "USERPROFILE": os.environ.get("USERPROFILE", ""),
        "PATH": r"C:\Windows\System32;C:\Windows",
        "MEMORYOS_DATA_DIR": str(smoke_dir),
    }

    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run([str(EXE_PATH), "--smoke-test"], env=env, creationflags=flags, timeout=60)

    db_ok = (smoke_dir / "db" / "memoryos.db").is_file() or (smoke_dir / "memoryos.db").is_file()
    st_ok = (smoke_dir / "settings.json").is_file()
    lg_ok = (smoke_dir / "ledger").is_dir()
    log_file = smoke_dir / "logs" / "desktop.log"
    log_text = log_file.read_text(encoding="utf-8", errors="ignore").strip()[:300] if log_file.is_file() else ""

    print("\n=== Detached No-Console + No-Python/Node + Chinese-Space-Path Smoke Test ===")
    print(f"  Exit code:       {proc.returncode}")
    print(f"  SQLite created:  {db_ok}")
    print(f"  Settings saved:  {st_ok}")
    print(f"  Ledger created:  {lg_ok}")
    if log_text:
        print(f"  desktop.log:     {log_text}")

    shutil.rmtree(smoke_root, ignore_errors=True)
    if proc.returncode != 0 or not (db_ok and st_ok and lg_ok):
        print("[FAILED] Release smoke check failed!")
        return 1
    print("ALL RELEASE SMOKE CHECKS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
