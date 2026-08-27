"""User model: CRUD operations for users table."""
from db.connection import get_pool


async def get_user(telegram_id: int) -> dict | None:
    """Fetch a user by telegram_id. Returns dict or None if not found."""
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            "SELECT * FROM users WHERE telegram_id = $1", telegram_id
        )
    return dict(row) if row else None


async def create_user(data: dict) -> None:
    """Create a new user. Uses ON CONFLICT to skip if already exists."""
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
    """Fetch all active users."""
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch("SELECT * FROM users WHERE active = TRUE")
    return [dict(r) for r in rows]
