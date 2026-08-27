import pytest
from unittest.mock import AsyncMock, patch, MagicMock


# ---------------------------------------------------------------------------
# call_groq tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_call_groq_returns_stripped_content():
    """call_groq strips whitespace from the model response."""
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
    """call_groq retries after a transient error and returns on success."""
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


@pytest.mark.asyncio
async def test_call_groq_raises_after_all_retries_exhausted():
    """call_groq raises the exception once all retries are exhausted."""
    mock_client = AsyncMock()
    mock_client.chat.completions.create = AsyncMock(
        side_effect=Exception("persistent error")
    )

    with patch("groq_client.client._get_client", return_value=mock_client):
        with patch("asyncio.sleep", new_callable=AsyncMock):
            from groq_client.client import call_groq
            with pytest.raises(Exception, match="persistent error"):
                await call_groq("system", "user", retries=1)


# ---------------------------------------------------------------------------
# plan_prompt tests
# ---------------------------------------------------------------------------

def test_plan_prompt_includes_user_name(sample_user):
    from groq_client.prompts import plan_prompt
    system, content = plan_prompt(sample_user, 1, [], None)
    assert "Priya" in content
    assert "diabetes" in content


def test_plan_prompt_includes_week_number(sample_user):
    from groq_client.prompts import plan_prompt
    _, content = plan_prompt(sample_user, 3, [], None)
    assert "Week number: 3" in content


def test_plan_prompt_limits_foods_to_50(sample_user):
    """Foods list is capped at 50 items regardless of input length."""
    from groq_client.prompts import plan_prompt
    foods = [
        {"name": f"food_{i}", "category": "grain", "calories_per_100g": 100, "tags": []}
        for i in range(100)
    ]
    _, content = plan_prompt(sample_user, 1, foods)
    # food_49 is the 50th item (0-indexed); food_50 must not appear
    assert "food_49" in content
    assert "food_50" not in content


def test_plan_prompt_includes_adherence_when_provided(sample_user):
    from groq_client.prompts import plan_prompt
    adherence = {"meals_on_track": 5, "workouts_done": 3}
    _, content = plan_prompt(sample_user, 2, [], adherence)
    assert "meals_on_track" in content


def test_plan_prompt_no_adherence_block_when_none(sample_user):
    from groq_client.prompts import plan_prompt
    _, content = plan_prompt(sample_user, 1, [], None)
    assert "Last week adherence" not in content


def test_plan_prompt_contains_json_schema(sample_user):
    from groq_client.prompts import plan_prompt
    _, content = plan_prompt(sample_user, 1, [], None)
    assert "daily_calories" in content
    assert "meal_framework" in content
    assert "workout_plan" in content


# ---------------------------------------------------------------------------
# freetext_prompt tests
# ---------------------------------------------------------------------------

def test_freetext_prompt_includes_free_text(sample_user, sample_plan):
    from groq_client.prompts import freetext_prompt
    system, content = freetext_prompt(sample_user, sample_plan, "I had biryani")
    assert "biryani" in content


def test_freetext_prompt_includes_daily_calories(sample_user, sample_plan):
    from groq_client.prompts import freetext_prompt
    _, content = freetext_prompt(sample_user, sample_plan, "skipped lunch")
    assert "1450" in content


def test_freetext_prompt_returns_correct_system(sample_user, sample_plan):
    from groq_client.prompts import freetext_prompt, FREETEXT_SYSTEM
    system, _ = freetext_prompt(sample_user, sample_plan, "had idli")
    assert system == FREETEXT_SYSTEM


# ---------------------------------------------------------------------------
# swap_prompt tests
# ---------------------------------------------------------------------------

def test_swap_prompt_includes_meal_name(sample_user):
    from groq_client.prompts import swap_prompt
    system, content = swap_prompt("Poha", "breakfast", 130, sample_user)
    assert "Poha" in content


def test_swap_prompt_includes_calories(sample_user):
    from groq_client.prompts import swap_prompt
    _, content = swap_prompt("Upma", "breakfast", 200, sample_user)
    assert "200" in content


def test_swap_prompt_includes_food_pref(sample_user):
    from groq_client.prompts import swap_prompt
    _, content = swap_prompt("Poha", "breakfast", 130, sample_user)
    assert "veg" in content


# ---------------------------------------------------------------------------
# weekly_review_prompt tests
# ---------------------------------------------------------------------------

def test_weekly_review_prompt_includes_logs(sample_user, sample_plan):
    from groq_client.prompts import weekly_review_prompt
    from datetime import date
    logs = [{"log_date": date.today(), "meal_status": "on_track", "workout_done": True}]
    system, content = weekly_review_prompt(sample_user, logs, sample_plan)
    assert "on_track" in content


def test_weekly_review_prompt_includes_weekly_summary_key(sample_user, sample_plan):
    """Prompt must instruct Groq to include the weekly_summary key."""
    from groq_client.prompts import weekly_review_prompt
    _, content = weekly_review_prompt(sample_user, [], sample_plan)
    assert "weekly_summary" in content


def test_weekly_review_prompt_includes_prev_plan_calories(sample_user, sample_plan):
    from groq_client.prompts import weekly_review_prompt
    _, content = weekly_review_prompt(sample_user, [], sample_plan)
    assert "1450" in content


def test_weekly_review_prompt_includes_user_name_in_message_field(sample_user, sample_plan):
    """The weekly_summary message placeholder must reference the user's name."""
    from groq_client.prompts import weekly_review_prompt
    _, content = weekly_review_prompt(sample_user, [], sample_plan)
    assert "Priya" in content
