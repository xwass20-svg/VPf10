"""Анализ транскрибации диалога и получение структурированного JSON."""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any

from openai import OpenAI

from config import Settings
from utils.errors import AIServiceError, InputError

logger = logging.getLogger(__name__)

REQUIRED_FIELDS = (
    "client_name",
    "topic",
    "main_request",
    "mood",
    "urgency",
    "special_requirements",
    "next_steps",
)

SYSTEM_PROMPT = """
Ты аналитик клиентских диалогов. По транскрибации разговора верни только JSON-объект
без markdown и пояснений. Поля:
- client_name: имя клиента, если его нет — "Не указано"
- topic: краткая тема разговора
- main_request: главный запрос или потребность клиента
- mood: настроение клиента одним-двумя словами, например "спокойный", "заинтересованный", "раздражённый"
- urgency: срочность запроса, например "высокая", "средняя", "низкая", при возможности с кратким пояснением
- special_requirements: особые требования клиента строкой или списком строк; если их нет — "Не указаны"
- next_steps: следующие шаги строкой или списком строк

Пиши значения на русском языке. Не выдумывай факты, которых нет в диалоге.
""".strip()


def process_dialog_with_ai(text: str, settings: Settings) -> dict[str, Any]:
    """Передаёт транскрибацию в модель и возвращает проверенный JSON."""
    dialog = _validate_dialog(text)
    logger.info("Отправка диалога в ИИ: model=%s chars=%s", settings.text_model, len(dialog))

    client = OpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=settings.ai_timeout_seconds,
        max_retries=0,
    )

    last_error: Exception | None = None
    attempts = settings.ai_max_retries + 1
    for attempt in range(1, attempts + 1):
        try:
            response = client.chat.completions.create(
                model=settings.text_model,
                temperature=settings.ai_temperature,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"Транскрибация диалога:\n\n{dialog}",
                    },
                ],
            )
            raw_text = _extract_content(response)
            data = _parse_json(raw_text)
            normalized = _normalize_report(data)
            logger.info(
                "ИИ вернул структурированный JSON: client=%s topic=%s",
                normalized["client_name"],
                normalized["topic"],
            )
            return normalized
        except (AIServiceError, InputError):
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(
                "Ошибка запроса к ИИ attempt=%s/%s error=%s",
                attempt,
                attempts,
                exc,
            )
            if attempt < attempts and _is_retryable(exc):
                time.sleep(min(2 ** (attempt - 1), 4))
                continue
            break

    raise AIServiceError(
        f"Не удалось обработать диалог: {last_error}",
        user_message="Не получилось получить ответ от ИИ. Проверьте ключ, сеть и повторите попытку.",
    ) from last_error


def _validate_dialog(text: str) -> str:
    dialog = (text or "").strip()
    if not dialog:
        raise InputError(
            "Empty dialog",
            user_message="Текст диалога пустой. Передайте файл или введите транскрибацию.",
        )
    if len(dialog) < 20:
        raise InputError(
            "Dialog too short",
            user_message="Текст диалога слишком короткий для отчёта.",
        )
    return dialog


def _extract_content(response: Any) -> str:
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, KeyError) as exc:
        raise AIServiceError(
            "Empty AI response",
            user_message="Модель вернула пустой ответ.",
        ) from exc

    if not isinstance(content, str) or not content.strip():
        raise AIServiceError(
            "Empty AI content",
            user_message="Модель вернула пустой ответ.",
        )
    return content.strip()


def _parse_json(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.error("Модель вернула невалидный JSON: %s", raw_text[:500])
        raise AIServiceError(
            "Invalid JSON from model",
            user_message="ИИ вернул ответ не в формате JSON.",
        ) from exc

    if not isinstance(data, dict):
        raise AIServiceError(
            "JSON is not an object",
            user_message="ИИ вернул JSON неожиданной структуры.",
        )
    return data


def _normalize_report(data: dict[str, Any]) -> dict[str, Any]:
    missing = [field for field in REQUIRED_FIELDS if field not in data]
    if missing:
        raise AIServiceError(
            f"Missing fields: {missing}",
            user_message=f"В ответе ИИ нет обязательных полей: {', '.join(missing)}.",
        )

    next_steps_text, next_steps_list = _normalize_list_field(
        data["next_steps"],
        empty_text="Не указаны",
    )
    requirements_text, requirements_list = _normalize_list_field(
        data["special_requirements"],
        empty_text="Не указаны",
    )

    report = {
        "client_name": str(data["client_name"]).strip() or "Не указано",
        "topic": str(data["topic"]).strip() or "Не указана",
        "main_request": str(data["main_request"]).strip() or "Не указан",
        "mood": str(data["mood"]).strip() or "Не определено",
        "urgency": str(data["urgency"]).strip() or "Не определена",
        "special_requirements": requirements_text,
        "special_requirements_list": requirements_list,
        "next_steps": next_steps_text,
        "next_steps_list": next_steps_list,
    }
    return report


def _normalize_list_field(value: Any, *, empty_text: str) -> tuple[str, list[str]]:
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
        text = "; ".join(items) if items else empty_text
        return text, items or [empty_text]
    text = str(value).strip() or empty_text
    return text, [text]


def _is_retryable(exc: Exception) -> bool:
    message = str(exc).lower()
    retry_markers = ("timeout", "temporar", "unavailable", "429", "500", "502", "503", "504")
    return any(marker in message for marker in retry_markers)
