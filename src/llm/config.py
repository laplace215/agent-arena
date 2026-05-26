from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal


BackendName = Literal["openai", "mixtral"]


@dataclass(frozen=True)
class BackendConfig:
    name: BackendName
    model: str
    api_key_env: str
    base_url_env: str
    input_price_per_million: float
    output_price_per_million: float

    @property
    def api_key(self) -> str | None:
        return os.getenv(self.api_key_env)

    @property
    def base_url(self) -> str | None:
        return os.getenv(self.base_url_env)

    def missing_env(self) -> list[str]:
        missing = []
        if not self.api_key:
            missing.append(self.api_key_env)
        if not self.base_url:
            missing.append(self.base_url_env)
        return missing


BACKEND_CONFIGS: dict[BackendName, BackendConfig] = {
    "openai": BackendConfig(
        name="openai",
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        api_key_env="OPENAI_API_KEY",
        base_url_env="OPENAI_BASE_URL",
        input_price_per_million=0.15,
        output_price_per_million=0.60,
    ),
    "mixtral": BackendConfig(
        name="mixtral",
        model=os.getenv("MIXTRAL_MODEL", "mixtral-8x7b"),
        api_key_env="MIXTRAL_API_KEY",
        base_url_env="MIXTRAL_BASE_URL",
        input_price_per_million=0.0,
        output_price_per_million=0.0,
    ),
}


def get_backend_config(name: BackendName) -> BackendConfig:
    try:
        return BACKEND_CONFIGS[name]
    except KeyError as exc:
        raise ValueError(f"Unknown backend: {name}") from exc
