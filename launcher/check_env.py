from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]

REQUIRED_MODULES = [
    ("fastapi", "FastAPI Web 框架"),
    ("uvicorn", "ASGI 服务器"),
    ("pydantic", "数据校验模型"),
    ("faiss", "FAISS 向量检索引擎"),
    ("rank_bm25", "BM25 关键词检索"),
    ("cryptography", "AES-256-GCM 加密迁移"),
    ("typer", "CLI 命令行工具"),
    ("httpx", "异步 HTTP 客户端"),
    ("keyring", "系统安全密钥管理"),
    ("multipart", "文件上传解析"),
]


def main() -> int:
    print("========================================")
    print("  MemoryOS（拾忆）环境检查与自动修复工具")
    print("========================================")
    print(f"Python 版本: {sys.version.split()[0]} ({sys.executable})")

    missing = []
    for mod, desc in REQUIRED_MODULES:
        ok = importlib.util.find_spec(mod) is not None
        status = "通过" if ok else "缺失"
        print(f"  [{status}] {mod:15s} — {desc}")
        if not ok:
            missing.append(mod)

    # Ensure memoryos package is importable
    if importlib.util.find_spec("memoryos") is None:
        print("\n[修复] 正在以可编辑模式注册 memoryos 包...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--no-deps", "--no-build-isolation", "-e", str(ROOT_DIR)],
            check=False,
        )

    # Check data directory
    data_dir = ROOT_DIR / "data"
    for sub in ("ledger", "db", "indexes", "media", "backups", "logs"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    print(f"\n[通过] 数据目录结构完整: {data_dir}")

    # Check frontend dist
    dist_index = ROOT_DIR / "frontend" / "dist" / "index.html"
    if dist_index.is_file():
        print(f"[通过] 生产版前端已构建: {dist_index}")
    else:
        print("[提示] 尚未检测到 frontend/dist，可在 frontend 目录执行 npm run build 构建新版前端。")

    if missing:
        print(f"\n[注意] 检测到缺失依赖: {', '.join(missing)}")
        print("可执行: pip install -r requirements.txt")
        return 1

    print("\n[完成] 全部核心运行环境检查通过，双击「启动拾忆.bat」即可使用！")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
