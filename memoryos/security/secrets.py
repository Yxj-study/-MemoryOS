from __future__ import annotations

import logging
import os

logger = logging.getLogger(__name__)

SERVICE_NAME = "MemoryOS_Shiyi"


class SecretStore:
    """
    Secure API key manager backed by the OS native credential vault
    (Windows Credential Manager via `keyring`), with environment variable read fallback.

    NEVER writes plaintext keys to JSON/YAML config, browser localStorage, backups, or logs.
    """

    @staticmethod
    def _account(provider_name: str) -> str:
        return f"provider:{provider_name.strip().lower()}"

    @classmethod
    def set_api_key(cls, provider_name: str, api_key: str) -> bool:
        clean = api_key.strip()
        if not clean:
            return cls.delete_api_key(provider_name)
        try:
            import keyring

            keyring.set_password(SERVICE_NAME, cls._account(provider_name), clean)
            return True
        except Exception as exc:
            logger.warning("系统凭据库写入失败，回退至当前进程环境变量: %s", exc)
            os.environ[f"MEMORYOS_KEY_{provider_name.upper()}"] = clean
            return True

    @classmethod
    def get_api_key(cls, provider_name: str, env_var: str | None = None) -> str:
        # 1. OS Keyring first
        try:
            import keyring

            val = keyring.get_password(SERVICE_NAME, cls._account(provider_name))
            if val and val.strip():
                return val.strip()
        except Exception:
            pass
        # 2. Process-scoped fallback env
        proc_val = os.environ.get(f"MEMORYOS_KEY_{provider_name.upper()}", "").strip()
        if proc_val:
            return proc_val
        # 3. Declared env var (.env)
        if env_var:
            return os.environ.get(env_var, "").strip()
        return ""

    @classmethod
    def delete_api_key(cls, provider_name: str) -> bool:
        os.environ.pop(f"MEMORYOS_KEY_{provider_name.upper()}", None)
        try:
            import keyring

            keyring.delete_password(SERVICE_NAME, cls._account(provider_name))
            return True
        except Exception:
            return False

    @classmethod
    def mask_key(cls, api_key: str) -> str:
        if not api_key:
            return ""
        if len(api_key) <= 8:
            return "•" * len(api_key)
        return f"{api_key[:4]}••••{api_key[-4:]}"
