# radarbot 🎯

LLM-агент поиска стажировок: сам находит вакансии, скорит их против моего резюме,
приносит топ-5 в Telegram и пишет сопроводительные письма на основе реального опыта (RAG).

![дайджест](docs/screenshots/digest-cards.png)

## Требования

**Софт:**
- Python 3.12+ (проект на 3.13; uv сам скачает нужный интерпретатор при отсутствии)
- [uv](https://docs.astral.sh/uv/)
- Docker Desktop + docker compose (postgres/pgvector, redis, n8n)

**Аккаунты и ключи:**
- OpenAI-compatible LLM: DeepSeek или OpenRouter
- SuperJob API: secret key приложения (api.superjob.ru)
- Telegram: bot token от @BotFather + ваш chat id (@userinfobot)

**Ресурсы и сеть:**
- ~2 ГБ RAM под контейнеры; ~90 МБ однократная загрузка embeddings-модели (fastembed/MiniLM)
- доступ к api.telegram.org, api.superjob.ru, LLM-провайдеру, huggingface.co (один раз)

## Возможности
- ежедневный дайджест: **до 5 карточек** — все новые непроголосованные вакансии;
  если их ноль, бот сообщает «новых вакансий нет». Оценка 0–100, вердикт apply/maybe/skip, маркеры: 🟢 apply, 🟡 maybe, 🔴 skip.
- карточки: компания, вилка, summary, кликабельная ссылка, кнопки 👍/👎 и «✉️ Письмо»
- сессии-опросы: частичное голосование, закрытие оставляет чат чистым
- RAG-сопроводительные письма, grounded в чанках резюме
- feedback-петля: голоса копятся в БД для калибровки
- Telegram-алерт, если intake упал

## Архитектура

| Слой              | Ответственность                                                                |
| ----------------- | ------------------------------------------------------------------------------ |
| `app/pipeline.py` | ядро: SuperJob intake → LLM-scoring (pydantic) → Postgres, дедуп source:id     |
| `app/main.py`     | FastAPI: POST /run, GET /digest, POST /feedback                                |
| `app/bot.py`      | Telegram UX + расписание отправки: /digest, сессии, письма, JobQueue 09:00 МСК |
| `app/rag.py`      | fastembed (MiniLM, локально) → pgvector HNSW → top-4 чанка → grounded-письмо   |
| Redis             | кэш embeddings (30 дней): повторные прогоны мгновенны и бесплатны              |
| n8n               | оркестрация write-path: cron 08:55 → POST /run + алерт при падении             |
| `eval/`           | офлайн-экзамен: human-labeled датасет, confusion matrix, per-class P/R/F1      |

![n8n](docs/screenshots/n8n-intake.png)

## Быстрый старт

PowerShell (Windows):

```powershell
git clone https://github.com/bimp43008/radarbot.git ; cd radarbot
cp .env.example .env            # заполни 6 переменных ниже
cp resume.example.md resume.md  # заполни своё резюме
docker compose up -d            # init.sql применится при первом старте тома
uv sync
Get-Content sql/feedback.sql -Raw | docker compose exec -T db psql -U postgres -d radar
Get-Content sql/rag.sql -Raw | docker compose exec -T db psql -U postgres -d radar
uv run python -m scripts.index_resume   # первый раз скачает модель ~90 МБ
uv run uvicorn app.main:app --port 8000 # терминал 1
uv run python -m app.bot                # терминал 2
```

bash (Linux/macOS): те же шаги, но SQL применяется так:

```bash
docker compose exec -T db psql -U postgres -d radar < sql/feedback.sql
docker compose exec -T db psql -U postgres -d radar < sql/rag.sql
```

n8n: открой localhost:5678 → создай owner-аккаунт (первый запуск) →
Import from file → `n8n/workflows/radar-intake.json` → Publish.
Workflow ходит в `host.docker.internal:8000` (Docker Desktop); на Linux добавь
сервису n8n `extra_hosts: ["host.docker.internal:host-gateway"]`.

В Telegram: `/digest`.

## Конфигурация (.env)

Обязательные шесть:

| Переменная         | Назначение                                                |
| ------------------ | --------------------------------------------------------- |
| OPENAI_API_KEY     | ключ LLM-провайдера                                       |
| OPENAI_BASE_URL    | base url провайдера (DeepSeek/OpenRouter)                 |
| SJ_SECRET_KEY      | secret key приложения SuperJob                            |
| SOURCES            | `superjob` (боевой intake) или `fixture` (демо без ключа) |
| TELEGRAM_BOT_TOKEN | токен бота от @BotFather                                  |
| TELEGRAM_CHAT_ID   | ваш chat id, куда слать дайджест                          |

Остальное имеет дефолты в `app/config.py`: OPENAI_MODEL=deepseek-chat,
DATABASE_URL, REDIS_URL, RESUME_PATH=resume.md, SJ_KEYWORD/SJ_LIMIT/SJ_DAYS,
FIXTURE_PATH. Переопределяй через .env при необходимости.

## Расписание и процессы
08:55 n8n → POST /run (новые скоры в БД) → 09:00 bot JobQueue → карточки в Telegram.
Бот и uvicorn должны работать непрерывно: пропущенный тик JobQueue не догоняется.
n8n-контейнер переживает ребут (restart policy); bot/uvicorn — пока ручные терминалы (roadmap).
Размер дайджеста = min(5, число новых непроголосованных вакансий в БД).
После закрытия опроса проголосованные вакансии больше не показываются.

## Скоринг вакансий и проверка его качества

**Что делает скоринг.** Для каждой вакансии LLM получает резюме кандидата и описание
вакансии и возвращает ответ по строгой pydantic-схеме: score 0–100, вердикт
`apply / maybe / skip`, matched_skills, gaps, red_flags, summary. Вердикт определяет,
попадёт ли вакансия в дайджест и с каким маркером. Пример:

```json
{
  "score": 88,
  "verdict": "apply",
  "matched_skills": ["Python", "SQL", "Git", "pet-проекты"],
  "gaps": ["нет коммерческого опыта — для стажировки допустимо"],
  "red_flags": [],
  "summary": "Базовые требования выполнены, грейд и формат подходят"
}
```

**Как проходит проврека.** Офлайн-экзамен (`eval/`): выборка размечена вручную («как ответил бы я»),
скрипт прогоняет скоринг и сравнивает вердикты с метками; отчёт — confusion matrix и
per-class precision/recall/F1 (не accuracy: классы несбалансированы). Ошибки разбираются
глазами → правится промпт → экзамен повторяется.

| версия    | apply F1 | maybe F1 | skip F1 | macro |
| --------- | -------- | -------- | ------- | ----- |
| v1        | —        | 0.36     | 0.63    | 0.50  |
| v2        | —        | 0.50     | 0.74    | 0.62  |
| v3 (prod) | 1.00     | 0.43     | 0.43    | 0.62  |

Итерации немонотонны: v3 разделил «требования к кандидату» и «стек команды»
(кейс Ozon DWH, метка apply пришла из моего 👍 в feedback); few-shot-итерация v4
просадила macro-F1 до 0.47 и была откачена. Positive control (`scripts/smoke_apply.py`):
вакансия-идеальное совпадение обязана давать apply — 95/100 ✅.

**Ограничения.** Малая выборка; одно резюме; RU-рынок; у границ score-band возможна
вариативность ±несколько баллов даже при temperature 0; граница skip/maybe на
profile-mismatch кейсах (финансы/QA при совпадении Python/SQL) остаётся слабой —
гипотеза следующего шага: двухстадийный скоринг (профиль-гейт → fit).

![eval](docs/screenshots/eval-run.png)

## RAG-письма
![письмо](docs/screenshots/cover-letter.png)
Резюме чанкуется и эмбеддится локально (fastembed/MiniLM, без платных API и без torch),
чанки лежат в pgvector (HNSW, cosine). По вакансии достаём top-4 релевантных чанка и
генерируем письмо с жёстким запретом выдумывать факты. Redis кэширует embeddings.

## Feedback и чистый чат
![сессия](docs/screenshots/session-closed.png)
Голоса пишутся в таблицу feedback; закрытие опроса удаляет карточки и оставляет одну
строку итога. Повторный /digest не показывает проголосованное.

## Наблюдаемость
Стартовый лог с round-trip getMe («бот @… на связи»), INFO-логи polling,
Telegram-алерт при падении intake:
![алерт](docs/screenshots/telegram-alert.png)

## Тесты

```powershell
uv run pytest -q
```

Инварианты: границы чанкинга, пустой ввод, Literal-валидация feedback-сигнала.

## Структура репо

```
app/             ядро: pipeline, scoring, sources, bot, rag, main (FastAPI)
eval/            датасет, прогоны, отчёты
scripts/         повторяемые операции: index_resume, label_dataset, smoke_*
sql/             схема: init, feedback, rag
n8n/workflows/   radar-intake.json
tests/           pytest-инварианты
docs/screenshots/
```

## Roadmap
Двухстадийный скоринг (skip/maybe граница) · версионированные промпты и воспроизводимый eval ·
/history проголосованного · калибровка порогов по исходам откликов · groundedness-eval писем ·
автозапуск процессов (Task Scheduler / compose-сервисы)