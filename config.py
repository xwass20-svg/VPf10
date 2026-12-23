"""Загрузка настроек из .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from utils.errors import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parent


def _env(*names: str, default: str | None = None) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value is not None and value.strip():
            return value.strip()
    return default


def _as_path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        return PROJECT_ROOT / path
    return path


@dataclass(frozen=True)
class Settings:
    api_key: str
    base_url: str
    text_model: str
    image_model: str
    image_provider: str
    genapi_native_url: str
    ai_timeout_seconds: float
    image_timeout_seconds: float
    ai_max_retries: int
    ai_temperature: float
    reports_dir: Path
    images_dir: Path
    templates_dir: Path
    log_level: str
    log_file: Path


def load_settings() -> Settings:
    """Читает .env и проверяет обязательные параметры."""
    load_dotenv(PROJECT_ROOT / ".env")

    api_key = _env(
        "PROXYAPI_API_KEY",
        "OPENAI_API_KEY",
        "PROXY_API_KEY",
        "GENAPI_API_KEY",
    )
    if not api_key:
        raise ConfigError(
            "API key is missing",
            user_message=(
                "Не задан API-ключ. Скопируйте .env.example в .env "
                "и укажите OPENAI_API_KEY или PROXYAPI_API_KEY."
            ),
        )

    base_url = (
        _env("OPENAI_BASE_URL", default="https://api.proxyapi.ru/v1")
        or "https://api.proxyapi.ru/v1"
    )
    image_provider = (_env("IMAGE_PROVIDER") or _detect_image_provider(base_url)).lower()
    reports_dir = _as_path(_env("REPORTS_DIR", default="reports") or "reports")

    default_text_model = (
        "gpt-4o-mini" if "gen-api.ru" in base_url else "openai/gpt-4.1-mini"
    )
    default_image_model = "flux" if image_provider == "genapi" else "openai/gpt-image-2.6-flare"

    return Settings(
        api_key=api_key,
        base_url=base_url,
        text_model=_env("OPENAI_MODEL", default=default_text_model) or default_text_model,
        image_model=_env("IMAGE_MODEL", default=default_image_model) or default_image_model,
        image_provider=image_provider,
        genapi_native_url=_env(
            "GENAPI_NATIVE_URL",
            default="https://api.gen-api.ru/api/v1",
        )
        or "https://api.gen-api.ru/api/v1",
        ai_timeout_seconds=float(_env("AI_TIMEOUT_SECONDS", default="60") or "60"),
        image_timeout_seconds=float(
            _env("IMAGE_TIMEOUT_SECONDS", default="120") or "120"
        ),
        ai_max_retries=int(_env("AI_MAX_RETRIES", default="2") or "2"),
        ai_temperature=float(_env("AI_TEMPERATURE", default="0.2") or "0.2"),
        reports_dir=reports_dir,
        images_dir=reports_dir / "images",
        templates_dir=PROJECT_ROOT / "templates",
        log_level=_env("LOG_LEVEL", default="INFO") or "INFO",
        log_file=_as_path(_env("LOG_FILE", default="logs/app.log") or "logs/app.log"),
    )


def _detect_image_provider(base_url: str) -> str:
    if "gen-api.ru" in base_url:
        return "genapi"
    return "openai"
