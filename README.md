# SIGame Pack Editor

Веб-редактор пакетов вопросов для [SIGame](https://vladimirkhil.com/si/game): раунды, темы, вопросы, медиа — экспорт в `.siq` (SIQ v5).

**Стек:** FastAPI, Jinja2, in-memory store.

## Требования

- Python 3.11+

## Установка и запуск

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

Или:

```bash
uvicorn main:app --reload
```

Приложение: http://127.0.0.1:8000

## Запуск в Docker

```bash
docker build -t sigame-questionnaire .
docker run --rm -p 8000:8000 -v sigame-storage:/app/storage sigame-questionnaire
```

Приложение: http://127.0.0.1:8000

Том `sigame-storage` сохраняет медиафайлы между перезапусками контейнера. Структура пакетов по-прежнему хранится в памяти и сбрасывается при остановке контейнера.

## Хранение данных

- **Структура пакета** — в RAM (`app/store.py`), после перезапуска теряется.
- **Медиафайлы** — `storage/{package_id}/`, удаляются вместе с пакетом.

## Типы вопросов

| UI | XML `type` |
|----|------------|
| Обычный | `simple` |
| Ставка | `stake` |
| Ставка на всех | `stakeAll` |
| Секрет | `secret` |
| Секрет (открытая цена) | `secretPublicPrice` |
| Секрет без вопроса | `secretNoQuestion` |
| Без риска | `noRisk` |

У `secret` и `secretPublicPrice` — тема, диапазон цены (min/max/step), режим выбора (`any` / `exceptCurrent`).

Контент вопроса и ответа — список элементов: `text`, `image`, `audio`, `video`, `html`.

## Тесты

```bash
python3 -m unittest discover -s tests -v
```

## Архитектура

Запросы идут сверху вниз, SIQ-формат не проникает в домен:

```
routes/  →  store  →  model
              ↓
         validation
              ↓
           fs (медиа)
```

- **routes/** — HTTP, формы, Jinja2-шаблоны.
- **store** — CRUD пакетов в памяти; перед записью вызывает **validation**.
- **model** — dataclass'ы и фабрики вопросов; не знает про HTTP и XML.
- **fs** — загрузка и удаление медиафайлов в `storage/`.
- **exporter/** — читает `Package` из store и собирает `content.xml` + ZIP; вызывается только при экспорте.

## Структура проекта

```
main.py                 — точка входа FastAPI

app/
  model/
    domain.py           — dataclass'ы (Package, Round, Theme, Question, …)
    errors.py           — ValidationError
    question_factory.py — создание/пересборка вопросов по типу
    question_helpers.py — выборка content items по purpose
  constants/
    question_types.py   — типы вопросов (XML + подписи UI)
    content_types.py    — типы и назначение контента
    round_types.py      — типы раундов
  validation.py         — валидация пакета и вопросов
  store.py              — in-memory CRUD
  fs.py                 — медиа в storage/
  exporter/             — сборка content.xml и .siq
  routes/               — HTTP-маршруты
  templates/
  static/

tests/
  test_siq_exporter.py
```

## Формат .siq

ZIP с `content.xml` в корне и медиа в `Images/`, `Audio/`, `Video/`, `Html/`. Экспортёр читает доменные модели; SIQ-специфика живёт только в `exporter/`.
