from __future__ import annotations

import subprocess
from pathlib import Path

from generate_icon import generate_shiyi_ico

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    ico = generate_shiyi_ico(ROOT / "desktop" / "shiyi.ico")
    target = ROOT / "启动拾忆.bat"
    ps = (
        "$WshShell = New-Object -ComObject WScript.Shell; "
        "$Desktop = [Environment]::GetFolderPath('Desktop'); "
        "$Shortcut = $WshShell.CreateShortcut((Join-Path $Desktop '拾忆.lnk')); "
        f"$Shortcut.TargetPath = '{target}'; "
        f"$Shortcut.WorkingDirectory = '{ROOT}'; "
        f"$Shortcut.IconLocation = '{ico}'; "
        "$Shortcut.Description = '拾忆 · MemoryOS 个人数字记忆空间'; "
        "$Shortcut.Save()"
    )
    res = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    if res.returncode != 0:
        print(f"[拾忆 · 错误] 创建桌面快捷方式失败：{res.stderr}")
        return 1
    print("[拾忆] 已在桌面创建「拾忆」快捷方式，双击即可直接打开使用！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
