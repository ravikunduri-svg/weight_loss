"""Daily log model: CRUD operations for daily_logs table."""
from datetime import date
from db.connection import get_pool


async def upsert_daily_log(telegram_id: int, log_date: date, **fields) -> None:
    """
    Upsert a daily log entry. Filters fields to allowed set:
    meal_status, workout_done, free_text, groq_analysis, weight_kg.
    Does nothing if no valid fields remain after filtering.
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
    """Fetch all logs for a user in a 7-day window starting from start_date."""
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
