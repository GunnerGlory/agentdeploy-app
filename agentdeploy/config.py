"""Settings, read from environment variables (see docs/configuration.md)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    data_dir: Path = Path("./data")
    runtime: str = "process"          # "process" or "docker"
    api_key: str = ""                  # empty = auth disabled (dev only)
    port: int = 8083
    base_port: int = 9000
    reconcile_interval: float = 5.0
    health_timeout: float = 2.0
    log_format: str = "json"           # "json" or "text"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "agentdeploy.db"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"


def load_settings(**overrides) -> Settings:
    """Build settings from AGENTDEPLOY_* env vars, with explicit overrides."""
    env = os.environ
    values = dict(
        data_dir=Path(env.get("AGENTDEPLOY_DATA_DIR", "./data")),
        runtime=env.get("AGENTDEPLOY_RUNTIME", "process"),
        api_key=env.get("AGENTDEPLOY_API_KEY", ""),
        port=int(env.get("AGENTDEPLOY_PORT", "8080")),
        base_port=int(env.get("AGENTDEPLOY_BASE_PORT", "9000")),
        reconcile_interval=float(env.get("AGENTDEPLOY_RECONCILE_INTERVAL", "5")),
        log_format=env.get("AGENTDEPLOY_LOG_FORMAT", "json"),
    )
    values.update({k: v for k, v in overrides.items() if v is not None})
    return Settings(**values)
