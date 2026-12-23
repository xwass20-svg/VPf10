"""Генерация иллюстрации для отчёта через Images API."""

from __future__ import annotations

import base64
import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from openai import OpenAI

from config import Settings
from utils.errors import ImageGenerationError

logger = logging.getLogger(__name__)


def build_image_prompt(report: dict) -> str:
    """Собирает промпт для картинки по теме и настроению диалога."""
    return (
        "Professional corporate report cover illustration, photorealistic, "
        "soft natural light, clean composition, no people faces close-up. "
        "Absolutely no text, letters, numbers, logos, captions, labels, "
        "watermarks, banners, or typography anywhere in the image. "
        f"Topic: {report['topic']}. "
        f"Client request: {report['main_request']}. "
        f"Client mood: {report['mood']}. "
        f"Urgency: {report['urgency']}."
    )


def generate_report_image(report: dict, settings: Settings) -> Path:
    """Генерирует изображение и сохраняет его в reports/images/."""
    prompt = build_image_prompt(report)
    logger.info(
        "Генерация изображения: provider=%s model=%s",
        settings.image_provider,
        settings.image_model,
    )

    settings.images_dir.mkdir(parents=True, exist_ok=True)
    last_error: Exception | None = None
    attempts = settings.ai_max_retries + 1

    for attempt in range(1, attempts + 1):
        try:
            if settings.image_provider == "genapi":
                image_bytes, suffix = _generate_with_genapi(prompt, settings)
            else:
                image_bytes, suffix = _generate_with_openai(prompt, settings)

            stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
            image_path = settings.images_dir / f"cover_{stamp}{suffix}"
            image_path.write_bytes(image_bytes)
            logger.info("Изображение сохранено: %s", image_path)
            return image_path
        except ImageGenerationError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Ошибка генерации изображения attempt=%s/%s error=%s",
                attempt,
                attempts,
                exc,
            )
            if attempt < attempts and _is_retryable(exc):
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            break

    raise ImageGenerationError(
        f"Не удалось сгенерировать изображение: {last_error}",
        user_message="Не получилось сгенерировать иллюстрацию для отчёта.",
    ) from last_error


def _generate_with_openai(prompt: str, settings: Settings) -> tuple[bytes, str]:
    client = OpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=settings.image_timeout_seconds,
        max_retries=0,
    )
    result = client.images.generate(
        model=settings.image_model,
        prompt=prompt,
        size="1024x1024",
    )
    return _extract_openai_image_bytes(result), ".png"


def _generate_with_genapi(prompt: str, settings: Settings) -> tuple[bytes, str]:
    payload = {
        "prompt": prompt,
        "is_sync": True,
        "width": 2048,
        "height": 2048,
        "num_images": 1,
        "translate_input": False,
    }
    url = f"{settings.genapi_native_url.rstrip('/')}/networks/{settings.image_model}"
    response = _http_json(
        url,
        settings,
        method="POST",
        payload=payload,
        timeout=settings.image_timeout_seconds,
    )

    image_ref = _extract_genapi_image_ref(response)
    if image_ref.startswith("http://") or image_ref.startswith("https://"):
        image_bytes = _download_bytes(image_ref, settings.image_timeout_seconds)
        suffix = Path(urlparse(image_ref).path).suffix.lower() or ".jpg"
        if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
            suffix = ".jpg"
        return image_bytes, suffix

    request_id = response.get("request_id") or response.get("id")
    if request_id:
        image_ref = _poll_genapi_result(int(request_id), settings)
        image_bytes = _download_bytes(image_ref, settings.image_timeout_seconds)
        suffix = Path(urlparse(image_ref).path).suffix.lower() or ".jpg"
        return image_bytes, suffix

    raise ImageGenerationError(
        f"Unexpected GenAPI response: {response}",
        user_message="Сервис изображений вернул неожиданный ответ.",
    )


def _extract_genapi_image_ref(response: dict) -> str:
    for key in ("images", "result"):
        values = response.get(key) or []
        if isinstance(values, list) and values:
            first = str(values[0]).strip()
            if first.startswith("http"):
                return first
            if first:
                raise ImageGenerationError(
                    first,
                    user_message=f"Не удалось сгенерировать изображение: {first}",
                )
    return ""


def _poll_genapi_result(request_id: int, settings: Settings) -> str:
    url = f"{settings.genapi_native_url.rstrip('/')}/request/get/{request_id}"
    deadline = time.time() + settings.image_timeout_seconds
    while time.time() < deadline:
        payload = _http_json(url, settings, method="GET", timeout=30)
        status = str(payload.get("status", "")).lower()
        if status == "success":
            image_ref = _extract_genapi_image_ref(payload)
            if image_ref:
                return image_ref
            raise ImageGenerationError(
                "GenAPI success without image",
                user_message="Сервис изображений завершил работу без файла.",
            )
        if status == "error":
            raise ImageGenerationError(
                f"GenAPI error: {payload}",
                user_message="Сервис изображений вернул ошибку генерации.",
            )
        time.sleep(2)

    raise ImageGenerationError(
        "GenAPI polling timeout",
        user_message="Генерация изображения заняла слишком много времени.",
    )


def _http_json(
    url: str,
    settings: Settings,
    *,
    method: str,
    payload: dict | None = None,
    timeout: float,
) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {settings.api_key}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise ImageGenerationError(
            f"HTTP {exc.code}: {details}",
            user_message="Сервис изображений отклонил запрос.",
        ) from exc
    except urllib.error.URLError as exc:
        raise ImageGenerationError(
            f"Network error: {exc}",
            user_message="Не удалось связаться с сервисом генерации изображений.",
        ) from exc

    try:
        parsed = json.loads(body)
    except json.JSONDecodeError as exc:
        raise ImageGenerationError(
            "Invalid JSON from image API",
            user_message="Сервис изображений вернул некорректный ответ.",
        ) from exc

    if not isinstance(parsed, dict):
        raise ImageGenerationError(
            "Image API JSON is not an object",
            user_message="Сервис изображений вернул неожиданный ответ.",
        )
    return parsed


def _download_bytes(url: str, timeout: float) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            data = response.read()
    except Exception as exc:
        raise ImageGenerationError(
            f"Cannot download image: {exc}",
            user_message="Не удалось скачать сгенерированное изображение.",
        ) from exc
    if not data:
        raise ImageGenerationError(
            "Downloaded image is empty",
            user_message="Скачанное изображение оказалось пустым.",
        )
    return data


def _extract_openai_image_bytes(result: object) -> bytes:
    data = getattr(result, "data", None) or []
    if not data:
        raise ImageGenerationError(
            "Empty image response",
            user_message="Модель не вернула изображение.",
        )

    item = data[0]
    b64_json = getattr(item, "b64_json", None)
    if b64_json:
        return base64.b64decode(b64_json)

    url = getattr(item, "url", None)
    if url:
        return _download_bytes(url, timeout=60)

    raise ImageGenerationError(
        "Image payload is empty",
        user_message="Модель вернула пустое изображение.",
    )


def _is_retryable(exc: Exception) -> bool:
    message = str(exc).lower()
    retry_markers = ("timeout", "temporar", "unavailable", "429", "500", "502", "503", "504")
    return any(marker in message for marker in retry_markers)
