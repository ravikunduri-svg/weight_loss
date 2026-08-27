"""Plan model: CRUD operations for plans table."""
import json
from datetime import date
from db.connection import get_pool


async def get_current_plan(telegram_id: int) -> dict | None:
    """Fetch the most recent plan for a user (highest week_number)."""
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
    """Save a new weekly plan. Serializes macro_split, meal_framework, workout_plan to JSON."""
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
