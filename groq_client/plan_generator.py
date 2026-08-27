"""Plan generator: bridge between Groq client and DB plan storage."""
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
    """Fetch up to 50 foods from indian_foods, filtered by food preference."""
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
    """Validate that plan contains all required keys and all 7 days in meal_framework.

    Raises:
        ValueError: If any required key is missing or a day is absent from meal_framework.
    """
    missing = REQUIRED_PLAN_KEYS - plan.keys()
    if missing:
        raise ValueError(f"Plan missing keys: {missing}")
    if not isinstance(plan["daily_calories"], int):
        raise ValueError("daily_calories must be int")
    for day in DAYS:
        if day not in plan["meal_framework"]:
            raise ValueError(f"meal_framework missing day: {day}")


def _parse_groq_json(raw: str) -> dict:
    """Parse JSON from Groq response, stripping markdown code fences if present."""
    raw = raw.strip()
    if raw.startswith("```"):
        lines = raw.split("\n")
        # Drop the opening fence line; drop the closing ``` if present
        inner_lines = lines[1:-1] if lines[-1].strip() == "```" else lines[1:]
        raw = "\n".join(inner_lines)
    return json.loads(raw)


async def generate_plan(
    user: dict, week_number: int, adherence: dict | None = None
) -> dict:
    """Fetch foods, call Groq, validate, save and return the weekly plan.

    Args:
        user: User profile dict (must contain telegram_id, food_pref, and all
              profile fields expected by plan_prompt).
        week_number: The week number to assign to this plan.
        adherence: Optional adherence data from the previous week to include in
                   the prompt for progressive adjustment.

    Returns:
        Validated plan dict as returned by Groq (and saved to DB).

    Raises:
        ValueError: If the Groq response is missing required plan keys.
        json.JSONDecodeError: If Groq returns malformed JSON.
        Exception: Propagates any Groq API or DB error to the caller.
    """
    foods = await _fetch_relevant_foods(user)
    system, user_content = plan_prompt(user, week_number, foods, adherence)
    raw = await call_groq(system, user_content)
    plan = _parse_groq_json(raw)
    _validate_plan(plan)
    await save_plan(user["telegram_id"], week_number, plan)
    return plan


async def generate_weekly_review(user: dict, logs: list[dict]) -> dict:
    """Review last week's logs, generate and save next week's plan.

    Retrieves the current plan, calls Groq for a weekly review + next-week plan,
    validates the result, and saves it as week_number = current_week + 1.

    Args:
        user: User profile dict.
        logs: List of daily log dicts for the past week.

    Returns:
        Validated result dict (standard plan keys + weekly_summary) as returned
        by Groq and saved to DB.

    Raises:
        ValueError: If the Groq response is missing required plan keys.
        json.JSONDecodeError: If Groq returns malformed JSON.
        Exception: Propagates any Groq API or DB error to the caller.
    """
    prev_plan = await get_current_plan(user["telegram_id"]) or {}
    system, user_content = weekly_review_prompt(user, logs, prev_plan)
    raw = await call_groq(system, user_content)
    result = _parse_groq_json(raw)
    _validate_plan(result)
    current_week = prev_plan.get("week_number", 0) if prev_plan else 0
    await save_plan(user["telegram_id"], current_week + 1, result)
    return result
