from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from generate_icon import generate_shiyi_ico

ROOT = Path(__file__).resolve().parents[1]


def _find_iscc() -> Path | None:
    found = shutil.which("iscc")
    if found:
        return Path(found)
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ]
    for c in candidates:
        if c.is_file():
            return c
    return None


def main() -> int:
    print("[1/4] 生成「拾忆」桌面图标...")
    generate_shiyi_ico(ROOT / "desktop" / "shiyi.ico")

    print("[2/4] 检查前端生产包 (frontend/dist)...")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        npm = shutil.which("npm.cmd") or shutil.which("npm")
        if not npm:
            print("[错误] 未找到 npm，无法构建前端。")
            return 1
        r_fe = subprocess.run([npm, "run", "build"], cwd=str(ROOT / "frontend"))
        if r_fe.returncode != 0:
            return r_fe.returncode

    print("[3/4] 使用 PyInstaller 封装独立 Windows 桌面程序 MemoryOS.exe...")
    r_pyi = subprocess.run(
        [sys.executable, "-m", "PyInstaller", str(ROOT / "desktop" / "MemoryOS.spec"), "--noconfirm"],
        cwd=str(ROOT),
    )
    if r_pyi.returncode != 0:
        print("[错误] PyInstaller 打包失败。")
        return r_pyi.returncode

    exe_path = ROOT / "dist" / "MemoryOS" / "MemoryOS.exe"
    print(f"[完成] 独立桌面程序已生成: {exe_path}")

    print("[4/4] 使用 Inno Setup 6 编译 Windows 安装包...")
    iscc = _find_iscc()
    if not iscc:
        print("[提示] 未找到 Inno Setup (ISCC.exe)，跳过安装包编译。")
        return 0

    r_iss = subprocess.run([str(iscc), str(ROOT / "desktop" / "installer.iss")], cwd=str(ROOT / "desktop"))
    if r_iss.returncode != 0:
        print("[错误] Inno Setup 编译失败。")
        return r_iss.returncode

    setup_exe = ROOT / "dist" / "installer" / "MemoryOS_Shiyi_Setup_0.2.0.exe"
    print(f"[完成] Windows 安装程序已生成: {setup_exe}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
