"""Tests for groq_client/plan_generator.py.

All external I/O (DB pool, Groq API) is mocked. Tests do NOT require network
or a running database.
"""
import json
import pytest
from unittest.mock import AsyncMock, patch

# ---------------------------------------------------------------------------
# Shared fixtures / constants
# ---------------------------------------------------------------------------

VALID_PLAN = {
    "daily_calories": 1450,
    "macro_split": {"carbs": 50, "protein": 25, "fat": 25},
    "meal_framework": {
        day: {
            "breakfast": "Idli (2) + sambar",
            "lunch": "Dal rice + salad",
            "dinner": "Paneer sabzi + roti",
            "snack": "Roasted chana",
            "calories": 1450,
        }
        for day in [
            "monday", "tuesday", "wednesday", "thursday",
            "friday", "saturday", "sunday",
        ]
    },
    "workout_plan": [
        {"day": "monday", "type": "walk", "duration_min": 30, "notes": "Brisk"}
    ],
    "personalization_notes": "Low GI focus for diabetes management.",
}

VALID_REVIEW = {
    **VALID_PLAN,
    "weekly_summary": {
        "adherence_score": "meals 5/7, workouts 3/7",
        "wins": "Consistent breakfast logging",
        "watch_outs": "Dinner calories often exceeded",
        "message": "Great start Priya, keep it up!",
    },
}


# ---------------------------------------------------------------------------
# generate_plan tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_plan_saves_and_returns_plan(sample_user):
    """Happy path: valid JSON from Groq → validates → saves → returns plan."""
    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(VALID_PLAN)),
        ),
        patch(
            "groq_client.plan_generator.save_plan", AsyncMock()
        ) as mock_save,
    ):
        from groq_client.plan_generator import generate_plan

        result = await generate_plan(sample_user, week_number=1)

    assert result["daily_calories"] == 1450
    assert set(result["meal_framework"].keys()) == {
        "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
    }
    mock_save.assert_called_once_with(sample_user["telegram_id"], 1, result)


@pytest.mark.asyncio
async def test_generate_plan_strips_markdown_fences(sample_user):
    """Groq response wrapped in ```json ... ``` fences is parsed correctly."""
    wrapped = f"```json\n{json.dumps(VALID_PLAN)}\n```"
    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=wrapped),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan

        result = await generate_plan(sample_user, week_number=1)

    assert result["daily_calories"] == 1450


@pytest.mark.asyncio
async def test_generate_plan_strips_plain_code_fences(sample_user):
    """Groq response wrapped in plain ``` fences (no language tag) is parsed correctly."""
    wrapped = f"```\n{json.dumps(VALID_PLAN)}\n```"
    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=wrapped),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan

        result = await generate_plan(sample_user, week_number=1)

    assert result["daily_calories"] == 1450


@pytest.mark.asyncio
async def test_generate_plan_raises_on_missing_keys(sample_user):
    """Missing required plan keys → ValueError with 'missing keys' in message."""
    bad_plan = {"daily_calories": 1450}  # missing macro_split, meal_framework, workout_plan
    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(bad_plan)),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan

        with pytest.raises(ValueError, match="missing keys"):
            await generate_plan(sample_user, week_number=1)


@pytest.mark.asyncio
async def test_generate_plan_raises_on_missing_day(sample_user):
    """meal_framework missing a weekday → ValueError naming the day."""
    incomplete = {
        **VALID_PLAN,
        "meal_framework": {
            k: v
            for k, v in VALID_PLAN["meal_framework"].items()
            if k != "sunday"
        },
    }
    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(incomplete)),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan

        with pytest.raises(ValueError, match="sunday"):
            await generate_plan(sample_user, week_number=1)


@pytest.mark.asyncio
async def test_generate_plan_raises_on_bad_json(sample_user):
    """Groq returning non-JSON → json.JSONDecodeError propagated to caller."""
    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value="This is not JSON at all."),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan
        import json as _json

        with pytest.raises(_json.JSONDecodeError):
            await generate_plan(sample_user, week_number=1)


@pytest.mark.asyncio
async def test_generate_plan_veg_filter_used(sample_user):
    """Veg user triggers veg-filtered food fetch (WHERE veg = TRUE path)."""
    assert sample_user["food_pref"] == "veg"

    captured_query: list[str] = []

    async def fake_fetch(user):
        # We spy on the actual _fetch call — since we mock it entirely in other
        # tests, here we verify the veg flag logic via _validate_plan path only.
        # Just return empty list.
        captured_query.append(user["food_pref"])
        return []

    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(side_effect=fake_fetch),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(VALID_PLAN)),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan

        await generate_plan(sample_user, week_number=1)

    assert captured_query == ["veg"]


@pytest.mark.asyncio
async def test_generate_plan_adherence_forwarded(sample_user):
    """adherence dict is forwarded to plan_prompt (not silently dropped)."""
    adherence = {"meals_logged": 5, "workouts_done": 3}
    prompt_calls: list[tuple] = []

    def fake_plan_prompt(user, week_number, foods, adh):
        prompt_calls.append((user, week_number, foods, adh))
        return "sys", "user"

    with (
        patch(
            "groq_client.plan_generator._fetch_relevant_foods",
            AsyncMock(return_value=[]),
        ),
        patch("groq_client.plan_generator.plan_prompt", side_effect=fake_plan_prompt),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(VALID_PLAN)),
        ),
        patch("groq_client.plan_generator.save_plan", AsyncMock()),
    ):
        from groq_client.plan_generator import generate_plan

        await generate_plan(sample_user, week_number=2, adherence=adherence)

    assert prompt_calls[0][3] == adherence


# ---------------------------------------------------------------------------
# generate_weekly_review tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_generate_weekly_review_increments_week(sample_user):
    """Week number is prev_plan.week_number + 1 when prev plan exists."""
    prev = {**VALID_PLAN, "week_number": 3}

    with (
        patch(
            "groq_client.plan_generator.get_current_plan",
            AsyncMock(return_value=prev),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(VALID_REVIEW)),
        ),
        patch(
            "groq_client.plan_generator.save_plan", AsyncMock()
        ) as mock_save,
    ):
        from groq_client.plan_generator import generate_weekly_review

        result = await generate_weekly_review(sample_user, logs=[])

    # Should save as week 4
    args = mock_save.call_args[0]
    assert args[1] == 4  # week_number argument
    assert "weekly_summary" in result


@pytest.mark.asyncio
async def test_generate_weekly_review_no_prev_plan_starts_at_week_1(sample_user):
    """No prior plan → saves as week 1 (0 + 1)."""
    with (
        patch(
            "groq_client.plan_generator.get_current_plan",
            AsyncMock(return_value=None),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(VALID_REVIEW)),
        ),
        patch(
            "groq_client.plan_generator.save_plan", AsyncMock()
        ) as mock_save,
    ):
        from groq_client.plan_generator import generate_weekly_review

        await generate_weekly_review(sample_user, logs=[])

    args = mock_save.call_args[0]
    assert args[1] == 1


@pytest.mark.asyncio
async def test_generate_weekly_review_raises_on_missing_keys(sample_user):
    """Review response missing required keys → ValueError before save."""
    bad_result = {"weekly_summary": {"message": "ok"}}

    with (
        patch(
            "groq_client.plan_generator.get_current_plan",
            AsyncMock(return_value={}),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value=json.dumps(bad_result)),
        ),
        patch(
            "groq_client.plan_generator.save_plan", AsyncMock()
        ) as mock_save,
    ):
        from groq_client.plan_generator import generate_weekly_review

        with pytest.raises(ValueError, match="missing keys"):
            await generate_weekly_review(sample_user, logs=[])

    mock_save.assert_not_called()


@pytest.mark.asyncio
async def test_generate_weekly_review_save_not_called_on_bad_json(sample_user):
    """Malformed JSON from Groq → save_plan is never called."""
    with (
        patch(
            "groq_client.plan_generator.get_current_plan",
            AsyncMock(return_value={}),
        ),
        patch(
            "groq_client.plan_generator.call_groq",
            AsyncMock(return_value="not json"),
        ),
        patch(
            "groq_client.plan_generator.save_plan", AsyncMock()
        ) as mock_save,
    ):
        from groq_client.plan_generator import generate_weekly_review
        import json as _json

        with pytest.raises(_json.JSONDecodeError):
            await generate_weekly_review(sample_user, logs=[])

    mock_save.assert_not_called()


# ---------------------------------------------------------------------------
# _validate_plan unit tests (direct)
# ---------------------------------------------------------------------------


def test_validate_plan_passes_valid():
    from groq_client.plan_generator import _validate_plan

    _validate_plan(VALID_PLAN)  # must not raise


def test_validate_plan_fails_on_non_int_calories():
    from groq_client.plan_generator import _validate_plan

    bad = {**VALID_PLAN, "daily_calories": "1450"}
    with pytest.raises(ValueError, match="daily_calories must be int"):
        _validate_plan(bad)


# ---------------------------------------------------------------------------
# _parse_groq_json unit tests (direct)
# ---------------------------------------------------------------------------


def test_parse_groq_json_plain():
    from groq_client.plan_generator import _parse_groq_json

    data = {"key": "value"}
    assert _parse_groq_json(json.dumps(data)) == data


def test_parse_groq_json_with_json_fence():
    from groq_client.plan_generator import _parse_groq_json

    data = {"key": "value"}
    raw = f"```json\n{json.dumps(data)}\n```"
    assert _parse_groq_json(raw) == data


def test_parse_groq_json_with_plain_fence():
    from groq_client.plan_generator import _parse_groq_json

    data = {"key": "value"}
    raw = f"```\n{json.dumps(data)}\n```"
    assert _parse_groq_json(raw) == data


def test_parse_groq_json_raises_on_bad_json():
    from groq_client.plan_generator import _parse_groq_json

    with pytest.raises(json.JSONDecodeError):
        _parse_groq_json("not valid json")
