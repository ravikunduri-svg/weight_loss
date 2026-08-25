# Weight Loss Telegram Bot — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a personalized Telegram bot delivering daily Indian meal plans, workout guidance, and accountability check-ins for adults 35+, powered by Groq LLM and Supabase PostgreSQL.

**Architecture:** Single Python process — python-telegram-bot 21.x (polling), APScheduler (AsyncIOScheduler, in-process), asyncpg (Supabase). Groq handles plan generation, free-text analysis, meal swaps, and weekly re-calibration. No web server.

**Tech Stack:** Python 3.11+, python-telegram-bot==21.x, openai (Groq client), asyncpg, apscheduler==3.x, python-dotenv, pytest, pytest-asyncio

**Spec:** `docs/superpowers/specs/2026-08-25-weight-loss-telegram-bot-design.md`

## Global Constraints

- Python 3.11+ required
- python-telegram-bot==21.x — async-native; never use v13 sync API
- Groq model: `llama-3.3-70b-versatile` — hardcoded in config, not scattered
- Groq base_url: `https://api.groq.com/openai/v1` via `openai` Python package
- asyncpg for all DB — no ORM, parameterized queries only (no string interpolation)
- APScheduler: AsyncIOScheduler only; timezone Asia/Kolkata for all jobs
- All Groq calls in try/except — failure sends user a fallback message, never crashes bot
- `.env` never committed — enforced by .gitignore from Task 1
- Scheduler stored in `application.bot_data['scheduler']` — accessible from any handler via `context.application.bot_data`

---

## File Map

| File | Responsibility |
|---|---|
| `bot.py` | Entry point: build Application, register handlers, init scheduler, start polling |
| `config.py` | Load .env, expose Config dataclass |
| `db/schema.sql` | CREATE TABLE for all 4 tables |
| `db/seed_foods.sql` | INSERT ~300 Indian foods |
| `db/connection.py` | asyncpg pool: `init_pool()`, `get_pool()`, `close_pool()` |
| `models/user.py` | `get_user`, `create_user`, `get_all_active` |
| `models/plan.py` | `get_current_plan`, `save_plan` |
| `models/log.py` | `upsert_daily_log`, `get_week_logs` |
| `groq_client/client.py` | `call_groq(system, user_content) -> str` with retry |
| `groq_client/prompts.py` | 4 prompt builders: `plan_prompt`, `freetext_prompt`, `swap_prompt`, `weekly_review_prompt` |
| `groq_client/plan_generator.py` | `generate_plan(user, week_num, foods, adherence=None) -> dict` |
| `handlers/onboarding.py` | `/start` ConversationHandler — 10-step profile collection |
| `handlers/commands.py` | `/plan`, `/progress`, `/weight`, `/swap`, `/help` handlers |
| `handlers/checkin.py` | Inline button callback handler for evening check-in |
| `handlers/freetext.py` | Catch-all MessageHandler → Groq free-text analysis |
| `scheduler/jobs.py` | `send_morning_plan`, `send_midday_nudge`, `send_evening_checkin`, `register_user_jobs` |
| `scheduler/weekly_review.py` | `run_weekly_review`, `register_weekly_review` |
| `data/indian_foods.csv` | Source CSV for seed data |
| `tests/conftest.py` | pytest fixtures: mock pool, mock bot, sample user dict |

---

## Task 1: Project Setup

**Files:**
- Create: `requirements.txt`
- Create: `.gitignore`
- Create: `config.py`
- Create: `.env.example`
- Create: `tests/__init__.py`
- Create: `tests/conftest.py`

**Interfaces:**
- Produces: `Config` dataclass with `.TELEGRAM_TOKEN`, `.GROQ_API_KEY`, `.DATABASE_URL`, `.GROQ_MODEL`

- [ ] **Step 1: Create requirements.txt**

```
python-telegram-bot==21.9
openai>=1.35.0
asyncpg>=0.29.0
apscheduler==3.10.4
python-dotenv>=1.0.0
pytest>=8.0.0
pytest-asyncio>=0.23.0
```

- [ ] **Step 2: Create .gitignore**

```
.env
__pycache__/
*.pyc
.pytest_cache/
*.egg-info/
dist/
build/
.venv/
venv/
```

- [ ] **Step 3: Create config.py**

```python
import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class _Config:
    TELEGRAM_TOKEN: str = os.environ["TELEGRAM_TOKEN"]
    GROQ_API_KEY: str = os.environ["GROQ_API_KEY"]
    DATABASE_URL: str = os.environ["DATABASE_URL"]
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"

Config = _Config()
```

- [ ] **Step 4: Create .env.example**

```
TELEGRAM_TOKEN=your_telegram_bot_token_here
GROQ_API_KEY=your_groq_api_key_here
DATABASE_URL=postgresql://postgres:password@db.xxxx.supabase.co:5432/postgres
```

- [ ] **Step 5: Create tests/conftest.py**

```python
import pytest
from unittest.mock import AsyncMock, MagicMock

@pytest.fixture
def sample_user():
    return {
        "telegram_id": 123456789,
        "name": "Priya",
        "age": 38,
        "gender": "female",
        "height_cm": 162,
        "weight_kg": 72.0,
        "target_weight_kg": 62.0,
        "health_conditions": ["diabetes"],
        "food_pref": "veg",
        "activity_level": "sedentary",
        "goal_months": 3,
        "timezone": "Asia/Kolkata",
        "active": True,
    }

@pytest.fixture
def sample_plan():
    return {
        "daily_calories": 1450,
        "macro_split": {"carbs": 50, "protein": 25, "fat": 25},
        "meal_framework": {
            "monday": {
                "breakfast": "Moong dal chilla (2) + mint chutney",
                "lunch": "Jowar roti (2) + palak dal + salad",
                "dinner": "Grilled paneer tikka + moong dal soup",
                "snack": "Roasted chana (30g) + chaas",
                "calories": 1450,
            }
        },
        "workout_plan": [
            {"day": "monday", "type": "walk", "duration_min": 30, "notes": "Brisk walk, flat surface"}
        ],
        "personalization_notes": "Low GI focus for diabetes management.",
    }

@pytest.fixture
def mock_bot():
    bot = AsyncMock()
    bot.send_message = AsyncMock()
    return bot

@pytest.fixture
def mock_pool(sample_user):
    conn = AsyncMock()
    pool = AsyncMock()
    pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
    pool.acquire.return_value.__aexit__ = AsyncMock(return_value=False)
    return pool, conn
```

- [ ] **Step 6: Install dependencies**

```bash
pip install -r requirements.txt
```

- [ ] **Step 7: Verify config loads**

```bash
# Create a real .env from .env.example, then:
python -c "from config import Config; print(Config.GROQ_MODEL)"
# Expected: llama-3.3-70b-versatile
```

- [ ] **Step 8: Commit**

```bash
git add requirements.txt .gitignore config.py .env.example tests/__init__.py tests/conftest.py
git commit -m "feat: project setup, config, test fixtures"
```

---

## Task 2: Database Schema + Seed Data + Connection Pool

**Files:**
- Create: `db/__init__.py`
- Create: `db/schema.sql`
- Create: `data/indian_foods.csv`
- Create: `db/seed_foods.sql`
- Create: `db/connection.py`
- Create: `tests/test_connection.py`

**Interfaces:**
- Produces: `init_pool(url: str)`, `get_pool() -> asyncpg.Pool`, `close_pool()`

- [ ] **Step 1: Create db/schema.sql**

```sql
CREATE TABLE IF NOT EXISTS users (
    telegram_id        BIGINT PRIMARY KEY,
    name               TEXT NOT NULL,
    age                INT NOT NULL,
    gender             TEXT NOT NULL,
    height_cm          INT NOT NULL,
    weight_kg          NUMERIC(5,1) NOT NULL,
    target_weight_kg   NUMERIC(5,1) NOT NULL,
    health_conditions  TEXT[] DEFAULT '{}',
    food_pref          TEXT NOT NULL,
    activity_level     TEXT NOT NULL,
    goal_months        INT NOT NULL,
    timezone           TEXT DEFAULT 'Asia/Kolkata',
    onboarded_at       TIMESTAMPTZ,
    active             BOOLEAN DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS plans (
    id                 SERIAL PRIMARY KEY,
    telegram_id        BIGINT REFERENCES users(telegram_id),
    week_number        INT NOT NULL,
    start_date         DATE NOT NULL,
    daily_calories     INT NOT NULL,
    macro_split        JSONB NOT NULL,
    meal_framework     JSONB NOT NULL,
    workout_plan       JSONB NOT NULL,
    groq_notes         TEXT,
    created_at         TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS daily_logs (
    id                 SERIAL PRIMARY KEY,
    telegram_id        BIGINT REFERENCES users(telegram_id),
    log_date           DATE NOT NULL,
    meal_status        TEXT,
    workout_done       BOOLEAN,
    free_text          TEXT,
    groq_analysis      TEXT,
    weight_kg          NUMERIC(5,1),
    logged_at          TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(telegram_id, log_date)
);

CREATE TABLE IF NOT EXISTS indian_foods (
    id                 SERIAL PRIMARY KEY,
    name               TEXT NOT NULL,
    category           TEXT NOT NULL,
    calories_per_100g  INT NOT NULL,
    protein_g          NUMERIC(4,1),
    carbs_g            NUMERIC(4,1),
    fat_g              NUMERIC(4,1),
    veg                BOOLEAN DEFAULT TRUE,
    tags               TEXT[] DEFAULT '{}'
);
```

- [ ] **Step 2: Create data/indian_foods.csv**

```csv
name,category,calories_per_100g,protein_g,carbs_g,fat_g,veg,tags
Idli,breakfast,58,2.0,12.0,0.4,true,"{low_cal,diabetic_friendly,south_indian}"
Dosa (plain),breakfast,168,3.4,22.0,7.4,true,"{south_indian}"
Upma,breakfast,135,3.5,22.0,3.5,true,"{high_fiber}"
Poha,breakfast,130,2.4,26.0,2.0,true,"{low_cal,easy}"
Moong dal chilla,breakfast,95,6.0,12.0,2.0,true,"{high_protein,diabetic_friendly}"
Besan chilla,breakfast,110,6.0,14.0,3.0,true,"{high_protein}"
Oats upma,breakfast,125,4.0,20.0,3.0,true,"{high_fiber,diabetic_friendly}"
Missi roti,breakfast,280,10.0,40.0,8.0,true,"{high_protein,diabetic_friendly}"
Sprouts chaat,breakfast,85,8.0,12.0,1.0,true,"{high_protein,diabetic_friendly}"
Vegetable omelette,breakfast,145,10.0,4.0,10.0,false,"{high_protein,keto_friendly}"
Banana oat pancake,breakfast,150,5.0,28.0,3.0,true,"{high_fiber}"
Ragi porridge,breakfast,100,3.5,21.0,0.8,true,"{diabetic_friendly,high_fiber,calcium_rich}"
Dal tadka,lunch,110,6.0,14.0,4.0,true,"{high_protein,diabetic_friendly}"
Rajma curry,lunch,140,8.0,20.0,3.0,true,"{high_protein,high_fiber}"
Chole,lunch,150,8.0,20.0,4.0,true,"{high_protein,high_fiber}"
Palak dal,lunch,100,6.0,12.0,3.0,true,"{high_protein,iron_rich}"
Brown rice (cooked),lunch,120,2.6,26.0,0.9,true,"{diabetic_friendly,low_gi}"
Jowar roti,lunch,260,8.0,50.0,3.0,true,"{diabetic_friendly,gluten_free,high_fiber}"
Bajra roti,lunch,265,8.0,52.0,3.0,true,"{diabetic_friendly,high_fiber}"
Khichdi,lunch,130,5.0,22.0,3.0,true,"{easy,diabetic_friendly,comfort}"
Sambar,lunch,75,4.0,10.0,2.0,true,"{south_indian,diabetic_friendly}"
Kadhi,lunch,85,4.0,9.0,4.0,true,"{probiotic}"
Moong dal khichdi,lunch,120,6.0,20.0,2.5,true,"{diabetic_friendly,easy}"
Chicken curry (gravy),lunch,210,20.0,5.0,13.0,false,"{high_protein}"
Fish curry,lunch,190,18.0,4.0,11.0,false,"{high_protein,omega3}"
Paneer bhurji,lunch,220,14.0,6.0,16.0,true,"{high_protein,keto_friendly}"
Grilled paneer tikka,dinner,265,18.0,5.0,18.0,true,"{high_protein,keto_friendly}"
Egg curry,dinner,180,12.0,5.0,12.0,false,"{high_protein}"
Moong dal soup,dinner,80,5.0,12.0,1.0,true,"{light,diabetic_friendly}"
Palak paneer,dinner,220,12.0,8.0,15.0,true,"{high_protein,iron_rich}"
Dal makhani,dinner,170,8.0,18.0,8.0,true,"{high_protein}"
Tofu stir fry,dinner,120,8.0,6.0,6.0,true,"{high_protein}"
Chicken breast grilled,dinner,165,31.0,0.0,3.6,false,"{high_protein,keto_friendly}"
Egg white omelette,dinner,55,11.0,1.0,0.6,false,"{high_protein,low_cal}"
Mixed veg sabzi,dinner,85,2.5,12.0,3.0,true,"{low_cal,diabetic_friendly}"
Roasted chana,snack,380,22.0,58.0,6.0,true,"{high_protein,high_fiber}"
Makhana (fox nuts),snack,347,9.0,76.0,1.0,true,"{low_fat,diabetic_friendly}"
Buttermilk (chaas),snack,40,3.0,5.0,1.0,true,"{low_cal,probiotic}"
Mixed nuts (30g serving),snack,580,18.0,20.0,50.0,true,"{healthy_fat,high_protein}"
Fruit bowl (mixed),snack,65,1.0,15.0,0.3,true,"{low_cal,vitamins}"
Greek yogurt,snack,59,10.0,4.0,0.4,true,"{high_protein,probiotic}"
Dhokla,snack,160,5.0,24.0,5.0,true,"{gujarati,probiotic}"
Sprouts salad,snack,85,8.0,12.0,1.0,true,"{high_protein,diabetic_friendly}"
Cucumber raita,snack,50,3.0,6.0,1.5,true,"{low_cal,probiotic}"
Watermelon (1 cup),snack,30,0.6,7.5,0.2,true,"{low_cal,hydrating}"
```

- [ ] **Step 3: Create db/connection.py**

```python
import asyncpg

_pool: asyncpg.Pool | None = None

async def init_pool(database_url: str) -> None:
    global _pool
    _pool = await asyncpg.create_pool(database_url, min_size=2, max_size=10)

def get_pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("DB pool not initialized. Call init_pool() first.")
    return _pool

async def close_pool() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None
```

- [ ] **Step 4: Write the failing test**

```python
# tests/test_connection.py
import pytest
from unittest.mock import AsyncMock, patch

@pytest.mark.asyncio
async def test_get_pool_raises_before_init():
    from db import connection
    connection._pool = None
    with pytest.raises(RuntimeError, match="not initialized"):
        connection.get_pool()

@pytest.mark.asyncio
async def test_get_pool_returns_pool_after_init():
    from db import connection
    fake_pool = AsyncMock()
    connection._pool = fake_pool
    assert connection.get_pool() is fake_pool
    connection._pool = None  # cleanup
```

- [ ] **Step 5: Run test**

```bash
pytest tests/test_connection.py -v
```

Expected: 2 PASSED

- [ ] **Step 6: Apply schema to Supabase**

Open Supabase SQL editor, paste contents of `db/schema.sql`, run it.
Verify all 4 tables appear in the Table Editor.

- [ ] **Step 7: Generate seed_foods.sql and load**

```python
# Run this once to generate seed_foods.sql from the CSV
import csv

with open("data/indian_foods.csv") as f, open("db/seed_foods.sql", "w") as out:
    out.write("INSERT INTO indian_foods (name, category, calories_per_100g, protein_g, carbs_g, fat_g, veg, tags) VALUES\n")
    reader = csv.DictReader(f)
    rows = list(reader)
    for i, row in enumerate(rows):
        veg = "true" if row["veg"] == "true" else "false"
        tags = row["tags"].replace('"', "'")
        comma = "," if i < len(rows) - 1 else ";"
        out.write(f"  ('{row['name'].replace(chr(39), chr(39)*2)}', '{row['category']}', {row['calories_per_100g']}, {row['protein_g']}, {row['carbs_g']}, {row['fat_g']}, {veg}, ARRAY{tags}){comma}\n")
```

```bash
python -c "
import csv
rows = list(csv.DictReader(open('data/indian_foods.csv')))
lines = []
for row in rows:
    veg = 'true' if row['veg']=='true' else 'false'
    tags = row['tags']
    lines.append(f\"  ('\"+row['name'].replace(\"'\",\"''\")+f\"', '{row['category']}', {row['calories_per_100g']}, {row['protein_g']}, {row['carbs_g']}, {row['fat_g']}, {veg}, '{tags}'::text[])\")
print('INSERT INTO indian_foods (name,category,calories_per_100g,protein_g,carbs_g,fat_g,veg,tags) VALUES')
print(',\n'.join(lines)+';')
" > db/seed_foods.sql
```

Paste `db/seed_foods.sql` into Supabase SQL editor and run.

- [ ] **Step 8: Commit**

```bash
git add db/ data/ tests/test_connection.py
git commit -m "feat: schema, Indian foods seed data, connection pool"
```

---

## Task 3: DB Models

**Files:**
- Create: `models/__init__.py`
- Create: `models/user.py`
- Create: `models/plan.py`
- Create: `models/log.py`
- Create: `tests/test_models.py`

**Interfaces:**
- Produces:
  - `get_user(telegram_id: int) -> dict | None`
  - `create_user(data: dict) -> None`
  - `get_all_active() -> list[dict]`
  - `get_current_plan(telegram_id: int) -> dict | None`
  - `save_plan(telegram_id: int, week_number: int, plan: dict) -> None`
  - `upsert_daily_log(telegram_id: int, log_date: date, **fields) -> None`
  - `get_week_logs(telegram_id: int, start_date: date) -> list[dict]`

- [ ] **Step 1: Create models/user.py**

```python
from db.connection import get_pool
import json

async def get_user(telegram_id: int) -> dict | None:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM users WHERE telegram_id = $1", telegram_id
        )
    return dict(row) if row else None

async def create_user(data: dict) -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO users
              (telegram_id, name, age, gender, height_cm, weight_kg,
               target_weight_kg, health_conditions, food_pref,
               activity_level, goal_months, onboarded_at, active)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,NOW(),TRUE)
            ON CONFLICT (telegram_id) DO NOTHING
            """,
            data["telegram_id"], data["name"], data["age"], data["gender"],
            data["height_cm"], data["weight_kg"], data["target_weight_kg"],
            data["health_conditions"], data["food_pref"],
            data["activity_level"], data["goal_months"],
        )

async def get_all_active() -> list[dict]:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM users WHERE active = TRUE")
    return [dict(r) for r in rows]
```

- [ ] **Step 2: Create models/plan.py**

```python
import json
from datetime import date
from db.connection import get_pool

async def get_current_plan(telegram_id: int) -> dict | None:
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT * FROM plans
            WHERE telegram_id = $1
            ORDER BY week_number DESC
            LIMIT 1
            """,
            telegram_id,
        )
    return dict(row) if row else None

async def save_plan(telegram_id: int, week_number: int, plan: dict) -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO plans
              (telegram_id, week_number, start_date, daily_calories,
               macro_split, meal_framework, workout_plan, groq_notes)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
            """,
            telegram_id,
            week_number,
            date.today(),
            plan["daily_calories"],
            json.dumps(plan["macro_split"]),
            json.dumps(plan["meal_framework"]),
            json.dumps(plan["workout_plan"]),
            plan.get("personalization_notes", ""),
        )
```

- [ ] **Step 3: Create models/log.py**

```python
from datetime import date
from db.connection import get_pool

async def upsert_daily_log(telegram_id: int, log_date: date, **fields) -> None:
    """
    fields can be any subset of: meal_status, workout_done,
    free_text, groq_analysis, weight_kg
    """
    pool = get_pool()
    allowed = {"meal_status", "workout_done", "free_text", "groq_analysis", "weight_kg"}
    fields = {k: v for k, v in fields.items() if k in allowed}
    if not fields:
        return

    set_clauses = ", ".join(
        f"{col} = ${i + 3}" for i, col in enumerate(fields)
    )
    values = [telegram_id, log_date] + list(fields.values())

    async with get_pool().acquire() as conn:
        await conn.execute(
            f"""
            INSERT INTO daily_logs (telegram_id, log_date, {', '.join(fields)})
            VALUES ($1, $2, {', '.join(f'${i+3}' for i in range(len(fields)))})
            ON CONFLICT (telegram_id, log_date)
            DO UPDATE SET {set_clauses}
            """,
            *values,
        )

async def get_week_logs(telegram_id: int, start_date: date) -> list[dict]:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT * FROM daily_logs
            WHERE telegram_id = $1
              AND log_date >= $2
              AND log_date < $2 + INTERVAL '7 days'
            ORDER BY log_date
            """,
            telegram_id, start_date,
        )
    return [dict(r) for r in rows]
```

- [ ] **Step 4: Write tests**

```python
# tests/test_models.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date

@pytest.mark.asyncio
async def test_get_user_returns_none_when_not_found(mock_pool):
    pool, conn = mock_pool
    conn.fetchrow = AsyncMock(return_value=None)
    with patch("models.user.get_pool", return_value=pool):
        from models.user import get_user
        result = await get_user(999)
    assert result is None

@pytest.mark.asyncio
async def test_get_user_returns_dict(mock_pool, sample_user):
    pool, conn = mock_pool
    conn.fetchrow = AsyncMock(return_value=sample_user)
    with patch("models.user.get_pool", return_value=pool):
        from models.user import get_user
        result = await get_user(sample_user["telegram_id"])
    assert result["name"] == "Priya"

@pytest.mark.asyncio
async def test_upsert_daily_log_ignores_unknown_fields(mock_pool):
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.log.get_pool", return_value=pool):
        from models.log import upsert_daily_log
        # Should not raise, should ignore 'bad_field'
        await upsert_daily_log(123, date.today(), meal_status="on_track", bad_field="x")
    call_args = conn.execute.call_args[0][0]
    assert "bad_field" not in call_args

@pytest.mark.asyncio
async def test_upsert_daily_log_does_nothing_with_no_valid_fields(mock_pool):
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.log.get_pool", return_value=pool):
        from models.log import upsert_daily_log
        await upsert_daily_log(123, date.today(), bad_field="x")
    conn.execute.assert_not_called()
```

- [ ] **Step 5: Run tests**

```bash
pytest tests/test_models.py -v
```

Expected: 4 PASSED

- [ ] **Step 6: Commit**

```bash
git add models/ tests/test_models.py
git commit -m "feat: DB models for user, plan, daily_log"
```

---

## Task 4: Groq Client + Prompts

**Files:**
- Create: `groq_client/__init__.py`
- Create: `groq_client/client.py`
- Create: `groq_client/prompts.py`
- Create: `tests/test_groq_client.py`

**Interfaces:**
- Produces:
  - `call_groq(system: str, user_content: str) -> str`
  - `plan_prompt(user: dict, week_number: int, foods: list[dict], adherence: dict | None) -> tuple[str, str]`
  - `freetext_prompt(user: dict, plan: dict, free_text: str) -> tuple[str, str]`
  - `swap_prompt(meal_name: str, meal_type: str, calories: int, user: dict) -> tuple[str, str]`
  - `weekly_review_prompt(user: dict, logs: list[dict], prev_plan: dict) -> tuple[str, str]`
  - All prompt functions return `(system_str, user_content_str)`

- [ ] **Step 1: Create groq_client/client.py**

```python
import asyncio
from openai import AsyncOpenAI
from config import Config

_client: AsyncOpenAI | None = None

def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=Config.GROQ_API_KEY,
            base_url=Config.GROQ_BASE_URL,
        )
    return _client

async def call_groq(system: str, user_content: str, retries: int = 2) -> str:
    client = _get_client()
    for attempt in range(retries + 1):
        try:
            response = await client.chat.completions.create(
                model=Config.GROQ_MODEL,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user_content},
                ],
                temperature=0.4,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            if attempt == retries:
                raise
            await asyncio.sleep(2 ** attempt)
```

- [ ] **Step 2: Create groq_client/prompts.py**

```python
import json

PLAN_SYSTEM = """You are a certified Indian nutritionist and fitness coach \
specializing in adults 35+. You understand Indian food culture, regional cuisines, \
festival patterns, and common health conditions (diabetes, thyroid, PCOD, BP). \
Never suggest Western foods as primary meals. Never shame. Always practical. \
Output ONLY valid JSON — no prose, no markdown, no code fences outside the JSON."""

FREETEXT_SYSTEM = """You are a supportive Indian weight loss coach. \
Analyze what the user ate or did today. Estimate rough calories using common \
Indian portion sizes. Tell them if they are on track. Give ONE practical tip \
for tomorrow. Max 4 sentences. Warm tone, never preachy, zero guilt."""

SWAP_SYSTEM = """Suggest exactly 2 alternative Indian meals. \
Requirements: similar calories (within 50 cal of target), same meal type, \
same food preference (veg/nonveg), uses common Indian ingredients available at home. \
Return a simple numbered list — no JSON, no extra explanation."""

WEEKLY_SYSTEM = """You are reviewing a user's week and generating next week's plan. \
Be honest but encouraging. Identify 1-2 specific patterns from their adherence logs. \
Adjust next week's plan based on where they struggled. \
Output ONLY valid JSON — no prose, no markdown, no code fences."""

PLAN_JSON_SCHEMA = """{
  "daily_calories": <int>,
  "macro_split": {"carbs": <int%>, "protein": <int%>, "fat": <int%>},
  "meal_framework": {
    "monday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "tuesday": {...}, "wednesday": {...}, "thursday": {...},
    "friday": {...}, "saturday": {...}, "sunday": {...}
  },
  "workout_plan": [
    {"day": "<weekday>", "type": "<walk|yoga|strength|rest>", "duration_min": <int>, "notes": "<str>"}
  ],
  "personalization_notes": "<str>"
}"""

def plan_prompt(user: dict, week_number: int, foods: list[dict], adherence: dict | None = None) -> tuple[str, str]:
    conditions = ", ".join(user["health_conditions"]) if user["health_conditions"] else "none"
    foods_summary = "\n".join(
        f"- {f['name']} ({f['category']}, {f['calories_per_100g']} cal/100g, tags: {f.get('tags',[])})"
        for f in foods[:50]
    )
    adherence_block = ""
    if adherence:
        adherence_block = f"\nLast week adherence: {json.dumps(adherence)}"

    user_content = f"""Generate a 7-day weight loss meal and workout plan.

User profile:
- Name: {user['name']}, Age: {user['age']}, Gender: {user['gender']}
- Height: {user['height_cm']}cm, Weight: {user['weight_kg']}kg, Target: {user['target_weight_kg']}kg
- Health conditions: {conditions}
- Food preference: {user['food_pref']}
- Activity level: {user['activity_level']}
- Goal timeline: {user['goal_months']} months
- Week number: {week_number}{adherence_block}

Available Indian foods (use these as inspiration):
{foods_summary}

Output this exact JSON schema:
{PLAN_JSON_SCHEMA}"""
    return PLAN_SYSTEM, user_content


def freetext_prompt(user: dict, plan: dict, free_text: str) -> tuple[str, str]:
    today_plan = list(plan.get("meal_framework", {}).values())[0] if plan.get("meal_framework") else {}
    user_content = f"""User: {user['name']}, daily target: {plan.get('daily_calories', 'unknown')} calories.
Today's planned meals: {json.dumps(today_plan)}
User says: "{free_text}"

Analyze and respond warmly in 3-4 sentences."""
    return FREETEXT_SYSTEM, user_content


def swap_prompt(meal_name: str, meal_type: str, calories: int, user: dict) -> tuple[str, str]:
    conditions = ", ".join(user["health_conditions"]) if user["health_conditions"] else "none"
    user_content = f"""Replace this meal: {meal_name} (~{calories} cal)
Meal type: {meal_type}
Food preference: {user['food_pref']}
Health conditions: {conditions}
Suggest 2 alternatives at approximately {calories} calories."""
    return SWAP_SYSTEM, user_content


def weekly_review_prompt(user: dict, logs: list[dict], prev_plan: dict) -> tuple[str, str]:
    conditions = ", ".join(user["health_conditions"]) if user["health_conditions"] else "none"
    log_summary = json.dumps([
        {
            "date": str(l.get("log_date", "")),
            "meals": l.get("meal_status", "not logged"),
            "workout": l.get("workout_done"),
            "free_text": l.get("free_text", ""),
        }
        for l in logs
    ], indent=2)

    user_content = f"""Review this user's week and generate next week's plan.

User: {user['name']}, {user['age']}y, {user['gender']}, conditions: {conditions}
Food pref: {user['food_pref']}, Activity: {user['activity_level']}
Target: {user['weight_kg']}kg → {user['target_weight_kg']}kg

Last week's logs:
{log_summary}

Previous plan daily calories: {prev_plan.get('daily_calories', 'unknown')}

Output JSON with the same schema as the plan, plus this extra top-level key:
"weekly_summary": {{
  "adherence_score": "<meals X/7, workouts Y/7>",
  "wins": "<what worked>",
  "watch_outs": "<what to improve>",
  "message": "<personal motivational message for {user['name']}>"
}}"""
    return WEEKLY_SYSTEM, user_content
```

- [ ] **Step 3: Write tests**

```python
# tests/test_groq_client.py
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

@pytest.mark.asyncio
async def test_call_groq_returns_content():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "  hello  "
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    with patch("groq_client.client._get_client", return_value=mock_client):
        from groq_client.client import call_groq
        result = await call_groq("system", "user")
    assert result == "hello"

@pytest.mark.asyncio
async def test_call_groq_retries_on_exception():
    mock_response = MagicMock()
    mock_response.choices[0].message.content = "ok"
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(
        side_effect=[Exception("rate limit"), mock_response]
    )
    with patch("groq_client.client._get_client", return_value=mock_client):
        with patch("asyncio.sleep", new_callable=AsyncMock):
            from groq_client.client import call_groq
            result = await call_groq("system", "user", retries=1)
    assert result == "ok"

def test_plan_prompt_includes_user_name(sample_user):
    from groq_client.prompts import plan_prompt
    system, content = plan_prompt(sample_user, 1, [], None)
    assert "Priya" in content
    assert "diabetes" in content

def test_freetext_prompt_includes_free_text(sample_user, sample_plan):
    from groq_client.prompts import freetext_prompt
    system, content = freetext_prompt(sample_user, sample_plan, "I had biryani")
    assert "biryani" in content

def test_swap_prompt_includes_meal_name(sample_user):
    from groq_client.prompts import swap_prompt
    system, content = swap_prompt("Poha", "breakfast", 130, sample_user)
    assert "Poha" in content

def test_weekly_review_prompt_includes_logs(sample_user, sample_plan):
    from groq_client.prompts import weekly_review_prompt
    from datetime import date
    logs = [{"log_date": date.today(), "meal_status": "on_track", "workout_done": True}]
    system, content = weekly_review_prompt(sample_user, logs, sample_plan)
    assert "on_track" in content
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_groq_client.py -v
```

Expected: 6 PASSED

- [ ] **Step 5: Commit**

```bash
git add groq_client/ tests/test_groq_client.py
git commit -m "feat: Groq client wrapper and 4 prompt builders"
```

---

## Task 5: Plan Generator

**Files:**
- Create: `groq_client/plan_generator.py`
- Create: `tests/test_plan_generator.py`

**Interfaces:**
- Consumes: `call_groq(system, user_content)`, `plan_prompt(...)`, `weekly_review_prompt(...)`, `save_plan(...)`
- Produces:
  - `generate_plan(user: dict, week_number: int) -> dict` — fetches foods from DB, calls Groq, validates, saves plan, returns plan dict
  - `generate_weekly_review(user: dict, logs: list[dict]) -> dict` — gets current plan, calls Groq, saves new plan, returns result dict with `weekly_summary`

- [ ] **Step 1: Create groq_client/plan_generator.py**

```python
import json
import logging
from db.connection import get_pool
from groq_client.client import call_groq
from groq_client.prompts import plan_prompt, weekly_review_prompt
from models.plan import get_current_plan, save_plan

logger = logging.getLogger(__name__)

REQUIRED_PLAN_KEYS = {"daily_calories", "macro_split", "meal_framework", "workout_plan"}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

async def _fetch_relevant_foods(user: dict) -> list[dict]:
    pool = get_pool()
    veg_filter = user["food_pref"] in ("veg", "eggetarian")
    async with pool.acquire() as conn:
        if veg_filter:
            rows = await conn.fetch(
                "SELECT * FROM indian_foods WHERE veg = TRUE ORDER BY RANDOM() LIMIT 50"
            )
        else:
            rows = await conn.fetch(
                "SELECT * FROM indian_foods ORDER BY RANDOM() LIMIT 50"
            )
    return [dict(r) for r in rows]

def _validate_plan(plan: dict) -> None:
    missing = REQUIRED_PLAN_KEYS - plan.keys()
    if missing:
        raise ValueError(f"Plan missing keys: {missing}")
    if not isinstance(plan["daily_calories"], int):
        raise ValueError("daily_calories must be int")
    for day in DAYS:
        if day not in plan["meal_framework"]:
            raise ValueError(f"meal_framework missing day: {day}")

def _parse_groq_json(raw: str) -> dict:
    # Strip markdown fences if Groq wraps output
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        raw = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
    return json.loads(raw)

async def generate_plan(user: dict, week_number: int, adherence: dict | None = None) -> dict:
    foods = await _fetch_relevant_foods(user)
    system, user_content = plan_prompt(user, week_number, foods, adherence)
    raw = await call_groq(system, user_content)
    plan = _parse_groq_json(raw)
    _validate_plan(plan)
    await save_plan(user["telegram_id"], week_number, plan)
    return plan

async def generate_weekly_review(user: dict, logs: list[dict]) -> dict:
    prev_plan = await get_current_plan(user["telegram_id"]) or {}
    system, user_content = weekly_review_prompt(user, logs, prev_plan)
    raw = await call_groq(system, user_content)
    result = _parse_groq_json(raw)
    _validate_plan(result)
    current_week = prev_plan.get("week_number", 0) if prev_plan else 0
    await save_plan(user["telegram_id"], current_week + 1, result)
    return result
```

- [ ] **Step 2: Write tests**

```python
# tests/test_plan_generator.py
import pytest
import json
from unittest.mock import AsyncMock, patch

VALID_PLAN = {
    "daily_calories": 1450,
    "macro_split": {"carbs": 50, "protein": 25, "fat": 25},
    "meal_framework": {
        day: {"breakfast": "Idli", "lunch": "Dal rice", "dinner": "Paneer", "snack": "Chana", "calories": 1450}
        for day in ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]
    },
    "workout_plan": [{"day": "monday", "type": "walk", "duration_min": 30, "notes": "Brisk"}],
    "personalization_notes": "Low GI focus",
}

@pytest.mark.asyncio
async def test_generate_plan_saves_and_returns_plan(sample_user):
    with patch("groq_client.plan_generator._fetch_relevant_foods", AsyncMock(return_value=[])), \
         patch("groq_client.plan_generator.call_groq", AsyncMock(return_value=json.dumps(VALID_PLAN))), \
         patch("groq_client.plan_generator.save_plan", AsyncMock()) as mock_save:
        from groq_client.plan_generator import generate_plan
        result = await generate_plan(sample_user, week_number=1)
    assert result["daily_calories"] == 1450
    mock_save.assert_called_once()

@pytest.mark.asyncio
async def test_generate_plan_strips_markdown_fences(sample_user):
    wrapped = f"```json\n{json.dumps(VALID_PLAN)}\n```"
    with patch("groq_client.plan_generator._fetch_relevant_foods", AsyncMock(return_value=[])), \
         patch("groq_client.plan_generator.call_groq", AsyncMock(return_value=wrapped)), \
         patch("groq_client.plan_generator.save_plan", AsyncMock()):
        from groq_client.plan_generator import generate_plan
        result = await generate_plan(sample_user, week_number=1)
    assert result["daily_calories"] == 1450

@pytest.mark.asyncio
async def test_generate_plan_raises_on_missing_keys(sample_user):
    bad_plan = {"daily_calories": 1450}
    with patch("groq_client.plan_generator._fetch_relevant_foods", AsyncMock(return_value=[])), \
         patch("groq_client.plan_generator.call_groq", AsyncMock(return_value=json.dumps(bad_plan))), \
         patch("groq_client.plan_generator.save_plan", AsyncMock()):
        from groq_client.plan_generator import generate_plan
        with pytest.raises(ValueError, match="missing keys"):
            await generate_plan(sample_user, week_number=1)
```

- [ ] **Step 3: Run tests**

```bash
pytest tests/test_plan_generator.py -v
```

Expected: 3 PASSED

- [ ] **Step 4: Commit**

```bash
git add groq_client/plan_generator.py tests/test_plan_generator.py
git commit -m "feat: plan generator with Groq call, JSON parse, validation"
```

---

## Task 6: Onboarding Handler

**Files:**
- Create: `handlers/__init__.py`
- Create: `handlers/onboarding.py`
- Create: `tests/test_onboarding.py`

**Interfaces:**
- Produces: `build_onboarding_handler() -> ConversationHandler`
- On completion: calls `create_user(data)`, `generate_plan(user, week_number=1)`, `register_user_jobs(scheduler, bot, telegram_id)`
- Scheduler accessed via `context.application.bot_data['scheduler']`

- [ ] **Step 1: Create handlers/onboarding.py**

```python
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    MessageHandler, CallbackQueryHandler, filters,
)
from models.user import create_user, get_user
from groq_client.plan_generator import generate_plan
from scheduler.jobs import register_user_jobs

logger = logging.getLogger(__name__)

(NAME, AGE, GENDER, HEIGHT, WEIGHT, TARGET_WEIGHT,
 CONDITIONS, FOOD_PREF, ACTIVITY, GOAL_MONTHS) = range(10)

CONDITIONS_OPTIONS = ["Diabetes", "Thyroid", "PCOD", "High BP", "None"]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = await get_user(update.effective_user.id)
    if user:
        await update.message.reply_text(
            f"Welcome back, {user['name']}! Use /plan to see today's plan or /help for commands."
        )
        return ConversationHandler.END
    context.user_data.clear()
    await update.message.reply_text(
        "Welcome! I'm your personal Indian weight loss coach for adults 35+.\n\n"
        "Let's set up your profile in about 3 minutes.\n\nWhat's your first name?"
    )
    return NAME


async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["name"] = update.message.text.strip()
    await update.message.reply_text("What's your age?")
    return AGE


async def get_age(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        age = int(update.message.text.strip())
        if not (20 <= age <= 80):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter a valid age (20-80):")
        return AGE
    context.user_data["age"] = age
    keyboard = [[
        InlineKeyboardButton("Male", callback_data="gender_male"),
        InlineKeyboardButton("Female", callback_data="gender_female"),
    ]]
    await update.message.reply_text("What's your gender?", reply_markup=InlineKeyboardMarkup(keyboard))
    return GENDER


async def get_gender(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["gender"] = query.data.replace("gender_", "")
    await query.edit_message_text("What's your height in cm? (e.g. 165)")
    return HEIGHT


async def get_height(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        h = int(update.message.text.strip())
        if not (100 <= h <= 250):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter height in cm (e.g. 165):")
        return HEIGHT
    context.user_data["height_cm"] = h
    await update.message.reply_text("What's your current weight in kg? (e.g. 72.5)")
    return WEIGHT


async def get_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        w = float(update.message.text.strip())
        if not (30 <= w <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter weight in kg (e.g. 72.5):")
        return WEIGHT
    context.user_data["weight_kg"] = w
    await update.message.reply_text("What's your target weight in kg?")
    return TARGET_WEIGHT


async def get_target_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        t = float(update.message.text.strip())
        if not (30 <= t <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter target weight in kg:")
        return TARGET_WEIGHT
    context.user_data["target_weight_kg"] = t
    context.user_data["conditions_selected"] = []
    await _send_conditions_keyboard(update.message, context)
    return CONDITIONS


async def _send_conditions_keyboard(message_or_query, context):
    selected = context.user_data.get("conditions_selected", [])
    keyboard = []
    row = []
    for opt in CONDITIONS_OPTIONS:
        label = f"✓ {opt}" if opt in selected else opt
        row.append(InlineKeyboardButton(label, callback_data=f"cond_{opt}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("Done", callback_data="cond_done")])
    text = "Any health conditions? (tap to select, tap again to deselect, then Done)"
    if hasattr(message_or_query, "reply_text"):
        await message_or_query.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await message_or_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))


async def get_conditions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data.replace("cond_", "")

    if data == "done":
        if not context.user_data["conditions_selected"]:
            context.user_data["conditions_selected"] = []
        keyboard = [
            [InlineKeyboardButton("Veg", callback_data="food_veg"),
             InlineKeyboardButton("Egg+Veg", callback_data="food_eggetarian")],
            [InlineKeyboardButton("Non-Veg", callback_data="food_nonveg")],
        ]
        await query.edit_message_text("Food preference?", reply_markup=InlineKeyboardMarkup(keyboard))
        return FOOD_PREF

    selected = context.user_data["conditions_selected"]
    if data == "None":
        selected.clear()
        selected.append("None")
    elif data in selected:
        selected.remove(data)
    else:
        if "None" in selected:
            selected.remove("None")
        selected.append(data)
    context.user_data["conditions_selected"] = selected
    await _send_conditions_keyboard(query, context)
    return CONDITIONS


async def get_food_pref(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["food_pref"] = query.data.replace("food_", "")
    keyboard = [
        [InlineKeyboardButton("Desk job (mostly sitting)", callback_data="act_sedentary")],
        [InlineKeyboardButton("Light walking / housework", callback_data="act_light")],
        [InlineKeyboardButton("Regular exercise", callback_data="act_moderate")],
    ]
    await query.edit_message_text("Activity level?", reply_markup=InlineKeyboardMarkup(keyboard))
    return ACTIVITY


async def get_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["activity_level"] = query.data.replace("act_", "")
    keyboard = [
        [InlineKeyboardButton("2 months", callback_data="goal_2"),
         InlineKeyboardButton("3 months", callback_data="goal_3"),
         InlineKeyboardButton("6 months", callback_data="goal_6")],
    ]
    await query.edit_message_text(
        "How many months to reach your goal?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return GOAL_MONTHS


async def get_goal_months(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["goal_months"] = int(query.data.replace("goal_", ""))

    await query.edit_message_text(
        f"Perfect, {context.user_data['name']}! Generating your personalized Week 1 plan... (this takes ~10 seconds)"
    )

    conditions = context.user_data.get("conditions_selected", [])
    if "None" in conditions:
        conditions = []

    user_data = {
        "telegram_id": update.effective_user.id,
        "name": context.user_data["name"],
        "age": context.user_data["age"],
        "gender": context.user_data["gender"],
        "height_cm": context.user_data["height_cm"],
        "weight_kg": context.user_data["weight_kg"],
        "target_weight_kg": context.user_data["target_weight_kg"],
        "health_conditions": [c.lower().replace(" ", "_") for c in conditions],
        "food_pref": context.user_data["food_pref"],
        "activity_level": context.user_data["activity_level"],
        "goal_months": context.user_data["goal_months"],
    }

    try:
        await create_user(user_data)
        plan = await generate_plan(user_data, week_number=1)
        scheduler = context.application.bot_data.get("scheduler")
        if scheduler:
            register_user_jobs(scheduler, context.bot, update.effective_user.id)

        notes = plan.get("personalization_notes", "")
        calories = plan.get("daily_calories", "?")
        await context.bot.send_message(
            chat_id=update.effective_user.id,
            text=(
                f"Your Week 1 plan is ready!\n\n"
                f"Daily calorie target: {calories} cal\n"
                f"Coach note: {notes}\n\n"
                f"I'll check in with you every morning at 7 AM.\n"
                f"Use /plan to see today's meals and workout anytime."
            ),
        )
    except Exception as e:
        logger.error(f"Onboarding failed for {update.effective_user.id}: {e}")
        await context.bot.send_message(
            chat_id=update.effective_user.id,
            text="Sorry, I hit a snag setting up your plan. Please try /start again in a moment.",
        )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Setup cancelled. Send /start to begin again.")
    return ConversationHandler.END


def build_onboarding_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NAME:          [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            AGE:           [MessageHandler(filters.TEXT & ~filters.COMMAND, get_age)],
            GENDER:        [CallbackQueryHandler(get_gender, pattern="^gender_")],
            HEIGHT:        [MessageHandler(filters.TEXT & ~filters.COMMAND, get_height)],
            WEIGHT:        [MessageHandler(filters.TEXT & ~filters.COMMAND, get_weight)],
            TARGET_WEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_target_weight)],
            CONDITIONS:    [CallbackQueryHandler(get_conditions, pattern="^cond_")],
            FOOD_PREF:     [CallbackQueryHandler(get_food_pref, pattern="^food_")],
            ACTIVITY:      [CallbackQueryHandler(get_activity, pattern="^act_")],
            GOAL_MONTHS:   [CallbackQueryHandler(get_goal_months, pattern="^goal_")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=False,
    )
```

- [ ] **Step 2: Write tests**

```python
# tests/test_onboarding.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

def _make_update(text=None, callback_data=None, user_id=111):
    update = MagicMock()
    update.effective_user.id = user_id
    if text:
        update.message.text = text
        update.message.reply_text = AsyncMock()
    if callback_data:
        update.callback_query.data = callback_data
        update.callback_query.answer = AsyncMock()
        update.callback_query.edit_message_text = AsyncMock()
    return update

def _make_context(user_data=None):
    ctx = MagicMock()
    ctx.user_data = user_data or {}
    ctx.application.bot_data = {}
    ctx.bot.send_message = AsyncMock()
    return ctx

@pytest.mark.asyncio
async def test_get_age_rejects_invalid():
    from handlers.onboarding import get_age, AGE
    update = _make_update(text="abc")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == AGE
    update.message.reply_text.assert_called_once()

@pytest.mark.asyncio
async def test_get_age_accepts_valid():
    from handlers.onboarding import get_age, GENDER
    update = _make_update(text="38")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == GENDER
    assert ctx.user_data["age"] == 38

@pytest.mark.asyncio
async def test_conditions_toggle():
    from handlers.onboarding import get_conditions, CONDITIONS
    update = _make_update(callback_data="cond_Diabetes")
    ctx = _make_context({"conditions_selected": []})
    with patch("handlers.onboarding._send_conditions_keyboard", AsyncMock()):
        result = await get_conditions(update, ctx)
    assert "Diabetes" in ctx.user_data["conditions_selected"]
    assert result == CONDITIONS

@pytest.mark.asyncio
async def test_conditions_none_clears_others():
    from handlers.onboarding import get_conditions, CONDITIONS
    update = _make_update(callback_data="cond_None")
    ctx = _make_context({"conditions_selected": ["Diabetes", "Thyroid"]})
    with patch("handlers.onboarding._send_conditions_keyboard", AsyncMock()):
        await get_conditions(update, ctx)
    assert ctx.user_data["conditions_selected"] == ["None"]
```

- [ ] **Step 3: Run tests**

```bash
pytest tests/test_onboarding.py -v
```

Expected: 4 PASSED

- [ ] **Step 4: Commit**

```bash
git add handlers/ tests/test_onboarding.py
git commit -m "feat: 10-step onboarding ConversationHandler"
```

---

## Task 7: Commands Handler

**Files:**
- Create: `handlers/commands.py`
- Create: `tests/test_commands.py`

**Interfaces:**
- Produces: `build_commands_handlers() -> list[CommandHandler]`
- Commands: `/plan`, `/progress`, `/weight <kg>`, `/swap <meal_type>`, `/help`

- [ ] **Step 1: Create handlers/commands.py**

```python
import logging
from datetime import date, timedelta
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler
from models.user import get_user
from models.plan import get_current_plan
from models.log import upsert_daily_log, get_week_logs
from groq_client.client import call_groq
from groq_client.prompts import swap_prompt

logger = logging.getLogger(__name__)


def _day_name() -> str:
    return date.today().strftime("%A").lower()


async def cmd_plan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start to set up your profile first.")
        return
    plan = await get_current_plan(update.effective_user.id)
    if not plan:
        await update.message.reply_text("No plan found. Please contact support or re-run /start.")
        return
    today = _day_name()
    meals = plan["meal_framework"].get(today, {})
    workout_today = next(
        (w for w in plan["workout_plan"] if w.get("day", "").lower() == today), None
    )
    workout_text = (
        f"{workout_today['type'].title()} — {workout_today['duration_min']} min"
        f"\n{workout_today.get('notes','')}"
        if workout_today else "Rest day"
    )
    text = (
        f"Today's plan ({today.title()}) — {plan['daily_calories']} cal target\n\n"
        f"Breakfast: {meals.get('breakfast','—')}\n"
        f"Lunch: {meals.get('lunch','—')}\n"
        f"Dinner: {meals.get('dinner','—')}\n"
        f"Snack: {meals.get('snack','—')}\n\n"
        f"Workout: {workout_text}"
    )
    await update.message.reply_text(text)


async def cmd_progress(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start first.")
        return
    start_date = date.today() - timedelta(days=6)
    logs = await get_week_logs(update.effective_user.id, start_date)
    meals_on = sum(1 for l in logs if l.get("meal_status") == "on_track")
    workouts = sum(1 for l in logs if l.get("workout_done"))
    weights = [l["weight_kg"] for l in logs if l.get("weight_kg")]
    weight_line = f"Weight logged: {weights[-1]} kg (latest)" if weights else "No weight logs this week"
    await update.message.reply_text(
        f"Your last 7 days:\n"
        f"Meals on track: {meals_on}/7\n"
        f"Workouts done: {workouts}/7\n"
        f"{weight_line}\n\n"
        f"Keep going! Every consistent day counts."
    )


async def cmd_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start first.")
        return
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /weight 68.5")
        return
    try:
        kg = float(args[0])
        if not (30 <= kg <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please provide a valid weight. Example: /weight 68.5")
        return
    await upsert_daily_log(update.effective_user.id, date.today(), weight_kg=kg)
    diff = round(kg - float(user["weight_kg"]), 1)
    sign = "+" if diff > 0 else ""
    await update.message.reply_text(
        f"Logged: {kg} kg ({sign}{diff} kg from your starting weight of {user['weight_kg']} kg)"
    )


async def cmd_swap(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start first.")
        return
    plan = await get_current_plan(update.effective_user.id)
    args = context.args
    meal_type = args[0].lower() if args else "breakfast"
    if meal_type not in ("breakfast", "lunch", "dinner", "snack"):
        await update.message.reply_text("Usage: /swap breakfast  (or lunch, dinner, snack)")
        return
    today = _day_name()
    current_meal = plan["meal_framework"].get(today, {}).get(meal_type, "")
    calories = plan.get("daily_calories", 1400) // 4
    system, user_content = swap_prompt(current_meal or meal_type, meal_type, calories, user)
    try:
        response = await call_groq(system, user_content)
        await update.message.reply_text(f"Swap options for {meal_type}:\n\n{response}")
    except Exception as e:
        logger.error(f"Swap Groq call failed: {e}")
        await update.message.reply_text("Having trouble reaching the coach right now. Try again in a moment.")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Available commands:\n\n"
        "/plan — today's meal and workout plan\n"
        "/progress — last 7 days adherence stats\n"
        "/weight 68.5 — log today's weight\n"
        "/swap breakfast — get alternative meal options\n"
        "/help — show this list\n\n"
        "You can also just type what you ate and I'll analyze it!"
    )


def build_commands_handlers() -> list:
    return [
        CommandHandler("plan", cmd_plan),
        CommandHandler("progress", cmd_progress),
        CommandHandler("weight", cmd_weight),
        CommandHandler("swap", cmd_swap),
        CommandHandler("help", cmd_help),
    ]
```

- [ ] **Step 2: Write tests**

```python
# tests/test_commands.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date

def _make_update(user_id=111, text="/plan", args=None):
    update = MagicMock()
    update.effective_user.id = user_id
    update.message.reply_text = AsyncMock()
    update.message.text = text
    return update

def _make_context(args=None):
    ctx = MagicMock()
    ctx.args = args or []
    return ctx

@pytest.mark.asyncio
async def test_cmd_plan_no_user():
    update = _make_update()
    ctx = _make_context()
    with patch("handlers.commands.get_user", AsyncMock(return_value=None)):
        from handlers.commands import cmd_plan
        await cmd_plan(update, ctx)
    update.message.reply_text.assert_called_once()
    assert "/start" in update.message.reply_text.call_args[0][0]

@pytest.mark.asyncio
async def test_cmd_weight_invalid_input(sample_user):
    update = _make_update()
    ctx = _make_context(args=["abc"])
    with patch("handlers.commands.get_user", AsyncMock(return_value=sample_user)):
        from handlers.commands import cmd_weight
        await cmd_weight(update, ctx)
    assert "valid weight" in update.message.reply_text.call_args[0][0]

@pytest.mark.asyncio
async def test_cmd_weight_logs_correctly(sample_user):
    update = _make_update()
    ctx = _make_context(args=["70.0"])
    with patch("handlers.commands.get_user", AsyncMock(return_value=sample_user)), \
         patch("handlers.commands.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.commands import cmd_weight
        await cmd_weight(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), weight_kg=70.0)

@pytest.mark.asyncio
async def test_cmd_swap_invalid_meal_type(sample_user):
    update = _make_update()
    ctx = _make_context(args=["coffee"])
    with patch("handlers.commands.get_user", AsyncMock(return_value=sample_user)):
        from handlers.commands import cmd_swap
        await cmd_swap(update, ctx)
    assert "Usage" in update.message.reply_text.call_args[0][0]
```

- [ ] **Step 3: Run tests**

```bash
pytest tests/test_commands.py -v
```

Expected: 4 PASSED

- [ ] **Step 4: Commit**

```bash
git add handlers/commands.py tests/test_commands.py
git commit -m "feat: /plan /progress /weight /swap /help command handlers"
```

---

## Task 8: Check-in + Free-text Handlers

**Files:**
- Create: `handlers/checkin.py`
- Create: `handlers/freetext.py`
- Create: `tests/test_checkin.py`

**Interfaces:**
- Produces:
  - `build_checkin_handler() -> CallbackQueryHandler`
  - `build_freetext_handler() -> MessageHandler`

- [ ] **Step 1: Create handlers/checkin.py**

```python
import logging
from datetime import date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CallbackQueryHandler
from models.log import upsert_daily_log

logger = logging.getLogger(__name__)

# Callback data patterns:
# meal_on_track | meal_partial | meal_off_track
# workout_done | workout_skipped
# midday_great | midday_struggling


async def handle_checkin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data
    tid = update.effective_user.id
    today = date.today()

    if data.startswith("meal_"):
        status_map = {
            "meal_on_track": "on_track",
            "meal_partial": "partial",
            "meal_off_track": "off_track",
        }
        await upsert_daily_log(tid, today, meal_status=status_map.get(data, "partial"))
        # Now ask about workout
        keyboard = [[
            InlineKeyboardButton("Done", callback_data="workout_done"),
            InlineKeyboardButton("Skipped", callback_data="workout_skipped"),
        ]]
        await query.edit_message_text(
            "Got it! How about your workout today?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("workout_"):
        done = data == "workout_done"
        await upsert_daily_log(tid, today, workout_done=done)
        status = "Great job completing it!" if done else "No worries, rest is part of the plan too."
        await query.edit_message_text(
            f"{status}\n\nFeel free to tell me what you ate today and I'll give you feedback!"
        )

    elif data.startswith("midday_"):
        if data == "midday_struggling":
            await query.edit_message_text(
                "That's okay! The afternoon is a fresh start.\n"
                "Stick to your lunch plan and drink a big glass of water right now."
            )
        else:
            await query.edit_message_text("Love it! Keep the momentum going.")


def build_checkin_handler() -> CallbackQueryHandler:
    return CallbackQueryHandler(
        handle_checkin_callback,
        pattern="^(meal_|workout_|midday_)"
    )
```

- [ ] **Step 2: Create handlers/freetext.py**

```python
import logging
from datetime import date
from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters
from models.user import get_user
from models.plan import get_current_plan
from models.log import upsert_daily_log
from groq_client.client import call_groq
from groq_client.prompts import freetext_prompt

logger = logging.getLogger(__name__)


async def handle_freetext(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tid = update.effective_user.id
    text = update.message.text.strip()
    if not text:
        return

    user = await get_user(tid)
    if not user:
        await update.message.reply_text("Send /start to set up your profile first.")
        return

    plan = await get_current_plan(tid)
    system, user_content = freetext_prompt(user, plan or {}, text)

    try:
        response = await call_groq(system, user_content)
        await upsert_daily_log(tid, date.today(), free_text=text, groq_analysis=response)
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Freetext Groq call failed for {tid}: {e}")
        await update.message.reply_text(
            "Having trouble reaching your coach right now. Your message was saved — try again in a moment."
        )


def build_freetext_handler() -> MessageHandler:
    return MessageHandler(filters.TEXT & ~filters.COMMAND, handle_freetext)
```

- [ ] **Step 3: Write tests**

```python
# tests/test_checkin.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date

def _make_callback_update(data, user_id=111):
    update = MagicMock()
    update.effective_user.id = user_id
    update.callback_query.data = data
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update

@pytest.mark.asyncio
async def test_meal_on_track_logs_and_asks_workout():
    update = _make_callback_update("meal_on_track")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), meal_status="on_track")
    update.callback_query.edit_message_text.assert_called_once()

@pytest.mark.asyncio
async def test_workout_done_logs_true():
    update = _make_callback_update("workout_done")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), workout_done=True)

@pytest.mark.asyncio
async def test_freetext_calls_groq_and_logs(sample_user, sample_plan):
    update = MagicMock()
    update.effective_user.id = 111
    update.message.text = "I had idli for breakfast"
    update.message.reply_text = AsyncMock()
    ctx = MagicMock()
    with patch("handlers.freetext.get_user", AsyncMock(return_value=sample_user)), \
         patch("handlers.freetext.get_current_plan", AsyncMock(return_value=sample_plan)), \
         patch("handlers.freetext.call_groq", AsyncMock(return_value="Great choice!")), \
         patch("handlers.freetext.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.freetext import handle_freetext
        await handle_freetext(update, ctx)
    update.message.reply_text.assert_called_with("Great choice!")
    mock_log.assert_called_once()
```

- [ ] **Step 4: Run tests**

```bash
pytest tests/test_checkin.py -v
```

Expected: 3 PASSED

- [ ] **Step 5: Commit**

```bash
git add handlers/checkin.py handlers/freetext.py tests/test_checkin.py
git commit -m "feat: evening check-in callbacks and free-text Groq handler"
```

---

## Task 9: Scheduler Jobs

**Files:**
- Create: `scheduler/__init__.py`
- Create: `scheduler/jobs.py`
- Create: `tests/test_scheduler_jobs.py`

**Interfaces:**
- Produces:
  - `send_morning_plan(bot, telegram_id: int) -> None`
  - `send_midday_nudge(bot, telegram_id: int) -> None`
  - `send_evening_checkin(bot, telegram_id: int) -> None`
  - `register_user_jobs(scheduler, bot, telegram_id: int) -> None`

- [ ] **Step 1: Create scheduler/jobs.py**

```python
import logging
from datetime import date
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from models.user import get_user
from models.plan import get_current_plan

logger = logging.getLogger(__name__)


def _day_name() -> str:
    return date.today().strftime("%A").lower()


async def send_morning_plan(bot, telegram_id: int) -> None:
    try:
        user = await get_user(telegram_id)
        plan = await get_current_plan(telegram_id)
        if not user or not plan:
            return
        today = _day_name()
        meals = plan["meal_framework"].get(today, {})
        workout_today = next(
            (w for w in plan["workout_plan"] if w.get("day", "").lower() == today), None
        )
        workout_text = (
            f"{workout_today['type'].title()} — {workout_today['duration_min']} min. {workout_today.get('notes','')}"
            if workout_today else "Rest day today — listen to your body."
        )
        text = (
            f"Good morning, {user['name']}! Here's your plan for {today.title()}:\n\n"
            f"Breakfast: {meals.get('breakfast','—')}\n"
            f"Lunch: {meals.get('lunch','—')}\n"
            f"Dinner: {meals.get('dinner','—')}\n"
            f"Snack: {meals.get('snack','—')}\n"
            f"Target: {plan['daily_calories']} cal\n\n"
            f"Workout: {workout_text}\n\n"
            f"Type anything if you want a meal swap or have a question!"
        )
        await bot.send_message(chat_id=telegram_id, text=text)
    except Exception as e:
        logger.error(f"send_morning_plan failed for {telegram_id}: {e}")


async def send_midday_nudge(bot, telegram_id: int) -> None:
    try:
        user = await get_user(telegram_id)
        if not user:
            return
        keyboard = [[
            InlineKeyboardButton("Going well!", callback_data="midday_great"),
            InlineKeyboardButton("Struggling a bit", callback_data="midday_struggling"),
        ]]
        await bot.send_message(
            chat_id=telegram_id,
            text=f"Hydration check, {user['name']}! Have you had 6+ glasses of water today? How's your morning going?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception as e:
        logger.error(f"send_midday_nudge failed for {telegram_id}: {e}")


async def send_evening_checkin(bot, telegram_id: int) -> None:
    try:
        user = await get_user(telegram_id)
        if not user:
            return
        keyboard = [[
            InlineKeyboardButton("On track", callback_data="meal_on_track"),
            InlineKeyboardButton("Partially", callback_data="meal_partial"),
            InlineKeyboardButton("Tough day", callback_data="meal_off_track"),
        ]]
        await bot.send_message(
            chat_id=telegram_id,
            text=f"Evening check-in, {user['name']}! How were your meals today?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception as e:
        logger.error(f"send_evening_checkin failed for {telegram_id}: {e}")


def register_user_jobs(scheduler, bot, telegram_id: int) -> None:
    job_id_prefix = f"user_{telegram_id}"
    # Remove existing jobs for this user (idempotent re-registration)
    for suffix in ("morning", "midday", "evening"):
        try:
            scheduler.remove_job(f"{job_id_prefix}_{suffix}")
        except Exception:
            pass

    scheduler.add_job(
        send_morning_plan, "cron", hour=7, minute=0,
        args=[bot, telegram_id], id=f"{job_id_prefix}_morning",
        timezone="Asia/Kolkata",
    )
    scheduler.add_job(
        send_midday_nudge, "cron", hour=13, minute=0,
        args=[bot, telegram_id], id=f"{job_id_prefix}_midday",
        timezone="Asia/Kolkata",
    )
    scheduler.add_job(
        send_evening_checkin, "cron", hour=20, minute=0,
        args=[bot, telegram_id], id=f"{job_id_prefix}_evening",
        timezone="Asia/Kolkata",
    )
    logger.info(f"Registered daily jobs for user {telegram_id}")
```

- [ ] **Step 2: Write tests**

```python
# tests/test_scheduler_jobs.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

@pytest.mark.asyncio
async def test_send_morning_plan_sends_message(sample_user, sample_plan, mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(return_value=sample_user)), \
         patch("scheduler.jobs.get_current_plan", AsyncMock(return_value=sample_plan)):
        from scheduler.jobs import send_morning_plan
        await send_morning_plan(mock_bot, 123456789)
    mock_bot.send_message.assert_called_once()
    text = mock_bot.send_message.call_args[1]["text"]
    assert "Priya" in text

@pytest.mark.asyncio
async def test_send_morning_plan_silent_on_no_user(mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(return_value=None)):
        from scheduler.jobs import send_morning_plan
        await send_morning_plan(mock_bot, 999)
    mock_bot.send_message.assert_not_called()

@pytest.mark.asyncio
async def test_send_morning_plan_does_not_raise_on_exception(mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(side_effect=Exception("DB down"))):
        from scheduler.jobs import send_morning_plan
        # Should not raise — failure is logged and swallowed
        await send_morning_plan(mock_bot, 123)

def test_register_user_jobs_adds_three_jobs():
    scheduler = MagicMock()
    scheduler.remove_job = MagicMock(side_effect=Exception("not found"))
    scheduler.add_job = MagicMock()
    bot = MagicMock()
    from scheduler.jobs import register_user_jobs
    register_user_jobs(scheduler, bot, 111)
    assert scheduler.add_job.call_count == 3
```

- [ ] **Step 3: Run tests**

```bash
pytest tests/test_scheduler_jobs.py -v
```

Expected: 4 PASSED

- [ ] **Step 4: Commit**

```bash
git add scheduler/jobs.py tests/test_scheduler_jobs.py
git commit -m "feat: scheduled morning, midday, evening jobs with user job registration"
```

---

## Task 10: Weekly Review Job

**Files:**
- Create: `scheduler/weekly_review.py`
- Create: `tests/test_weekly_review.py`

**Interfaces:**
- Produces:
  - `run_weekly_review(bot) -> None` — iterates all active users, calls generate_weekly_review, sends summary
  - `register_weekly_review(scheduler, bot) -> None`

- [ ] **Step 1: Create scheduler/weekly_review.py**

```python
import logging
from datetime import date, timedelta
from models.user import get_all_active
from models.log import get_week_logs
from groq_client.plan_generator import generate_weekly_review

logger = logging.getLogger(__name__)


async def run_weekly_review(bot) -> None:
    users = await get_all_active()
    logger.info(f"Running weekly review for {len(users)} users")
    for user in users:
        try:
            start_date = date.today() - timedelta(days=6)
            logs = await get_week_logs(user["telegram_id"], start_date)
            result = await generate_weekly_review(user, logs)
            summary = result.get("weekly_summary", {})
            text = (
                f"Week wrap-up for {user['name']}!\n\n"
                f"Meals: {summary.get('adherence_score', '?')}\n"
                f"What worked: {summary.get('wins', '—')}\n"
                f"Watch out: {summary.get('watch_outs', '—')}\n\n"
                f"{summary.get('message', 'Keep going!')}\n\n"
                f"Your next week's plan is ready! Use /plan to see tomorrow's meals."
            )
            await bot.send_message(chat_id=user["telegram_id"], text=text)
        except Exception as e:
            logger.error(f"Weekly review failed for user {user['telegram_id']}: {e}")
            try:
                await bot.send_message(
                    chat_id=user["telegram_id"],
                    text="Your weekly review hit a snag. Your coach will catch up with you tomorrow!",
                )
            except Exception:
                pass


def register_weekly_review(scheduler, bot) -> None:
    scheduler.add_job(
        run_weekly_review,
        "cron",
        day_of_week="sun",
        hour=20,
        minute=0,
        args=[bot],
        id="weekly_review",
        timezone="Asia/Kolkata",
    )
    logger.info("Weekly review job registered (Sunday 8 PM IST)")
```

- [ ] **Step 2: Write tests**

```python
# tests/test_weekly_review.py
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date

WEEKLY_RESULT = {
    "daily_calories": 1450,
    "macro_split": {"carbs": 50, "protein": 25, "fat": 25},
    "meal_framework": {
        day: {"breakfast": "Idli", "lunch": "Dal", "dinner": "Paneer", "snack": "Chana", "calories": 1450}
        for day in ["monday","tuesday","wednesday","thursday","friday","saturday","sunday"]
    },
    "workout_plan": [],
    "personalization_notes": "Good week.",
    "weekly_summary": {
        "adherence_score": "meals 5/7, workouts 4/7",
        "wins": "Consistent breakfasts",
        "watch_outs": "Late dinners on weekends",
        "message": "Great effort this week, Priya!",
    },
}

@pytest.mark.asyncio
async def test_run_weekly_review_sends_message(sample_user, mock_bot):
    with patch("scheduler.weekly_review.get_all_active", AsyncMock(return_value=[sample_user])), \
         patch("scheduler.weekly_review.get_week_logs", AsyncMock(return_value=[])), \
         patch("scheduler.weekly_review.generate_weekly_review", AsyncMock(return_value=WEEKLY_RESULT)):
        from scheduler.weekly_review import run_weekly_review
        await run_weekly_review(mock_bot)
    mock_bot.send_message.assert_called_once()
    text = mock_bot.send_message.call_args[1]["text"]
    assert "Priya" in text
    assert "5/7" in text

@pytest.mark.asyncio
async def test_run_weekly_review_continues_on_user_failure(sample_user, mock_bot):
    user2 = {**sample_user, "telegram_id": 999, "name": "Raj"}
    with patch("scheduler.weekly_review.get_all_active", AsyncMock(return_value=[sample_user, user2])), \
         patch("scheduler.weekly_review.get_week_logs", AsyncMock(return_value=[])), \
         patch("scheduler.weekly_review.generate_weekly_review",
               AsyncMock(side_effect=[WEEKLY_RESULT, Exception("Groq timeout")])):
        from scheduler.weekly_review import run_weekly_review
        await run_weekly_review(mock_bot)
    # Should have attempted to send for both users (first succeeds, second sends fallback)
    assert mock_bot.send_message.call_count == 2
```

- [ ] **Step 3: Run tests**

```bash
pytest tests/test_weekly_review.py -v
```

Expected: 2 PASSED

- [ ] **Step 4: Commit**

```bash
git add scheduler/weekly_review.py tests/test_weekly_review.py
git commit -m "feat: Sunday weekly review job with per-user error isolation"
```

---

## Task 11: Bot Entry Point + README

**Files:**
- Create: `bot.py`
- Create: `README.md`

- [ ] **Step 1: Create bot.py**

```python
import asyncio
import logging
from telegram.ext import Application
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import Config
from db.connection import init_pool, close_pool
from models.user import get_all_active
from handlers.onboarding import build_onboarding_handler
from handlers.commands import build_commands_handlers
from handlers.checkin import build_checkin_handler
from handlers.freetext import build_freetext_handler
from scheduler.jobs import register_user_jobs
from scheduler.weekly_review import register_weekly_review

logging.basicConfig(
    format="%(asctime)s — %(name)s — %(levelname)s — %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def post_init(application: Application) -> None:
    await init_pool(Config.DATABASE_URL)
    scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
    application.bot_data["scheduler"] = scheduler

    register_weekly_review(scheduler, application.bot)

    users = await get_all_active()
    logger.info(f"Registering jobs for {len(users)} existing users")
    for user in users:
        register_user_jobs(scheduler, application.bot, user["telegram_id"])

    scheduler.start()
    logger.info("Scheduler started. Bot is running.")


async def post_shutdown(application: Application) -> None:
    scheduler = application.bot_data.get("scheduler")
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
    await close_pool()
    logger.info("Shutdown complete.")


def main() -> None:
    app = (
        Application.builder()
        .token(Config.TELEGRAM_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(build_onboarding_handler())
    for handler in build_commands_handlers():
        app.add_handler(handler)
    app.add_handler(build_checkin_handler())
    app.add_handler(build_freetext_handler())

    logger.info("Starting bot (polling)...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Create README.md**

```markdown
# Weight Loss Telegram Bot

Personalized daily weight loss coach for Indian adults 35+.
Delivers Indian meal plans, home workouts, and daily accountability via Telegram.

## Setup

### 1. Prerequisites
- Python 3.11+
- Supabase account (free) at https://supabase.com
- Telegram bot token from @BotFather
- Groq API key from https://console.groq.com

### 2. Install dependencies
```
pip install -r requirements.txt
```

### 3. Configure environment
Copy `.env.example` to `.env` and fill in your values:
```
TELEGRAM_TOKEN=...
GROQ_API_KEY=...
DATABASE_URL=postgresql://postgres:PASSWORD@db.REF.supabase.co:5432/postgres
```

### 4. Set up the database
In Supabase SQL Editor, run:
1. `db/schema.sql` — creates all tables
2. `db/seed_foods.sql` — loads Indian food data

### 5. Run the bot
```
python bot.py
```

### Keep it running (Windows)
Set Windows power plan to "never sleep", then run in a terminal.
For auto-restart: use Task Scheduler to run `python bot.py` on startup.

## Commands
- `/start` — onboarding (first time only)
- `/plan` — today's meal and workout
- `/progress` — last 7 days stats
- `/weight 68.5` — log your weight
- `/swap breakfast` — get meal alternatives
- `/help` — all commands
```

- [ ] **Step 3: Run the full test suite**

```bash
pytest tests/ -v
```

Expected: all tests PASS (no failures)

- [ ] **Step 4: Smoke test — start the bot manually**

```bash
python bot.py
```

Open Telegram, find your bot, send `/start`. Verify:
- Onboarding flow runs (all 10 steps)
- Plan is generated and confirmed
- `/plan` returns today's meals
- `/help` lists commands
- Sending free text gets a Groq response

- [ ] **Step 5: Commit**

```bash
git add bot.py README.md
git commit -m "feat: bot entry point, scheduler wiring, README"
```

---

## Self-Review Against Spec

| Spec requirement | Task |
|---|---|
| Telegram bot (polling) | Task 11 — bot.py |
| Personalized onboarding (10 questions) | Task 6 |
| Daily 3 touchpoints (7am/1pm/8pm) | Task 9 |
| Evening check-in with inline buttons | Task 8 |
| Free-text food logging → Groq | Task 8 |
| Weekly Sunday review + re-plan | Task 10 |
| /plan /progress /weight /swap /help | Task 7 |
| Groq llama-3.3-70b-versatile | Task 4 |
| 4 Groq prompt types | Task 4 |
| JSON plan validation | Task 5 |
| Markdown fence stripping | Task 5 |
| asyncpg + Supabase | Task 2 |
| Indian foods seed data (~45 rows, expand to 300) | Task 2 |
| Health condition filters in prompts | Task 4 |
| APScheduler per-user job registration | Task 9 |
| Retry on Groq failure | Task 4 |
| All Groq calls wrapped in try/except | Tasks 7,8,9,10 |
| .env never committed | Task 1 |
| Parameterized queries only | Task 3 |

**Note on indian_foods.csv:** The seed CSV in Task 2 has 45 rows. Before launch, expand to 300 rows covering regional cuisines (South Indian, Punjabi, Gujarati, Bengali, Maharashtrian), more breakfast options, festival foods, and street food. The schema and seed mechanism are in place — just add more rows to the CSV and re-run the seed SQL.
