# Генератор клиентских отчётов с ИИ

Проект автоматически собирает PDF-отчёт по транскрибации диалога с клиентом: текст уходит в ИИ, модель возвращает структурированный JSON, данные подставляются в HTML-шаблон, WeasyPrint сохраняет PDF в `reports/`. В отчёт добавляется иллюстрация, которую генерирует модель изображений.

## Возможности

- ввод диалога из файла или вручную;
- анализ диалога через OpenAI-совместимый API и получение JSON;
- HTML-шаблон с подстановкой полей через Jinja2;
- генерация PDF через WeasyPrint;
- иллюстрация к отчёту, созданная ИИ;
- логирование основных этапов и обработка ошибок.

JSON-ответ модели:

```json
{
  "client_name": "...",
  "topic": "...",
  "main_request": "...",
  "mood": "...",
  "urgency": "...",
  "special_requirements": "...",
  "next_steps": "..."
}
```

## Структура проекта

```text
VPf10/
├── main.py                      # точка входа
├── config.py                    # настройки из .env
├── templates/
│   └── report_template.html     # HTML-шаблон отчёта
├── reports/                     # готовые PDF и изображения
│   └── images/
├── utils/
│   ├── ai_processor.py          # диалог → JSON
│   ├── image_generator.py       # генерация иллюстрации
│   ├── pdf_generator.py         # HTML → PDF
│   ├── logging_setup.py         # логи
│   └── errors.py                # ошибки приложения
├── examples/
│   └── sample_dialog.txt        # пример транскрибации
├── logs/                        # журнал работы
├── .env.example
└── requirements.txt
```

## Установка

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

В `.env` укажите ключ и адрес API. Текст диалога всегда уходит через библиотеку `openai`.

GenAPI:

```env
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://proxy.gen-api.ru/v1
OPENAI_MODEL=gpt-4o-mini
IMAGE_PROVIDER=genapi
IMAGE_MODEL=flux
```

ProxyAPI:

```env
PROXYAPI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.proxyapi.ru/v1
OPENAI_MODEL=openai/gpt-4.1-mini
IMAGE_PROVIDER=openai
IMAGE_MODEL=openai/gpt-image-2.6-flare
```

На Windows для WeasyPrint нужны библиотеки Pango/GTK. Если PDF не собирается, проверьте установку GTK3 Runtime или задайте `WEASYPRINT_DLL_DIRECTORIES`.

## Запуск

Интерактивный режим:

```powershell
python main.py
```

Отчёт по готовому файлу:

```powershell
python main.py --file examples/sample_dialog.txt
```

После успешной сборки программа печатает путь вида:

```text
Отчёт успешно создан: reports/report_2026-12-23_18-30.pdf
```

Основные этапы пишутся в консоль и в `logs/app.log`: чтение диалога, запрос к ИИ, разбор JSON, генерация изображения, сборка PDF.

## Обработка ошибок

Программа останавливается с понятным сообщением, если:

- нет API-ключа;
- файл диалога не найден или текст слишком короткий;
- модель недоступна или вернула не JSON;
- не удалось сгенерировать изображение;
- WeasyPrint не смог собрать PDF.
