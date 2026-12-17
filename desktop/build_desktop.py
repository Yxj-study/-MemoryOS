from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from generate_icon import generate_shiyi_ico

ROOT = Path(__file__).resolve().parents[1]
RELEASE_VERSION = "0.1.0"
RELEASE_DIR = ROOT / "dist" / f"release_v{RELEASE_VERSION}_beta"

PORTABLE_README = """拾忆（MemoryOS）v0.1.0 Beta — 便携版使用说明
==============================================

1. 启动方式
   解压至任意目录（支持中文路径和空格路径），直接双击 MemoryOS.exe 即可使用，
   无需安装 Python、Node.js 或 Docker。

2. 个人数据保存位置
   - 默认保存在当前 Windows 账户独立目录：%LOCALAPPDATA%\\MemoryOS\\data\\
   - 这样升级软件或更换解压位置时，历史记忆不会丢失，且同一电脑的不同 Windows 账户彼此隔离。
   - 若你希望把数据完全放在便携版文件夹内（如 U 盘随身携带），可在启动前设置环境变量
     MEMORYOS_DATA_DIR 指向便携目录下的 data 文件夹。

3. 备份建议
   定期打开「数据管理 → 导出数字记忆包」，建议设置加密口令（AES-256-GCM），
   并将备份文件拷贝至移动硬盘或你信任的存储介质。

4. 签名状态说明
   当前公开测试版为开源个人构建，暂未购买商业代码签名证书。
   首次运行时 Windows SmartScreen 可能提示未知发布者，请先核对 SHA256SUMS.txt 后再运行。
"""

RELEASE_README = """拾忆（MemoryOS）v0.1.0 Beta — 公开测试版发布说明
================================================
产品标语：让记忆独立于模型，让经历跨越时间。

包含文件：
- MemoryOS-Setup-0.1.0.exe     Windows 安装向导（推荐普通用户，默认保留升级/卸载个人数据）
- MemoryOS-Portable-0.1.0.zip  Windows 便携版压缩包（解压双击 MemoryOS.exe 即用）
- SHA256SUMS.txt               所有发布文件的 SHA-256 完整性校验值
- LICENSE                      MIT 开源许可证
- THIRD_PARTY_NOTICES.txt      第三方开源组件声明
- CHANGELOG.md                 版本更新日志

核心特性：
- 本地优先：个人数据默认保存在本机 %LOCALAPPDATA%\\MemoryOS\\data\\，不上传开发者服务器；
- 自由选模型：无需开发者 API Key，支持本机 Ollama 及用户自配智谱 GLM / DeepSeek / 通义千问 / OpenAI / 自定义兼容接口，也可暂不配模型纯离线管理记忆；
- 独立初始化：首次打开即为空白个人空间，自由命名你的 AI 伙伴与头像风格；
- 隐私边界：私密记忆默认本机处理，绝不静默降级至云端。

代码签名说明：
- 当前公开测试版暂未包含商业代码签名证书。下载后请用 PowerShell 核对校验值：
  Get-FileHash .\\MemoryOS-Setup-0.1.0.exe -Algorithm SHA256
"""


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


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_portable_zip(app_dir: Path, zip_out: Path) -> None:
    if zip_out.exists():
        zip_out.unlink()
    with zipfile.ZipFile(zip_out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(app_dir.rglob("*")):
            if item.is_file():
                rel = Path("MemoryOS-Portable") / item.relative_to(app_dir)
                zf.write(item, str(rel))
        zf.writestr("MemoryOS-Portable/便携版使用说明.txt", PORTABLE_README)


def main() -> int:
    print("[0/6] 执行打包前白名单隐私与密钥安全扫描...")
    r_audit = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "release_privacy_audit.py"), "--root", str(ROOT)],
        cwd=str(ROOT),
    )
    if r_audit.returncode != 0:
        print("[中止] 隐私/密钥扫描未通过，已禁止继续打包！")
        return r_audit.returncode

    print("[1/6] 生成「拾忆」桌面图标...")
    generate_shiyi_ico(ROOT / "desktop" / "shiyi.ico")

    print("[2/6] 检查前端生产包 (frontend/dist)...")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        npm = shutil.which("npm.cmd") or shutil.which("npm")
        if not npm:
            print("[错误] 未找到 npm，无法构建前端。")
            return 1
        r_fe = subprocess.run([npm, "run", "build"], cwd=str(ROOT / "frontend"))
        if r_fe.returncode != 0:
            return r_fe.returncode

    print("[3/6] 使用 PyInstaller 封装独立 Windows 桌面程序 MemoryOS.exe...")
    r_pyi = subprocess.run(
        [sys.executable, "-m", "PyInstaller", str(ROOT / "desktop" / "MemoryOS.spec"), "--noconfirm"],
        cwd=str(ROOT),
    )
    if r_pyi.returncode != 0:
        print("[错误] PyInstaller 打包失败。")
        return r_pyi.returncode

    app_dir = ROOT / "dist" / "MemoryOS"
    exe_path = app_dir / "MemoryOS.exe"
    print(f"[完成] 独立桌面程序已生成: {exe_path}")

    print("[4/6] 使用 Inno Setup 6 编译 Windows 公开测试版安装程序...")
    iscc = _find_iscc()
    setup_exe = ROOT / "dist" / "installer" / f"MemoryOS-Setup-{RELEASE_VERSION}.exe"
    if not iscc:
        print("[警告] 未找到 Inno Setup (ISCC.exe)，跳过安装包编译。")
    else:
        r_iss = subprocess.run([str(iscc), str(ROOT / "desktop" / "installer.iss")], cwd=str(ROOT / "desktop"))
        if r_iss.returncode != 0:
            print("[错误] Inno Setup 编译失败。")
            return r_iss.returncode
        print(f"[完成] Windows 安装程序已生成: {setup_exe}")

    print("[5/6] 按白名单组装公开测试版发布目录与便携版 ZIP...")
    if RELEASE_DIR.exists():
        shutil.rmtree(RELEASE_DIR)
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)

    if setup_exe.is_file():
        shutil.copy2(setup_exe, RELEASE_DIR / setup_exe.name)

    portable_zip = RELEASE_DIR / f"MemoryOS-Portable-{RELEASE_VERSION}.zip"
    _build_portable_zip(app_dir, portable_zip)

    (RELEASE_DIR / "README.txt").write_text(RELEASE_README, encoding="utf-8")
    for doc_name in ("LICENSE", "THIRD_PARTY_NOTICES.txt", "CHANGELOG.md"):
        src = ROOT / doc_name
        if src.is_file():
            shutil.copy2(src, RELEASE_DIR / doc_name)

    checksum_lines: list[str] = []
    for artifact in sorted(RELEASE_DIR.iterdir()):
        if artifact.is_file() and artifact.name != "SHA256SUMS.txt":
            checksum_lines.append(f"{_sha256_file(artifact)}  {artifact.name}")
    (RELEASE_DIR / "SHA256SUMS.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    print(f"[完成] 公开测试版发布目录已生成: {RELEASE_DIR}")

    print("[6/6] 对最终发布目录执行二次隐私扫描...")
    r_post = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "release_privacy_audit.py"), "--scan-dir", str(RELEASE_DIR)],
        cwd=str(ROOT),
    )
    if r_post.returncode != 0:
        print("[中止] 发布目录二次扫描发现敏感内容！")
        return r_post.returncode

    print("[全部完成] 公开测试版构建与双次隐私审计均通过！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
