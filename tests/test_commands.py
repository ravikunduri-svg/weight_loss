import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import date


def _make_update(user_id=111, text="/plan", args=None):
    update = MagicMock()
    update.effective_user.id = user_id
    update.message.reply_text = AsyncMock()
    update.message.text = text
    return update


def _make_context(args=None):
    ctx = MagicMock()
    ctx.args = args or []
    return ctx


@pytest.mark.asyncio
async def test_cmd_plan_no_user():
    update = _make_update()
    ctx = _make_context()
    with patch("handlers.commands.get_user", AsyncMock(return_value=None)):
        from handlers.commands import cmd_plan
        await cmd_plan(update, ctx)
    update.message.reply_text.assert_called_once()
    assert "/start" in update.message.reply_text.call_args[0][0]


@pytest.mark.asyncio
async def test_cmd_weight_invalid_input(sample_user):
    update = _make_update()
    ctx = _make_context(args=["abc"])
    with patch("handlers.commands.get_user", AsyncMock(return_value=sample_user)):
        from handlers.commands import cmd_weight
        await cmd_weight(update, ctx)
    assert "valid weight" in update.message.reply_text.call_args[0][0]


@pytest.mark.asyncio
async def test_cmd_weight_logs_correctly(sample_user):
    update = _make_update()
    ctx = _make_context(args=["70.0"])
    with patch("handlers.commands.get_user", AsyncMock(return_value=sample_user)), \
         patch("handlers.commands.upsert_daily_log", AsyncMock()) as mock_log:
        from handlers.commands import cmd_weight
        await cmd_weight(update, ctx)
    mock_log.assert_called_once_with(111, date.today(), weight_kg=70.0)


@pytest.mark.asyncio
async def test_cmd_swap_invalid_meal_type(sample_user, sample_plan):
    update = _make_update()
    ctx = _make_context(args=["coffee"])
    with patch("handlers.commands.get_user", AsyncMock(return_value=sample_user)), \
         patch("handlers.commands.get_current_plan", AsyncMock(return_value=sample_plan)):
        from handlers.commands import cmd_swap
        await cmd_swap(update, ctx)
    assert "Usage" in update.message.reply_text.call_args[0][0]
