import json

PLAN_SYSTEM = (
    "You are a certified Indian nutritionist and fitness coach "
    "specializing in adults 35+. You understand Indian food culture, regional cuisines, "
    "festival patterns, and common health conditions (diabetes, thyroid, PCOD, BP). "
    "Never suggest Western foods as primary meals. Never shame. Always practical. "
    "Output ONLY valid JSON — no prose, no markdown, no code fences outside the JSON."
)

FREETEXT_SYSTEM = (
    "You are a supportive Indian weight loss coach. "
    "Analyze what the user ate or did today. Estimate rough calories using common "
    "Indian portion sizes. Tell them if they are on track. Give ONE practical tip "
    "for tomorrow. Max 4 sentences. Warm tone, never preachy, zero guilt."
)

SWAP_SYSTEM = (
    "Suggest exactly 2 alternative Indian meals. "
    "Requirements: similar calories (within 50 cal of target), same meal type, "
    "same food preference (veg/nonveg), uses common Indian ingredients available at home. "
    "Return a simple numbered list — no JSON, no extra explanation."
)

WEEKLY_SYSTEM = (
    "You are reviewing a user's week and generating next week's plan. "
    "Be honest but encouraging. Identify 1-2 specific patterns from their adherence logs. "
    "Adjust next week's plan based on where they struggled. "
    "Never suggest Western foods as primary meals. "
    "Output ONLY valid JSON — no prose, no markdown, no code fences."
)

PLAN_JSON_SCHEMA = """{
  "daily_calories": <int>,
  "macro_split": {"carbs": <int%>, "protein": <int%>, "fat": <int%>},
  "meal_framework": {
    "monday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "tuesday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "wednesday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "thursday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "friday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "saturday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>},
    "sunday": {"breakfast": "<str>", "lunch": "<str>", "dinner": "<str>", "snack": "<str>", "calories": <int>}
  },
  "workout_plan": [
    {"day": "<weekday>", "type": "<walk|yoga|strength|rest>", "duration_min": <int>, "notes": "<str>"}
  ],
  "personalization_notes": "<str>"
}"""


def plan_prompt(
    user: dict,
    week_number: int,
    foods: list[dict],
    adherence: dict | None = None,
) -> tuple[str, str]:
    """
    Build system + user content for the weekly meal/workout plan call.

    Args:
        user: User profile dict.
        week_number: Current week number in the program.
        foods: List of food dicts from the DB (limited to first 50).
        adherence: Optional adherence data from the previous week.

    Returns:
        (system_str, user_content_str)
    """
    conditions = ", ".join(user["health_conditions"]) if user["health_conditions"] else "none"
    foods_summary = "\n".join(
        f"- {f['name']} ({f['category']}, {f['calories_per_100g']} cal/100g, tags: {f.get('tags', [])})"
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
    """
    Build system + user content for analysing a user's free-text check-in.

    Args:
        user: User profile dict.
        plan: Active weekly plan dict.
        free_text: The user's raw message describing what they ate/did.

    Returns:
        (system_str, user_content_str)
    """
    today_plan = (
        list(plan.get("meal_framework", {}).values())[0]
        if plan.get("meal_framework")
        else {}
    )
    user_content = f"""User: {user['name']}, daily target: {plan.get('daily_calories', 'unknown')} calories.
Today's planned meals: {json.dumps(today_plan)}
User says: "{free_text}"

Analyze and respond warmly in 3-4 sentences."""
    return FREETEXT_SYSTEM, user_content


def swap_prompt(meal_name: str, meal_type: str, calories: int, user: dict) -> tuple[str, str]:
    """
    Build system + user content to suggest 2 meal swap alternatives.

    Args:
        meal_name: Name of the meal to replace.
        meal_type: One of breakfast / lunch / dinner / snack.
        calories: Target calorie count for the replacement.
        user: User profile dict (for food preference and health conditions).

    Returns:
        (system_str, user_content_str)
    """
    conditions = ", ".join(user["health_conditions"]) if user["health_conditions"] else "none"
    user_content = f"""Replace this meal: {meal_name} (~{calories} cal)
Meal type: {meal_type}
Food preference: {user['food_pref']}
Health conditions: {conditions}
Suggest 2 alternatives at approximately {calories} calories."""
    return SWAP_SYSTEM, user_content


def weekly_review_prompt(user: dict, logs: list[dict], prev_plan: dict) -> tuple[str, str]:
    """
    Build system + user content for the weekly review and next-week plan generation.

    Args:
        user: User profile dict.
        logs: List of daily log dicts for the past week.
        prev_plan: The previous week's plan dict.

    Returns:
        (system_str, user_content_str)

    Note:
        The returned JSON must include a top-level "weekly_summary" key in addition
        to the standard plan schema.
    """
    conditions = ", ".join(user["health_conditions"]) if user["health_conditions"] else "none"
    log_summary = json.dumps(
        [
            {
                "date": str(l.get("log_date", "")),
                "meals": l.get("meal_status", "not logged"),
                "workout": l.get("workout_done"),
                "free_text": l.get("free_text", ""),
            }
            for l in logs
        ],
        indent=2,
    )

    user_content = f"""Review this user's week and generate next week's plan.

User: {user['name']}, {user['age']}y, {user['gender']}, conditions: {conditions}
Food pref: {user['food_pref']}, Activity: {user['activity_level']}
Target: {user['weight_kg']}kg \u2192 {user['target_weight_kg']}kg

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
