import pytest
from unittest.mock import AsyncMock, MagicMock, patch


@pytest.mark.asyncio
async def test_send_morning_plan_sends_message(sample_user, sample_plan, mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(return_value=sample_user)), \
         patch("scheduler.jobs.get_current_plan", AsyncMock(return_value=sample_plan)):
        from scheduler.jobs import send_morning_plan
        await send_morning_plan(mock_bot, 123456789)
    mock_bot.send_message.assert_called_once()
    text = mock_bot.send_message.call_args[1]["text"]
    assert "Priya" in text


@pytest.mark.asyncio
async def test_send_morning_plan_silent_on_no_user(mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(return_value=None)):
        from scheduler.jobs import send_morning_plan
        await send_morning_plan(mock_bot, 999)
    mock_bot.send_message.assert_not_called()


@pytest.mark.asyncio
async def test_send_morning_plan_does_not_raise_on_exception(mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(side_effect=Exception("DB down"))):
        from scheduler.jobs import send_morning_plan
        await send_morning_plan(mock_bot, 123)
    # Must not raise — exception is swallowed and logged


@pytest.mark.asyncio
async def test_send_midday_nudge_sends_keyboard(sample_user, mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(return_value=sample_user)):
        from scheduler.jobs import send_midday_nudge
        await send_midday_nudge(mock_bot, 123456789)
    mock_bot.send_message.assert_called_once()
    call_kwargs = mock_bot.send_message.call_args[1]
    assert "reply_markup" in call_kwargs
    assert "Priya" in call_kwargs["text"]


@pytest.mark.asyncio
async def test_send_evening_checkin_sends_keyboard(sample_user, mock_bot):
    with patch("scheduler.jobs.get_user", AsyncMock(return_value=sample_user)):
        from scheduler.jobs import send_evening_checkin
        await send_evening_checkin(mock_bot, 123456789)
    mock_bot.send_message.assert_called_once()
    call_kwargs = mock_bot.send_message.call_args[1]
    assert "reply_markup" in call_kwargs


def test_register_user_jobs_adds_three_jobs():
    scheduler = MagicMock()
    scheduler.remove_job = MagicMock(side_effect=Exception("not found"))
    scheduler.add_job = MagicMock()
    bot = MagicMock()
    from scheduler.jobs import register_user_jobs
    register_user_jobs(scheduler, bot, 111)
    assert scheduler.add_job.call_count == 3


def test_register_user_jobs_idempotent():
    scheduler = MagicMock()
    scheduler.remove_job = MagicMock()  # Does not raise — existing jobs removed cleanly
    scheduler.add_job = MagicMock()
    bot = MagicMock()
    from scheduler.jobs import register_user_jobs
    register_user_jobs(scheduler, bot, 222)
    # 3 removes attempted, 3 jobs added
    assert scheduler.remove_job.call_count == 3
    assert scheduler.add_job.call_count == 3
