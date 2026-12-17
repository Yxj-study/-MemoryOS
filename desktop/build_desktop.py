from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from generate_icon import generate_shiyi_ico

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    print("[1/3] 生成「拾忆」桌面图标...")
    generate_shiyi_ico(ROOT / "desktop" / "shiyi.ico")

    print("[2/3] 构建前端生产资源 (frontend/dist)...")
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if not npm:
        print("[错误] 未找到 npm，无法构建前端。")
        return 1
    r_fe = subprocess.run([npm, "run", "build"], cwd=str(ROOT / "frontend"))
    if r_fe.returncode != 0:
        print("[错误] 前端构建失败。")
        return r_fe.returncode

    print("[3/3] 检查 PyInstaller 并打包独立 Windows 桌面程序 MemoryOS.exe...")
    pyi = shutil.which("pyinstaller")
    if not pyi:
        print("[提示] 当前环境尚未安装 PyInstaller / pywebview。")
        print("如需生成独立 MemoryOS.exe，请先执行：")
        print("  pip install pyinstaller pywebview")
        print("然后再次运行：python desktop\\build_desktop.py")
        return 0

    r_pyi = subprocess.run([pyi, str(ROOT / "desktop" / "MemoryOS.spec"), "--noconfirm"], cwd=str(ROOT))
    if r_pyi.returncode != 0:
        return r_pyi.returncode

    print(f"[完成] 独立桌面程序已输出至: {ROOT / 'dist' / 'MemoryOS' / 'MemoryOS.exe'}")
    print("可使用 Inno Setup 编译 desktop\\installer.iss 生成 Windows 安装包。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
