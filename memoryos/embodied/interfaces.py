from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class SensorFrame:
    sensor_id: str
    modality: str  # audio | image | imu | lidar | touch | temperature
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    payload: dict[str, Any] = field(default_factory=dict)


class ASRProvider(ABC):
    """Reserved interface for local/cloud speech-to-text (Whisper, SenseVoice, etc.)."""

    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, *, language: str = "zh") -> str:
        ...


class TTSProvider(ABC):
    """Reserved interface for voice synthesis (Edge-TTS, CosyVoice, GPT-SoVITS, etc.)."""

    @abstractmethod
    async def synthesize(self, text: str, *, voice_profile: str = "default") -> bytes:
        ...


class VisionProvider(ABC):
    """Reserved interface for multimodal visual understanding (Qwen-VL, LLaVA, etc.)."""

    @abstractmethod
    async def describe_image(self, image_bytes: bytes, *, prompt: str = "请客观描述画面内容") -> str:
        ...


class CameraSource(ABC):
    """Reserved interface for USB / RTSP / robot onboard camera capture."""

    @abstractmethod
    async def capture_frame(self) -> SensorFrame:
        ...


class RobotSensorBus(ABC):
    """Reserved interface for unified robot telemetry ingestion."""

    @abstractmethod
    async def read_sensors(self) -> list[SensorFrame]:
        ...


class ROS2Bridge(ABC):
    """Reserved interface for ROS2 topic/service/action communication."""

    @abstractmethod
    async def publish_topic(self, topic: str, msg_type: str, payload: dict[str, Any]) -> None:
        ...

    @abstractmethod
    async def call_service(self, service_name: str, request: dict[str, Any]) -> dict[str, Any]:
        ...


class ESP32Bridge(ABC):
    """Reserved interface for lightweight ESP32 companion hardware (UART / MQTT / WebSocket)."""

    @abstractmethod
    async def send_command(self, device_id: str, command: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        ...


class MCPToolAdapter(ABC):
    """Reserved interface for Model Context Protocol (MCP) tool invocation."""

    @abstractmethod
    async def list_tools(self) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    async def invoke_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        ...
