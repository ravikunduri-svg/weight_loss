# Design: Weight Loss Telegram Bot for Indian Adults 35+
# Date: 2026-08-25
# Status: Approved — ready for implementation planning

---

## Overview

A personalized daily weight loss coach delivered via Telegram bot, targeting Indian men and women aged 35+. The bot runs a structured 4-week rolling program: personalized meal plans (Indian cuisine), daily workouts (home-friendly), and three daily touchpoints (morning plan, midday nudge, evening check-in). Groq LLM (llama-3.3-70b-versatile) powers plan generation, meal swaps, free-text food logging analysis, and weekly re-calibration.

**Target users:** 10–50 friends and family (closed group)
**Hosting:** Local PC (Windows) + Supabase free PostgreSQL
**Stack:** Python, python-telegram-bot, Groq API (openai client), Supabase PostgreSQL, APScheduler

---

## Architecture

```
User (Telegram app)
    |
Telegram Bot API (polling)
    |
Bot Logic Layer (Python, async)
    |-- Onboarding Handler      — profile collection, plan generation trigger
    |-- Daily Scheduler         — APScheduler: morning / midday / evening jobs
    |-- Check-in Handler        — inline button responses, log adherence
    |-- Free-text Handler       — catch-all text -> Groq analysis
    |-- Commands Handler        — /plan, /progress, /swap, /help, /weight
    |
    |-- Groq Client             — openai-compatible, llama-3.3-70b-versatile
    |-- DB Layer (asyncpg)      — Supabase PostgreSQL
```

No web server. Single Python process with APScheduler in-process. Runs on Windows as a terminal process (or background via pythonw / Task Scheduler for always-on).

---

## Data Model

### users
```sql
CREATE TABLE users (
    telegram_id        BIGINT PRIMARY KEY,
    name               TEXT NOT NULL,
    age                INT NOT NULL,
    gender             TEXT NOT NULL,           -- male | female
    height_cm          INT NOT NULL,
    weight_kg          NUMERIC(5,1) NOT NULL,
    target_weight_kg   NUMERIC(5,1) NOT NULL,
    health_conditions  TEXT[] DEFAULT '{}',     -- diabetes | thyroid | pcod | bp
    food_pref          TEXT NOT NULL,           -- veg | eggetarian | nonveg
    activity_level     TEXT NOT NULL,           -- sedentary | light | moderate
    goal_months        INT NOT NULL,
    timezone           TEXT DEFAULT 'Asia/Kolkata',
    onboarded_at       TIMESTAMPTZ,
    active             BOOLEAN DEFAULT TRUE
);
```

### plans
```sql
CREATE TABLE plans (
    id                 SERIAL PRIMARY KEY,
    telegram_id        BIGINT REFERENCES users(telegram_id),
    week_number        INT NOT NULL,
    start_date         DATE NOT NULL,
    daily_calories     INT NOT NULL,
    macro_split        JSONB NOT NULL,     -- {carbs: 50, protein: 25, fat: 25}
    meal_framework     JSONB NOT NULL,     -- {monday: {breakfast, lunch, dinner, snack, calories}, ...}
    workout_plan       JSONB NOT NULL,     -- [{day, type, duration_min, notes}, ...]
    groq_notes         TEXT,
    created_at         TIMESTAMPTZ DEFAULT NOW()
);
```

### daily_logs
```sql
CREATE TABLE daily_logs (
    id                 SERIAL PRIMARY KEY,
    telegram_id        BIGINT REFERENCES users(telegram_id),
    log_date           DATE NOT NULL,
    meal_status        TEXT,              -- on_track | partial | off_track
    workout_done       BOOLEAN,
    free_text          TEXT,
    groq_analysis      TEXT,
    weight_kg          NUMERIC(5,1),      -- optional daily weigh-in
    logged_at          TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(telegram_id, log_date)
);
```

### indian_foods
```sql
CREATE TABLE indian_foods (
    id                 SERIAL PRIMARY KEY,
    name               TEXT NOT NULL,
    category           TEXT NOT NULL,     -- breakfast | lunch | dinner | snack
    calories_per_100g  INT NOT NULL,
    protein_g          NUMERIC(4,1),
    carbs_g            NUMERIC(4,1),
    fat_g              NUMERIC(4,1),
    veg                BOOLEAN DEFAULT TRUE,
    tags               TEXT[] DEFAULT '{}'  -- diabetic_friendly | high_fiber | etc.
);
```

**Key design decisions:**
- `meal_framework` and `workout_plan` as JSONB — maps directly to Groq output without rigid schema fighting flexible plans
- `health_conditions` as array — users can have multiple (diabetes + thyroid common in Indian 35+ women)
- One `plans` row per week — weekly review inserts new row, full history preserved
- `indian_foods` table grounds Groq suggestions in realistic Indian dishes (seeded with ~300 rows)

---

## User Flows

### Onboarding (one-time, ~3 minutes)
Bot uses ConversationHandler with inline buttons where possible:
1. Name (free text)
2. Age (free text)
3. Gender: [Male] [Female]
4. Height in cm (free text)
5. Current weight in kg (free text)
6. Target weight in kg (free text)
7. Health conditions: [Diabetes] [Thyroid] [PCOD] [High BP] [None] (multi-select via done button)
8. Food preference: [Veg] [Egg+Veg] [Non-Veg]
9. Activity level: [Desk job] [Light walking/housework] [Regular exercise]
10. Goal timeline: [2 months] [3 months] [6 months]

On completion: Groq call generates Week 1 plan. Bot sends summary and confirms 7 AM start.

### Daily Flow — 3 Touchpoints

**7:00 AM — Morning Plan**
Bot sends today's meals (with calorie targets) and workout. If user replies with "swap breakfast" or any text, free-text handler routes to Groq for a swap suggestion or question answer.

**1:00 PM — Midday Nudge**
Water reminder + quick mood/progress button: [Going well] [Struggling a bit]

**8:00 PM — Evening Check-in**
Two inline button sets:
- Meals: [On track] [Partially] [Off track]
- Workout: [Done] [Skipped]
Optional free-text: "Tell me what you actually ate" — routed to Groq for calorie estimation + coaching response. Stored in daily_logs.

### Weekly Review (Sunday 8:00 PM)
Scheduled job reads 7 days of daily_logs per user. Groq call generates:
- Adherence summary (meals + workouts)
- Pattern analysis (what worked, what didn't)
- Adjusted Week N+1 plan
- Personalized motivational message

Bot sends summary + new plan. Inserts new row in plans table.

### User Commands
- `/plan` — show current week's meal + workout plan
- `/progress` — weight trend, adherence stats
- `/weight 68.5` — log today's weight
- `/swap breakfast` — get an alternative breakfast
- `/help` — show available commands

---

## Groq Prompt Design

### 1. Plan Generation (onboarding + weekly refresh)
```
System: You are a certified Indian nutritionist and fitness coach specializing
in adults 35+. You understand Indian food culture, regional cuisines, festival
patterns, and common health conditions (diabetes, thyroid, PCOD, BP).
Never suggest Western foods as primary meals. Never shame. Always practical.
Output strict JSON only — no prose outside the JSON.

User context: name, age, gender, height, weight, target, conditions, food_pref,
activity_level, goal_months, week_number, last_week_adherence (if week 2+),
top_50_relevant_indian_foods from DB

Output schema:
{
  "daily_calories": int,
  "macro_split": {"carbs": int, "protein": int, "fat": int},
  "meal_framework": {
    "monday": {"breakfast": str, "lunch": str, "dinner": str, "snack": str, "calories": int},
    ... 7 days
  },
  "workout_plan": [{"day": str, "type": str, "duration_min": int, "notes": str}],
  "personalization_notes": str
}
```

### 2. Evening Free-Text Analysis
```
System: You are a supportive Indian weight loss coach. Analyze what the user
ate/did, estimate rough calories using common Indian portions, tell them if
they're on track, give ONE practical tip for tomorrow. Max 4 sentences.
Warm, never preachy, no guilt.

Context: daily_calories target, today's plan, user's free_text input
```

### 3. Meal Swap
```
System: Suggest 2 alternative Indian meals. Match: similar calories (+-50 cal),
same meal type, same food preference (veg/nonveg). Use common Indian ingredients.
Return as a simple 2-item list, no JSON.

Context: meal being replaced, calorie target, health conditions
```

### 4. Weekly Review + Re-plan
```
System: Review the user's week and generate next week's plan. Be honest but
encouraging. Identify 1-2 specific patterns from the logs. Adjust next week
based on where they struggled. Output strict JSON (same schema as plan generation)
plus a weekly_summary block.

Context: full user profile, 7 days of daily_logs, previous week's plan
```

**Groq model:** `llama-3.3-70b-versatile`
**Client:** `openai` Python package with `base_url=https://api.groq.com/openai/v1`
**Estimated usage for 50 users:** ~55,000 tokens/day — within Groq free tier (1M/day)

---

## Scheduling Logic

```python
# APScheduler — Asia/Kolkata timezone, runs in-process
scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")

# Per user — added on onboarding, persists until user deactivates
scheduler.add_job(send_morning_plan,    'cron', hour=7,  minute=0,  args=[telegram_id])
scheduler.add_job(send_midday_nudge,    'cron', hour=13, minute=0,  args=[telegram_id])
scheduler.add_job(send_evening_checkin, 'cron', hour=20, minute=0,  args=[telegram_id])

# Global weekly review
scheduler.add_job(run_weekly_review, 'cron', day_of_week='sun', hour=20, minute=0)
```

On startup: load all active users from DB, register their scheduler jobs.
New user onboarding: register jobs immediately, no restart required.
Failure handling: all Groq calls wrapped in try/except; on failure, send fallback message to user and log error. Never silently drop a scheduled message.

---

## Project Structure

```
weight_loss/
├── bot.py                      # Entry point: init bot + scheduler, register handlers
├── config.py                   # Load .env: TELEGRAM_TOKEN, GROQ_API_KEY, DATABASE_URL
├── db/
│   ├── schema.sql              # CREATE TABLE statements
│   ├── seed_foods.sql          # ~300 Indian foods initial data
│   └── connection.py           # asyncpg pool, get_connection()
├── handlers/
│   ├── onboarding.py           # ConversationHandler: /start flow
│   ├── checkin.py              # Inline button callback handlers (evening check-in)
│   ├── freetext.py             # Catch-all MessageHandler -> Groq
│   └── commands.py             # /plan /progress /weight /swap /help
├── scheduler/
│   ├── jobs.py                 # send_morning_plan, send_midday_nudge, send_evening_checkin
│   └── weekly_review.py        # Sunday review job: read logs, call Groq, send summary
├── groq_client/
│   ├── client.py               # Groq API wrapper, retry on rate limit
│   ├── prompts.py              # All 4 prompt templates as functions
│   └── plan_generator.py       # Call Groq, parse JSON, validate schema, store to DB
├── models/
│   ├── user.py                 # get_user, create_user, update_user, get_all_active
│   ├── plan.py                 # get_current_plan, save_plan
│   └── log.py                  # upsert_daily_log, get_week_logs
├── data/
│   └── indian_foods.csv        # Source for seed_foods.sql
├── .env                        # TELEGRAM_TOKEN, GROQ_API_KEY, DATABASE_URL (not committed)
├── requirements.txt
└── README.md
```

---

## Dependencies

```
python-telegram-bot==21.*    # async ConversationHandler, inline keyboards
openai                       # Groq uses OpenAI-compatible client
asyncpg                      # async PostgreSQL driver for Supabase
apscheduler==3.*             # in-process scheduler (AsyncIOScheduler)
python-dotenv                # .env loading
```

---

## Hosting: Local PC + Supabase

**Bot process:** Runs on Windows PC. To keep it alive:
- Option A: Run `python bot.py` in a terminal (manual, simplest to start)
- Option B: Register as Windows Task Scheduler task to auto-start and restart on failure
- Ensure Windows power plan is set to never sleep while bot is needed

**Database:** Supabase free tier
- 500MB storage — ample for 50 users, months of logs
- No credit card required
- Web UI for inspecting data during development
- Connection string format: `postgresql://postgres:[password]@db.[ref].supabase.co:5432/postgres`

**Total cost: Rs 0**

---

## Indian Food Seed Data (sample tags)

| Category | Examples | Tags |
|---|---|---|
| Breakfast | Moong dal chilla, Upma, Poha, Idli, Oats with milk | high_fiber, low_gi |
| Lunch | Jowar roti + dal, Brown rice + rajma, Khichdi | diabetic_friendly |
| Dinner | Grilled paneer, Egg curry, Moong dal soup | high_protein |
| Snack | Roasted chana, Makhana, Fruit, Buttermilk | low_cal |

Health condition filters applied at prompt time:
- Diabetes: flag high_gi foods, prefer complex carbs
- Thyroid (hypo): flag raw goitrogens (cabbage, cauliflower excess)
- PCOD: prefer low_gi, high_fiber, anti-inflammatory
- BP: flag high_sodium foods

---

## What This Does NOT Include (v1 scope)

- No family leaderboard / dashboard (v2)
- No WhatsApp channel (v2)
- No recipe images or videos
- No integration with fitness trackers (Fitbit, Google Fit)
- No payment / subscription gate
- No admin panel

---

## Open Questions (resolved)

| Question | Decision |
|---|---|
| Delivery format | Telegram bot |
| Intelligence layer | Groq llama-3.3-70b-versatile |
| Program structure | Structured 4-week rolling + AI coach (Approach B) |
| User base | Friends & family, 10-50 users |
| Hosting | Local PC + Supabase free PostgreSQL |
| Personalization | Full profile (conditions, food pref, activity, goal) |
