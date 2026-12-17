from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path

import typer

from memoryos.config import load_config
from memoryos.domain.enums import PrivacyLevel
from memoryos.importers.chatgpt import ChatGPTImporter
from memoryos.importers.documents import DocumentImporter
from memoryos.memory.service import MemoryService
from memoryos.migration.manager import MigrationManager
from memoryos.storage.ledger import CanonicalLedger

app = typer.Typer(
    name="memoryos",
    help="MemoryOS（拾忆）— 面向数十年的个人长期记忆操作系统 CLI",
    no_args_is_help=True,
)


def _echo_json(data: object) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2, default=str))


@app.command("status")
def cmd_status(
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
    config: Path | None = typer.Option(None, "--config", help="配置文件路径"),
) -> None:
    """查看 MemoryOS 运行与记忆统计状态。"""
    cfg = load_config(config, data_dir=data_dir)
    svc = MemoryService(cfg)
    _echo_json(svc.get_stats())


@app.command("backup")
def cmd_backup(
    output: Path = typer.Option(..., "--output", "-o", help="输出备份文件路径 (.zip 或 .mosenc)"),
    data_dir: Path | None = typer.Option(None, "--data-dir", help="源数据目录"),
    incremental_since: str | None = typer.Option(None, "--since", help="增量备份起始 ISO 时间戳"),
    passphrase: str | None = typer.Option(None, "--passphrase", help="AES-256-GCM 加密口令"),
) -> None:
    """创建完整或增量数字记忆备份包（绝不包含明文 API 密钥）。"""
    cfg = load_config(data_dir=data_dir)
    mgr = MigrationManager(cfg.data_dir, schema_version=cfg.schema_version)
    since_dt = datetime.fromisoformat(incremental_since) if incremental_since else None
    res = mgr.create_backup(
        output,
        incremental_since=since_dt,
        passphrase=passphrase,
        config_snapshot=cfg.model_dump(mode="json"),
    )
    _echo_json(res)


@app.command("export")
def cmd_export(
    output: Path = typer.Option(..., "--output", "-o", help="一键导出数字记忆包路径"),
    data_dir: Path | None = typer.Option(None, "--data-dir", help="源数据目录"),
    encrypt: bool = typer.Option(False, "--encrypt", help="是否启用 AES-256-GCM 加密"),
    passphrase: str | None = typer.Option(None, "--passphrase", help="加密口令"),
) -> None:
    """一键导出完整数字记忆包（含原始对话、记忆、关系、人格档案、快照、校验清单与恢复指南）。"""
    if encrypt and not passphrase:
        raise typer.BadParameter("启用 --encrypt 时必须提供 --passphrase")
    cfg = load_config(data_dir=data_dir)
    mgr = MigrationManager(cfg.data_dir, schema_version=cfg.schema_version)
    res = mgr.create_backup(
        output,
        passphrase=passphrase if (encrypt or passphrase) else None,
        config_snapshot=cfg.model_dump(mode="json"),
    )
    _echo_json(res)


@app.command("restore")
def cmd_restore(
    archive: Path = typer.Option(..., "--archive", "-a", help="待恢复的备份/导出包路径"),
    target_dir: Path = typer.Option(..., "--target-dir", "-t", help="目标数据目录（可为全新空白目录）"),
    passphrase: str | None = typer.Option(None, "--passphrase", help="解密口令（若加密）"),
    embedding_backend: str = typer.Option("local-hash", "--embedding-backend", help="重建索引所用 Embedding (bge-m3|local-hash)"),
) -> None:
    """在目标目录校验并恢复记忆包，自动重建 SQLite 与 FAISS 索引，失败时自动回滚。"""
    cfg = load_config(data_dir=target_dir)
    cfg.embedding.backend = embedding_backend
    mgr = MigrationManager(target_dir, schema_version=cfg.schema_version)
    res = mgr.restore_backup(archive, passphrase=passphrase, config=cfg)
    _echo_json(res)


@app.command("import")
def cmd_import(
    source: Path = typer.Option(..., "--source", "-s", help="导入文件路径"),
    source_type: str = typer.Option("chatgpt", "--type", help="chatgpt | document"),
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
    privacy: PrivacyLevel = typer.Option(PrivacyLevel.PRIVATE, "--privacy", help="隐私级别"),
    dry_run: bool = typer.Option(False, "--dry-run", help="仅预览不写入"),
    extract_memories: bool = typer.Option(True, "--extract/--no-extract", help="是否自动提取结构化记忆"),
    embedding_backend: str = typer.Option("local-hash", "--embedding-backend", help="bge-m3 | local-hash"),
) -> None:
    """导入 ChatGPT 导出记录或 Markdown/TXT/JSON/Word/PDF 文档。"""
    cfg = load_config(data_dir=data_dir)
    cfg.embedding.backend = embedding_backend
    svc = MemoryService(cfg)
    if source_type.lower() == "chatgpt":
        rep = asyncio.run(
            ChatGPTImporter(svc).import_file(
                source, privacy_level=privacy, extract_memories=extract_memories, dry_run=dry_run
            )
        )
    else:
        rep = asyncio.run(
            DocumentImporter(svc).import_file(
                source, privacy_level=privacy, extract_memories=extract_memories, dry_run=dry_run
            )
        )
    _echo_json(rep.__dict__)


@app.command("migrate")
def cmd_migrate(
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
) -> None:
    """执行数据库 schema 版本升级并刷新完整性校验清单。"""
    cfg = load_config(data_dir=data_dir)
    mgr = MigrationManager(cfg.data_dir, schema_version=cfg.schema_version)
    _echo_json(mgr.migrate_database())


@app.command("verify")
def cmd_verify(
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
) -> None:
    """校验全部账本与媒体文件的 SHA-256 完整性及派生存储状态。"""
    cfg = load_config(data_dir=data_dir)
    mgr = MigrationManager(cfg.data_dir, schema_version=cfg.schema_version)
    res = mgr.verify()
    _echo_json(res)
    if not res["manifest_ok"]:
        raise typer.Exit(code=1)


@app.command("rebuild-index")
def cmd_rebuild_index(
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
    embedding_backend: str = typer.Option("local-hash", "--embedding-backend", help="bge-m3 | local-hash"),
    hash_dim: int = typer.Option(256, "--hash-dim", help="local-hash 向量维度"),
) -> None:
    """从开放 JSONL 账本完全重建 SQLite 与 FAISS 影子索引（支持更换 Embedding 模型与维度）。"""
    cfg = load_config(data_dir=data_dir)
    cfg.embedding.backend = embedding_backend
    cfg.embedding.hash_dim = hash_dim
    mgr = MigrationManager(cfg.data_dir, schema_version=cfg.schema_version)
    _echo_json(mgr.rebuild_all_derived(config=cfg))


@app.command("compact")
def cmd_compact(
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
) -> None:
    """压缩开放 JSONL 账本，物理清除已标记永久删除（Tombstone）的记录。"""
    cfg = load_config(data_dir=data_dir)
    ledger = CanonicalLedger(cfg.data_dir, schema_version=cfg.schema_version)
    _echo_json(ledger.compact())


@app.command("serve")
def cmd_serve(
    host: str = typer.Option("127.0.0.1", "--host", help="监听地址"),
    port: int = typer.Option(8000, "--port", help="监听端口"),
    data_dir: Path | None = typer.Option(None, "--data-dir", help="数据目录"),
    config: Path | None = typer.Option(None, "--config", help="配置文件路径"),
    embedding_backend: str = typer.Option("local-hash", "--embedding-backend", help="bge-m3 | local-hash"),
) -> None:
    """启动 MemoryOS FastAPI 服务与个人记忆空间 Web 界面。"""
    import uvicorn

    from memoryos.api.app import create_app

    cfg = load_config(config, data_dir=data_dir)
    cfg.embedding.backend = embedding_backend
    fastapi_app = create_app(config=cfg)
    uvicorn.run(fastapi_app, host=host, port=port)


if __name__ == "__main__":
    app()
