import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date


def _make_callback_update(data, user_id=111):
    update = MagicMock()
    update.effective_user.id = user_id
    update.callback_query.data = data
    update.callback_query.answer = AsyncMock()
    update.callback_query.edit_message_text = AsyncMock()
    return update


@pytest.mark.asyncio
async def test_meal_on_track_logs_and_asks_workout():
    update = _make_callback_update("meal_on_track")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), meal_status="on_track")
    update.callback_query.edit_message_text.assert_called_once()


@pytest.mark.asyncio
async def test_meal_partial_logs_partial():
    update = _make_callback_update("meal_partial")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), meal_status="partial")


@pytest.mark.asyncio
async def test_workout_done_logs_true():
    update = _make_callback_update("workout_done")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), workout_done=True)


@pytest.mark.asyncio
async def test_workout_skipped_logs_false():
    update = _make_callback_update("workout_skipped")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), workout_done=False)


@pytest.mark.asyncio
async def test_midday_struggling_sends_tip():
    update = _make_callback_update("midday_struggling")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()):
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    call_text = update.callback_query.edit_message_text.call_args[0][0]
    assert "afternoon" in call_text.lower() or "fresh start" in call_text.lower()


@pytest.mark.asyncio
async def test_midday_great_sends_encouragement():
    update = _make_callback_update("midday_great")
    ctx = MagicMock()
    with patch("handlers.checkin.upsert_daily_log", AsyncMock()):
        from handlers.checkin import handle_checkin_callback
        await handle_checkin_callback(update, ctx)
    update.callback_query.edit_message_text.assert_called_once()


@pytest.mark.asyncio
async def test_freetext_calls_groq_and_logs(sample_user, sample_plan):
    update = MagicMock()
    update.effective_user.id = 111
    update.message.text = "I had idli for breakfast"
    update.message.reply_text = AsyncMock()
    ctx = MagicMock()
    with patch("handlers.freetext.get_user", AsyncMock(return_value=sample_user)), \
         patch("handlers.freetext.get_current_plan", AsyncMock(return_value=sample_plan)), \
         patch("handlers.freetext.call_groq", AsyncMock(return_value="Great choice!")), \
         patch("handlers.freetext.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.freetext import handle_freetext
        await handle_freetext(update, ctx)
    update.message.reply_text.assert_called_with("Great choice!")
    mock_log.assert_called_once()


@pytest.mark.asyncio
async def test_freetext_no_user_prompts_start():
    update = MagicMock()
    update.effective_user.id = 999
    update.message.text = "I had dosa"
    update.message.reply_text = AsyncMock()
    ctx = MagicMock()
    with patch("handlers.freetext.get_user", AsyncMock(return_value=None)):
        from handlers.freetext import handle_freetext
        await handle_freetext(update, ctx)
    assert "/start" in update.message.reply_text.call_args[0][0]


@pytest.mark.asyncio
async def test_freetext_groq_failure_sends_fallback(sample_user, sample_plan):
    update = MagicMock()
    update.effective_user.id = 111
    update.message.text = "had chhole bhature"
    update.message.reply_text = AsyncMock()
    ctx = MagicMock()
    with patch("handlers.freetext.get_user", AsyncMock(return_value=sample_user)), \
         patch("handlers.freetext.get_current_plan", AsyncMock(return_value=sample_plan)), \
         patch("handlers.freetext.call_groq", AsyncMock(side_effect=Exception("timeout"))), \
         patch("handlers.freetext.upsert_daily_log", AsyncMock()):
        from handlers.freetext import handle_freetext
        await handle_freetext(update, ctx)
    assert "trouble" in update.message.reply_text.call_args[0][0].lower()
