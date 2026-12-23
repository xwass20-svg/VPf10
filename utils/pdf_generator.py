"""Подстановка данных в HTML-шаблон и генерация PDF через WeasyPrint."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, TemplateNotFound, select_autoescape
from weasyprint import HTML

from config import Settings
from utils.errors import PDFGenerationError

logger = logging.getLogger(__name__)

TEMPLATE_NAME = "report_template.html"


def render_report_html(
    report: dict,
    settings: Settings,
    image_path: Path | None = None,
) -> str:
    """Подставляет данные отчёта в HTML-шаблон."""
    logger.info("Рендер HTML-шаблона отчёта")
    try:
        env = Environment(
            loader=FileSystemLoader(str(settings.templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )
        template = env.get_template(TEMPLATE_NAME)
    except TemplateNotFound as exc:
        raise PDFGenerationError(
            f"Template not found: {TEMPLATE_NAME}",
            user_message="Не найден HTML-шаблон отчёта templates/report_template.html.",
        ) from exc

    image_uri = image_path.resolve().as_uri() if image_path else None
    html = template.render(
        client_name=report["client_name"],
        topic=report["topic"],
        main_request=report["main_request"],
        mood=report["mood"],
        urgency=report["urgency"],
        special_requirements=report["special_requirements"],
        special_requirements_list=report.get("special_requirements_list")
        or [report["special_requirements"]],
        next_steps=report["next_steps"],
        next_steps_list=report.get("next_steps_list") or [report["next_steps"]],
        generated_at=datetime.now().strftime("%d.%m.%Y %H:%M"),
        image_uri=image_uri,
    )
    return html


def generate_pdf(
    report: dict,
    settings: Settings,
    image_path: Path | None = None,
) -> Path:
    """Создаёт PDF в папке reports/ и возвращает путь к файлу."""
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    html = render_report_html(report, settings, image_path=image_path)

    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    pdf_path = settings.reports_dir / f"report_{stamp}.pdf"
    logger.info("Конвертация HTML в PDF: %s", pdf_path)

    try:
        HTML(string=html, base_url=str(settings.templates_dir)).write_pdf(str(pdf_path))
    except Exception as exc:
        logger.exception("Ошибка WeasyPrint")
        raise PDFGenerationError(
            f"WeasyPrint failed: {exc}",
            user_message="Не удалось сформировать PDF-отчёт.",
        ) from exc

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        raise PDFGenerationError(
            "PDF file is empty",
            user_message="PDF-файл не был создан или получился пустым.",
        )

    logger.info("PDF сохранён: %s size=%s", pdf_path, pdf_path.stat().st_size)
    return pdf_path
