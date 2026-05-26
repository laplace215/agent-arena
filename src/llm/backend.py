from __future__ import annotations

from .config import BackendName, get_backend_config


def build_llm(
    backend: BackendName,
    *,
    temperature: float = 0.0,
    max_tokens: int | None = None,
) -> ChatOpenAI:
    config = get_backend_config(backend)
    missing = config.missing_env()
    if missing:
        missing_list = ", ".join(missing)
        raise RuntimeError(f"Missing environment variables for {backend}: {missing_list}")

    try:
        from langchain_openai import ChatOpenAI
    except ImportError as exc:
        raise RuntimeError(
            "langchain-openai is not installed. Run `pip install -r requirements.txt` first."
        ) from exc

    kwargs = {
        "model": config.model,
        "api_key": config.api_key,
        "base_url": config.base_url,
        "temperature": temperature,
    }
    if max_tokens is not None:
        kwargs["max_tokens"] = max_tokens
    return ChatOpenAI(**kwargs)
