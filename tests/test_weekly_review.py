import pytest
from unittest.mock import AsyncMock, MagicMock, patch

WEEKLY_RESULT = {
    "daily_calories": 1450,
    "macro_split": {"carbs": 50, "protein": 25, "fat": 25},
    "meal_framework": {
        day: {"breakfast": "Idli", "lunch": "Dal", "dinner": "Paneer", "snack": "Chana", "calories": 1450}
        for day in ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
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
    # First user succeeds, second sends fallback
    assert mock_bot.send_message.call_count == 2


@pytest.mark.asyncio
async def test_run_weekly_review_no_users(mock_bot):
    with patch("scheduler.weekly_review.get_all_active", AsyncMock(return_value=[])):
        from scheduler.weekly_review import run_weekly_review
        await run_weekly_review(mock_bot)
    mock_bot.send_message.assert_not_called()


def test_register_weekly_review_schedules_sunday():
    scheduler = MagicMock()
    bot = MagicMock()
    from scheduler.weekly_review import register_weekly_review
    register_weekly_review(scheduler, bot)
    scheduler.add_job.assert_called_once()
    call_kwargs = scheduler.add_job.call_args[1]
    assert call_kwargs["day_of_week"] == "sun"
    assert call_kwargs["hour"] == 20
    assert call_kwargs["id"] == "weekly_review"
