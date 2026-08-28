# Weight Loss Telegram Bot

Personalized daily weight loss coach for Indian adults 35+.
Delivers Indian meal plans, home workouts, and daily accountability via Telegram.
Powered by Groq (llama-3.3-70b-versatile) and Supabase PostgreSQL.

## Setup

### 1. Prerequisites
- Python 3.11+
- Supabase account (free) — https://supabase.com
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

In Supabase SQL Editor, run in order:
1. `db/schema.sql` — creates all tables
2. `db/seed_foods.sql` — loads Indian food data (~45 rows; expand to 300 before launch)

### 5. Run the bot

```
python bot.py
```

### Keep it running (Windows)
Set Windows power plan to "never sleep", then run in a terminal.
For auto-restart: use Task Scheduler to run `python bot.py` on system startup.

---

## Commands

| Command | Description |
|---|---|
| `/start` | Onboarding — first time only, 10 questions |
| `/plan` | Today's meal and workout plan |
| `/progress` | Last 7 days adherence stats |
| `/weight 68.5` | Log today's weight |
| `/swap breakfast` | Get 2 alternative meal options |
| `/help` | All commands |

You can also just type what you ate and the bot will analyze it and give feedback.

---

## Architecture

```
bot.py                      # Entry point — polling, handler registration, scheduler init
config.py                   # .env loader — Config dataclass
db/
  schema.sql                # 4 tables: users, plans, daily_logs, indian_foods
  seed_foods.sql            # ~45 Indian foods (expand to 300 pre-launch)
  connection.py             # asyncpg pool: init_pool / get_pool / close_pool
models/
  user.py                   # get_user, create_user, get_all_active
  plan.py                   # get_current_plan, save_plan
  log.py                    # upsert_daily_log, get_week_logs
groq_client/
  client.py                 # call_groq() with 2-retry exponential backoff
  prompts.py                # 4 prompt builders: plan, freetext, swap, weekly_review
  plan_generator.py         # generate_plan(), generate_weekly_review()
handlers/
  onboarding.py             # /start — 10-step ConversationHandler
  commands.py               # /plan /progress /weight /swap /help
  checkin.py                # Inline button callbacks (meal/workout/midday)
  freetext.py               # Catch-all text → Groq analysis
scheduler/
  jobs.py                   # Morning (7am), midday (1pm), evening (8pm) IST
  weekly_review.py          # Sunday 8pm IST — re-plans all active users
```

## Scheduler touchpoints (IST)

| Time | Message |
|---|---|
| 7:00 AM | Morning plan — today's meals + workout |
| 1:00 PM | Midday nudge — hydration + mood check-in |
| 8:00 PM | Evening check-in — meal adherence + workout done? |
| Sunday 8:00 PM | Weekly review — adherence summary + next week's plan |

## Expanding the food database

The seed CSV at `data/indian_foods.csv` has 45 rows.
Before launch, add rows covering:
- South Indian, Punjabi, Gujarati, Bengali, Maharashtrian cuisines
- Festival foods (Navratri, Eid, Diwali snacks)
- Street food with calorie estimates
- More breakfast options (poha, upma, parathas, eggs)

Re-run `db/seed_foods.sql` after updating the CSV.

## Running tests

```
pytest tests/ -v
```
