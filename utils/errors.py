"""Ошибки приложения с понятным текстом для пользователя."""

from __future__ import annotations


class ReportError(Exception):
    """Базовая ошибка генератора отчётов."""

    def __init__(self, message: str, *, user_message: str | None = None) -> None:
        super().__init__(message)
        self.user_message = user_message or message


class ConfigError(ReportError):
    """Не хватает настроек или API-ключа."""


class InputError(ReportError):
    """Пустой или недоступный текст диалога."""


class AIServiceError(ReportError):
    """Ошибка обращения к модели или некорректный ответ."""


class ImageGenerationError(ReportError):
    """Не удалось сгенерировать иллюстрацию для отчёта."""


class PDFGenerationError(ReportError):
    """Не удалось собрать HTML или PDF."""
