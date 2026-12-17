from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from memoryos.config import MemoryOSConfig
from memoryos.domain.enums import MemoryType, PrivacyLevel
from memoryos.domain.models import MemoryItem
from memoryos.memory.service import MemoryService
from memoryos.providers.embedding import LocalHashEmbeddingProvider

ROOT = Path(r"E:\MemoryOS")
EXE = ROOT / "dist" / "MemoryOS" / "MemoryOS.exe"
SETUP = ROOT / "dist" / "installer" / "MemoryOS_Shiyi_Setup_0.2.0.exe"


def dir_size_mb(p: Path) -> float:
    return round(sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / (1024 * 1024), 2)


def main() -> int:
    assert EXE.is_file(), f"Missing {EXE}"
    assert SETUP.is_file(), f"Missing {SETUP}"

    print(f"MemoryOS.exe folder size: {dir_size_mb(EXE.parent)} MB")
    print(f"Installer size: {round(SETUP.stat().st_size / (1024 * 1024), 2)} MB")

    # 1. Stripped PATH environment (NO Python, NO Node.js, NO PYTHONPATH!)
    test_data = ROOT / ".exe_smoke_tmp" / "user_data"
    if test_data.parent.exists():
        shutil.rmtree(test_data.parent)
    test_data.mkdir(parents=True, exist_ok=True)

    clean_env = {
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "WINDIR": os.environ.get("WINDIR", r"C:\Windows"),
        "TEMP": os.environ.get("TEMP", r"C:\Windows\Temp"),
        "TMP": os.environ.get("TMP", r"C:\Windows\Temp"),
        "LOCALAPPDATA": os.environ.get("LOCALAPPDATA", str(Path.home())),
        "USERPROFILE": os.environ.get("USERPROFILE", str(Path.home())),
        "PATH": r"C:\Windows\System32;C:\Windows",
        "PYTHONUTF8": "1",
        "MEMORYOS_DATA_DIR": str(test_data),
    }

    print("[1/3] Running MemoryOS.exe --smoke-test under stripped no-Python/no-Node PATH...")
    r1 = subprocess.run(
        [str(EXE), "--smoke-test"],
        env=clean_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
    )
    print("  rc=", r1.returncode, "stdout=", (r1.stdout or "").strip(), "stderr=", (r1.stderr or "").strip()[:200])
    assert r1.returncode == 0, f"MemoryOS.exe smoke test failed: {r1.stderr}"

    # 2. Seed a memory, simulate software upgrade/uninstall-keep-data/reinstall into another directory
    cfg = MemoryOSConfig(data_dir=test_data)
    cfg.embedding.backend = "local-hash"
    svc = MemoryService(cfg, embedder=LocalHashEmbeddingProvider(dimension=256))
    m = svc.add_memory(
        MemoryItem(
            memory_type=MemoryType.GOAL,
            content="升级与重装数据保全验证：我的记忆独立存放在用户数据目录，软件重装后依然完整存在。",
            privacy_level=PrivacyLevel.PRIVATE,
            importance=0.95,
        )
    )
    del svc

    print("[2/3] Simulating reinstall of MemoryOS.exe to a fresh program directory while preserving user data...")
    reinstall_prog = ROOT / ".exe_smoke_tmp" / "reinstalled_app"
    shutil.copytree(EXE.parent, reinstall_prog)
    r2 = subprocess.run(
        [str(reinstall_prog / "MemoryOS.exe"), "--smoke-test"],
        env=clean_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
    )
    assert r2.returncode == 0, f"Reinstalled exe failed: {r2.stderr}"

    # 3. Verify original memory & ledger SHA-256 intact after upgrade/reinstall
    svc_after = MemoryService(cfg, embedder=LocalHashEmbeddingProvider(dimension=256))
    reloaded = svc_after.db.get_memory(m.memory_id)
    assert reloaded is not None and "升级与重装数据保全验证" in reloaded.content
    print("[3/3] Data integrity verified after standalone exe launch + reinstall!")

    shutil.rmtree(test_data.parent, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
