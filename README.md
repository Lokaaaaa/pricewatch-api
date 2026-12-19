PriceWatch API

Асинхронный B2B-сервис мониторинга цен и наличия товаров у конкурентов с сохранением истории изменений в PostgreSQL, фоновой очередью задач и мгновенными уведомлениями в Telegram.

Архитектура и ключевые инженерные решения

• Layered Architecture: разделение на транспортный слой (app/api/v1), Pydantic-схемы (app/schemas), бизнес-логику (app/services), слой парсеров (app/parsers) и модели БД (app/db).
• Асинхронность от края до края: FastAPI + SQLAlchemy 2.0 (asyncpg) + httpx.AsyncClient без блокировок event loop.
• Паттерн «Стратегия» в парсинге: единый абстрактный интерфейс BaseParser с реализациями HtmlParser (httpx + lxml + ретраи tenacity) и PlaywrightParser (блокировка медиа/шрифтов для экономии трафика на SPA/JS-сайтах).
• Идемпотентность истории цен: вычисление SHA-256 (source_hash) от состояния (product_id, price, in_stock) исключает дублирование записей в таблице price_history при неизменной цене.
• Фоновая обработка задач: отдельная очередь задач arq поверх Redis с периодическим cron-планировщиком вместо блокирующих циклов внутри веб-сервера.
• B2B и Pay-as-you-go: поддержка модели ApiKey с биллингом баланса проверок (credits_remaining).
• Миграции и тестирование: управление схемой БД через асинхронный Alembic, unit-тесты на pytest с мокированием HTTP-ответов через pytest-httpx.

Стек технологий

• Backend: Python 3.12, FastAPI, Pydantic v2, Structlog
• Database & Migrations: PostgreSQL 16, SQLAlchemy 2.0 (asyncpg), Alembic
• Queue & Cache: Redis 7, arq
• Scraping: httpx, BeautifulSoup4 (lxml), Playwright, Tenacity
• Testing & Infra: pytest, pytest-asyncio, pytest-httpx, Ruff, Docker & Docker Compose

Быстрый запуск


Через Docker Compose (полный стек: API + Worker + PostgreSQL + Redis)

bash
cp .env.example .env
docker compose up --build -d
docker compose exec api alembic upgrade head
Используйте код с осторожностью.

Локальный запуск для разработки

bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
alembic upgrade head
uvicorn app.main:app --reload
Используйте код с осторожностью.
Документация Swagger UI доступна по адресу: http://127.0.0.1:8000/docs

Запуск тестов и линтера

bash
pytest -v
ruff check .
Используйте код с осторожностью.
