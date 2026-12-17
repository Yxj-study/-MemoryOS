"""Hardware capability detector and recommended run-mode advisor (Phase 3)."""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx


@dataclass
class HardwareProfile:
    os_name: str
    os_version: str
    arch: str
    cpu_cores: int
    ram_total_gb: float
    ram_available_gb: float
    gpu_name: str | None
    vram_total_gb: float
    disk_free_gb: float
    ollama_installed: bool
    ollama_running: bool
    ollama_models: list[str]
    recommended_mode: str  # "light" | "balanced" | "local_only"
    recommended_reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _detect_ram_gb() -> tuple[float, float]:
    try:
        import psutil

        vm = psutil.virtual_memory()
        return round(vm.total / (1024**3), 1), round(vm.available / (1024**3), 1)
    except Exception:
        return 0.0, 0.0


def _detect_gpu_vram_gb() -> tuple[str | None, float]:
    # Prefer lightweight nvidia-smi probe to avoid loading heavy torch DLLs on CPU-only PCs
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            stderr=subprocess.DEVNULL,
            timeout=2.5,
            text=True,
        ).strip()
        if out:
            first_line = out.splitlines()[0]
            parts = [p.strip() for p in first_line.split(",")]
            if len(parts) >= 2:
                return parts[0], round(float(parts[1]) / 1024.0, 1)
    except Exception:
        pass
    return None, 0.0


def _detect_ollama(base_url: str = "http://127.0.0.1:11434") -> tuple[bool, bool, list[str]]:
    installed = shutil.which("ollama") is not None
    running = False
    models: list[str] = []
    try:
        with httpx.Client(timeout=1.5, trust_env=False) as client:
            resp = client.get(f"{base_url.rstrip('/')}/api/tags")
            if resp.status_code == 200:
                running = True
                installed = True
                for item in resp.json().get("models", []):
                    name = str(item.get("name") or "").strip()
                    if name:
                        models.append(name)
    except Exception:
        pass
    return installed, running, models


def detect_hardware(data_dir: Path, ollama_url: str = "http://127.0.0.1:11434") -> HardwareProfile:
    ram_total, ram_avail = _detect_ram_gb()
    gpu_name, vram_gb = _detect_gpu_vram_gb()
    try:
        target = data_dir if data_dir.exists() else Path.home()
        usage = shutil.disk_usage(target)
        disk_free_gb = round(usage.free / (1024**3), 1)
    except Exception:
        disk_free_gb = 0.0

    ollama_installed, ollama_running, ollama_models = _detect_ollama(ollama_url)

    # Recommend one of 3 run modes honestly based on detected hardware
    if ollama_running and (vram_gb >= 6.0 or ram_total >= 16.0):
        recommended_mode = "local_only"
        recommended_reason = (
            f"检测到本机已运行 Ollama（{len(ollama_models)} 个模型）且具备 "
            f"{f'{vram_gb}GB 显存' if vram_gb >= 6.0 else f'{ram_total}GB 内存'}，支持完全本地模式。"
        )
    elif vram_gb >= 4.0 or ram_total >= 12.0:
        recommended_mode = "balanced"
        recommended_reason = (
            f"检测到 {ram_total}GB 内存"
            f"{f'与 {gpu_name} ({vram_gb}GB)' if gpu_name else '（无独立 NVIDIA 显卡）'}，"
            "推荐均衡模式：本地 Embedding 检索 + 按需选择云端或本地对话模型。"
        )
    else:
        recommended_mode = "light"
        recommended_reason = (
            "检测到轻量化硬件配置或无独立显卡，推荐轻量模式：低内存关键词/轻量向量检索 + 用户授权的云端对话模型。"
        )

    return HardwareProfile(
        os_name=platform.system(),
        os_version=platform.version(),
        arch=platform.machine(),
        cpu_cores=os.cpu_count() or 1,
        ram_total_gb=ram_total,
        ram_available_gb=ram_avail,
        gpu_name=gpu_name,
        vram_total_gb=vram_gb,
        disk_free_gb=disk_free_gb,
        ollama_installed=ollama_installed,
        ollama_running=ollama_running,
        ollama_models=ollama_models,
        recommended_mode=recommended_mode,
        recommended_reason=recommended_reason,
    )
