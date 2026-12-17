from __future__ import annotations

import asyncio
import inspect
from pathlib import Path
import pytest

from memoryos.config import MemoryOSConfig
from memoryos.memory.service import MemoryService
from memoryos.providers.embedding import LocalHashEmbeddingProvider
from memoryos.providers.llm import MockLLMProvider


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "asyncio: run async test coroutine via asyncio.run")


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
    if inspect.iscoroutinefunction(pyfuncitem.obj):
        funcargs = pyfuncitem.funcargs
        testargs = {arg: funcargs[arg] for arg in pyfuncitem._fixtureinfo.argnames}
        asyncio.run(pyfuncitem.obj(**testargs))
        return True
    return None


@pytest.fixture
def make_service(tmp_path: Path):
    def _factory(
        subdir: str = "data",
        *,
        local_available: bool = True,
        dim: int = 256,
    ) -> tuple[MemoryService, MockLLMProvider, MockLLMProvider]:
        data_dir = tmp_path / subdir
        cfg = MemoryOSConfig(data_dir=data_dir)
        cfg.embedding.backend = "local-hash"
        cfg.embedding.hash_dim = dim

        local_mock = MockLLMProvider(name="ollama_local", model="qwen2.5:7b-mock", is_local=True, available=local_available)
        cloud_zhipu = MockLLMProvider(name="zhipu", model="glm-4-flash-mock", is_local=False, available=True)
        cloud_deepseek = MockLLMProvider(name="deepseek", model="deepseek-chat-mock", is_local=False, available=True)
        cloud_qwen = MockLLMProvider(name="qwen", model="qwen-plus-mock", is_local=False, available=True)

        svc = MemoryService(
            cfg,
            embedder=LocalHashEmbeddingProvider(model_name=f"local-hash-{dim}", dimension=dim),
            llm_providers={
                "ollama_local": local_mock,
                "zhipu": cloud_zhipu,
                "deepseek": cloud_deepseek,
                "qwen": cloud_qwen,
            },
        )
        return svc, local_mock, cloud_zhipu

    return _factory
