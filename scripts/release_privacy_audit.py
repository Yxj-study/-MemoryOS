r"""
Whitelist Release Collector & Automated Privacy / Secret Audit Scanner (Phase 3).

Usage:
    python scripts/release_privacy_audit.py --root E:\MemoryOS
    python scripts/release_privacy_audit.py --root E:\MemoryOS --stage dist/staging_audit

Exits with code 0 ONLY if zero forbidden files, zero secrets, and zero personal developer
identifiers are present in the whitelisted public release scope. Otherwise prints every
offending file/line and exits with code 1 to abort packaging.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# Strict whitelist of directories/files allowed in public source/binary release scope
WHITELIST_ROOT_FILES = (
    "README.md",
    "README_CN.md",
    "LICENSE",
    "CHANGELOG.md",
    "ARCHITECTURE.md",
    "MEMORY_DESIGN.md",
    "MIGRATION.md",
    "SECURITY.md",
    "PRIVACY.md",
    "INSTALL.md",
    "FAQ.md",
    "CONTRIBUTING.md",
    "RELEASE.md",
    "THIRD_PARTY_NOTICES.txt",
    ".env.example",
    "pyproject.toml",
    "requirements.txt",
)

WHITELIST_DIRS = (
    "memoryos",
    "desktop",
    "frontend/src",
    "frontend/public",
)

FORBIDDEN_FILENAMES = {
    ".env",
    ".env.local",
    ".env.production",
    "settings.json",
    "identity.json",
    "conversations.json",
    "memoryos.db",
    "memoryos.sqlite",
    "memoryos.sqlite3",
}

FORBIDDEN_EXTENSIONS = {
    ".db",
    ".sqlite",
    ".sqlite3",
    ".jsonl",
    ".faiss",
    ".log",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}

FORBIDDEN_PATH_PARTS = {
    ".git",
    "data",
    "backups",
    "logs",
    "cache",
    "node_modules",
    "__pycache__",
    ".pytest_tmp",
    ".pytest_cache",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("OpenAI/DeepSeek-style API Key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
    ("Zhipu-style API Key", re.compile(r"\b[0-9a-f]{32}\.[A-Za-z0-9]{14,}\b")),
    ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

# Developer-specific personal terms that must NEVER leak into public app source or release bundle
PERSONAL_INFO_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Developer personal nickname", re.compile(r"杰少")),
    ("Developer local Windows user path", re.compile(r"C:\\\\?Users\\\\?Yxj", re.IGNORECASE)),
    ("Developer personal thesis path", re.compile(r"E:\\\\?大论文")),
    ("Developer personal advisor name", re.compile(r"曾老师")),
]

TEXT_EXTENSIONS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".json",
    ".webmanifest",
    ".css",
    ".html",
    ".md",
    ".txt",
    ".toml",
    ".yml",
    ".yaml",
    ".sql",
    ".iss",
    ".spec",
    ".bat",
    ".sh",
    ".example",
}


@dataclass
class AuditFinding:
    file: str
    line: int
    category: str
    detail: str


def collect_whitelisted_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for name in WHITELIST_ROOT_FILES:
        p = root / name
        if p.is_file():
            files.append(p)
    for rel_dir in WHITELIST_DIRS:
        d = root / rel_dir
        if not d.is_dir():
            continue
        for item in sorted(d.rglob("*")):
            if not item.is_file():
                continue
            rel_parts = set(item.relative_to(root).parts)
            if rel_parts & FORBIDDEN_PATH_PARTS:
                continue
            files.append(item)
    return files


def audit_paths(root: Path, paths: list[Path]) -> list[AuditFinding]:
    findings: list[AuditFinding] = []
    for path in paths:
        rel = str(path.relative_to(root)).replace("\\", "/")
        fname = path.name.lower()
        ext = path.suffix.lower()

        if fname in FORBIDDEN_FILENAMES:
            findings.append(AuditFinding(rel, 0, "FORBIDDEN_FILE", f"禁止打包的敏感/数据文件: {path.name}"))
            continue
        if ext in FORBIDDEN_EXTENSIONS:
            findings.append(AuditFinding(rel, 0, "FORBIDDEN_EXTENSION", f"禁止打包的数据库/账本/日志后缀: {ext}"))
            continue
        if set(path.relative_to(root).parts) & FORBIDDEN_PATH_PARTS:
            findings.append(AuditFinding(rel, 0, "FORBIDDEN_DIR", "命中禁止打包目录"))
            continue

        if ext not in TEXT_EXTENSIONS and path.name != ".env.example":
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception as exc:
            findings.append(AuditFinding(rel, 0, "READ_ERROR", str(exc)))
            continue

        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pat in SECRET_PATTERNS:
                if pat.search(line):
                    findings.append(AuditFinding(rel, lineno, "SECRET_LEAK", f"疑似密钥泄漏 ({label})"))
            for label, pat in PERSONAL_INFO_PATTERNS:
                if pat.search(line):
                    findings.append(AuditFinding(rel, lineno, "PERSONAL_DATA", f"发现开发者私人信息 ({label})"))

    return findings


def audit_directory_tree(target_dir: Path) -> list[AuditFinding]:
    """Scan an arbitrary release/staging directory completely (every file inside)."""
    all_files = [p for p in sorted(target_dir.rglob("*")) if p.is_file()]
    return audit_paths(target_dir, all_files)


def main() -> int:
    parser = argparse.ArgumentParser(description="MemoryOS Release Privacy & Secret Audit Scanner")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--scan-dir", type=Path, default=None, help="Optional staging/release directory to scan completely")
    args = parser.parse_args()

    if args.scan_dir is not None:
        findings = audit_directory_tree(args.scan_dir.resolve())
        scanned_count = sum(1 for p in args.scan_dir.rglob("*") if p.is_file())
    else:
        files = collect_whitelisted_files(args.root.resolve())
        findings = audit_paths(args.root.resolve(), files)
        scanned_count = len(files)

    print(f"[PrivacyAudit] Scanned {scanned_count} whitelisted release files.")
    if findings:
        print(f"[PrivacyAudit] FAILED: {len(findings)} issue(s) found! Aborting release build:")
        for f in findings:
            loc = f"{f.file}:{f.line}" if f.line else f.file
            print(f"  - [{f.category}] {loc} -> {f.detail}")
        return 1

    print("[PrivacyAudit] PASSED: Zero secrets, zero forbidden data files, zero developer personal info.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
