"""AI Client Report Generator: диалог → JSON → HTML → PDF."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from config import PROJECT_ROOT, load_settings
from utils.ai_processor import process_dialog_with_ai
from utils.errors import ReportError
from utils.image_generator import generate_report_image
from utils.logging_setup import setup_logging
from utils.pdf_generator import generate_pdf

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Сформировать PDF-отчёт по транскрибации диалога с клиентом.",
    )
    parser.add_argument(
        "-f",
        "--file",
        type=Path,
        help="Путь к текстовому файлу с транскрибацией диалога.",
    )
    parser.add_argument(
        "-t",
        "--text",
        help="Текст диалога, если файл не используется.",
    )
    parser.add_argument(
        "--skip-image",
        action="store_true",
        help="Собрать PDF без генерации иллюстрации.",
    )
    return parser.parse_args()


def read_dialog(args: argparse.Namespace) -> str:
    """Читает диалог из файла, аргумента или ручного ввода."""
    if args.text:
        logger.info("Диалог получен из аргумента --text")
        return args.text

    if args.file:
        return _read_dialog_file(args.file)

    print("AI Client Report Generator")
    print("1 — указать путь к текстовому файлу")
    print("2 — ввести диалог вручную")
    choice = input("Выберите способ ввода [1/2]: ").strip() or "1"

    if choice == "2":
        print("Вставьте транскрибацию. Пустая строка завершает ввод.")
        lines: list[str] = []
        while True:
            try:
                line = input()
            except EOFError:
                break
            if line == "":
                break
            lines.append(line)
        logger.info("Диалог введён вручную")
        return "\n".join(lines)

    raw_path = input("Путь к файлу диалога: ").strip().strip('"')
    if not raw_path:
        raw_path = str(PROJECT_ROOT / "examples" / "sample_dialog.txt")
        print(f"Используется пример: {raw_path}")
    return _read_dialog_file(Path(raw_path))


def _read_dialog_file(path: Path) -> str:
    file_path = path if path.is_absolute() else (Path.cwd() / path)
    logger.info("Чтение транскрибации из файла: %s", file_path)
    if not file_path.exists():
        raise ReportError(
            f"File not found: {file_path}",
            user_message=f"Файл не найден: {file_path}",
        )
    if not file_path.is_file():
        raise ReportError(
            f"Not a file: {file_path}",
            user_message=f"Указанный путь не является файлом: {file_path}",
        )
    try:
        return file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return file_path.read_text(encoding="cp1251")
    except OSError as exc:
        raise ReportError(
            f"Cannot read file: {exc}",
            user_message=f"Не удалось прочитать файл: {file_path}",
        ) from exc


def main() -> int:
    args = parse_args()

    try:
        settings = load_settings()
    except ReportError as exc:
        print(exc.user_message, file=sys.stderr)
        return 1

    setup_logging(settings.log_level, settings.log_file)
    logger.info("Запуск AI Client Report Generator")

    try:
        dialog = read_dialog(args)
        report = process_dialog_with_ai(dialog, settings)
        logger.info("Структурированный JSON:\n%s", json.dumps(report, ensure_ascii=False, indent=2))

        image_path = None
        if args.skip_image:
            logger.info("Генерация изображения пропущена по флагу --skip-image")
        else:
            image_path = generate_report_image(report, settings)

        pdf_path = generate_pdf(report, settings, image_path=image_path)
        relative = pdf_path.relative_to(PROJECT_ROOT) if pdf_path.is_relative_to(PROJECT_ROOT) else pdf_path
        logger.info("Отчёт успешно создан: %s", relative)
        print(f"Отчёт успешно создан: {relative.as_posix()}")
        return 0
    except ReportError as exc:
        logger.error("%s", exc)
        print(exc.user_message, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        logger.warning("Работа прервана пользователем")
        print("Работа прервана.", file=sys.stderr)
        return 130
    except Exception as exc:
        logger.exception("Непредвиденная ошибка")
        print(f"Непредвиденная ошибка: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
