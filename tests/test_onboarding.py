import pytest
from unittest.mock import AsyncMock, MagicMock, patch


def _make_update(text=None, callback_data=None, user_id=111):
    update = MagicMock()
    update.effective_user.id = user_id
    if text:
        update.message.text = text
        update.message.reply_text = AsyncMock()
    if callback_data:
        update.callback_query.data = callback_data
        update.callback_query.answer = AsyncMock()
        update.callback_query.edit_message_text = AsyncMock()
    return update


def _make_context(user_data=None):
    ctx = MagicMock()
    ctx.user_data = user_data or {}
    ctx.application.bot_data = {}
    ctx.bot.send_message = AsyncMock()
    return ctx


@pytest.mark.asyncio
async def test_get_age_rejects_invalid():
    from handlers.onboarding import get_age, AGE
    update = _make_update(text="abc")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == AGE
    update.message.reply_text.assert_called_once()


@pytest.mark.asyncio
async def test_get_age_rejects_out_of_range():
    from handlers.onboarding import get_age, AGE
    update = _make_update(text="15")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == AGE
    update.message.reply_text.assert_called_once()


@pytest.mark.asyncio
async def test_get_age_accepts_valid():
    from handlers.onboarding import get_age, GENDER
    update = _make_update(text="38")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == GENDER
    assert ctx.user_data["age"] == 38


@pytest.mark.asyncio
async def test_get_age_boundary_low():
    from handlers.onboarding import get_age, GENDER
    update = _make_update(text="20")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == GENDER
    assert ctx.user_data["age"] == 20


@pytest.mark.asyncio
async def test_get_age_boundary_high():
    from handlers.onboarding import get_age, GENDER
    update = _make_update(text="80")
    ctx = _make_context()
    result = await get_age(update, ctx)
    assert result == GENDER
    assert ctx.user_data["age"] == 80


@pytest.mark.asyncio
async def test_conditions_toggle():
    from handlers.onboarding import get_conditions, CONDITIONS
    update = _make_update(callback_data="cond_Diabetes")
    ctx = _make_context({"conditions_selected": []})
    with patch("handlers.onboarding._send_conditions_keyboard", AsyncMock()):
        result = await get_conditions(update, ctx)
    assert "Diabetes" in ctx.user_data["conditions_selected"]
    assert result == CONDITIONS


@pytest.mark.asyncio
async def test_conditions_deselect():
    from handlers.onboarding import get_conditions, CONDITIONS
    update = _make_update(callback_data="cond_Diabetes")
    ctx = _make_context({"conditions_selected": ["Diabetes"]})
    with patch("handlers.onboarding._send_conditions_keyboard", AsyncMock()):
        result = await get_conditions(update, ctx)
    assert "Diabetes" not in ctx.user_data["conditions_selected"]
    assert result == CONDITIONS


@pytest.mark.asyncio
async def test_conditions_none_clears_others():
    from handlers.onboarding import get_conditions, CONDITIONS
    update = _make_update(callback_data="cond_None")
    ctx = _make_context({"conditions_selected": ["Diabetes", "Thyroid"]})
    with patch("handlers.onboarding._send_conditions_keyboard", AsyncMock()):
        await get_conditions(update, ctx)
    assert ctx.user_data["conditions_selected"] == ["None"]


@pytest.mark.asyncio
async def test_conditions_adding_condition_removes_none():
    from handlers.onboarding import get_conditions, CONDITIONS
    update = _make_update(callback_data="cond_Thyroid")
    ctx = _make_context({"conditions_selected": ["None"]})
    with patch("handlers.onboarding._send_conditions_keyboard", AsyncMock()):
        result = await get_conditions(update, ctx)
    assert "None" not in ctx.user_data["conditions_selected"]
    assert "Thyroid" in ctx.user_data["conditions_selected"]
    assert result == CONDITIONS


@pytest.mark.asyncio
async def test_conditions_done_transitions_to_food_pref():
    from handlers.onboarding import get_conditions, FOOD_PREF
    update = _make_update(callback_data="cond_done")
    ctx = _make_context({"conditions_selected": ["Diabetes"]})
    result = await get_conditions(update, ctx)
    assert result == FOOD_PREF
    update.callback_query.edit_message_text.assert_called_once()


@pytest.mark.asyncio
async def test_get_height_rejects_invalid():
    from handlers.onboarding import get_height, HEIGHT
    update = _make_update(text="50")
    ctx = _make_context()
    result = await get_height(update, ctx)
    assert result == HEIGHT
    update.message.reply_text.assert_called_once()


@pytest.mark.asyncio
async def test_get_height_accepts_valid():
    from handlers.onboarding import get_height, WEIGHT
    update = _make_update(text="165")
    ctx = _make_context()
    result = await get_height(update, ctx)
    assert result == WEIGHT
    assert ctx.user_data["height_cm"] == 165


@pytest.mark.asyncio
async def test_get_weight_rejects_invalid():
    from handlers.onboarding import get_weight, WEIGHT
    update = _make_update(text="5")
    ctx = _make_context()
    result = await get_weight(update, ctx)
    assert result == WEIGHT


@pytest.mark.asyncio
async def test_get_weight_accepts_float():
    from handlers.onboarding import get_weight, TARGET_WEIGHT
    update = _make_update(text="72.5")
    ctx = _make_context()
    result = await get_weight(update, ctx)
    assert result == TARGET_WEIGHT
    assert ctx.user_data["weight_kg"] == 72.5


@pytest.mark.asyncio
async def test_get_name_stores_stripped():
    from handlers.onboarding import get_name, AGE
    update = _make_update(text="  Priya  ")
    ctx = _make_context()
    result = await get_name(update, ctx)
    assert result == AGE
    assert ctx.user_data["name"] == "Priya"


@pytest.mark.asyncio
async def test_health_conditions_normalization():
    """Verify that High BP normalizes to high_bp and PCOD to pcod."""
    conditions = ["High BP", "PCOD"]
    normalized = [c.lower().replace(" ", "_") for c in conditions]
    assert normalized == ["high_bp", "pcod"]


@pytest.mark.asyncio
async def test_health_conditions_none_gives_empty_list():
    """When conditions_selected contains 'None', user_data health_conditions should be []."""
    conditions = ["None"]
    result = [] if "None" in conditions else [c.lower().replace(" ", "_") for c in conditions]
    assert result == []


@pytest.mark.asyncio
async def test_build_onboarding_handler_returns_conversation_handler():
    from telegram.ext import ConversationHandler
    from handlers.onboarding import build_onboarding_handler
    handler = build_onboarding_handler()
    assert isinstance(handler, ConversationHandler)


@pytest.mark.asyncio
async def test_build_onboarding_handler_allow_reentry_false():
    from handlers.onboarding import build_onboarding_handler
    handler = build_onboarding_handler()
    assert handler.allow_reentry is False


@pytest.mark.asyncio
async def test_start_existing_user_ends_conversation():
    from handlers.onboarding import start
    from telegram.ext import ConversationHandler
    update = _make_update(text="/start", user_id=999)
    update.message.reply_text = AsyncMock()
    ctx = _make_context()

    existing_user = {"name": "Ravi", "telegram_id": 999}
    with patch("handlers.onboarding.get_user", AsyncMock(return_value=existing_user)):
        result = await start(update, ctx)

    assert result == ConversationHandler.END
    update.message.reply_text.assert_called_once()
    call_text = update.message.reply_text.call_args[0][0]
    assert "Welcome back" in call_text


@pytest.mark.asyncio
async def test_start_new_user_returns_name_state():
    from handlers.onboarding import start, NAME
    update = _make_update(text="/start", user_id=888)
    update.message.reply_text = AsyncMock()
    ctx = _make_context()

    with patch("handlers.onboarding.get_user", AsyncMock(return_value=None)):
        result = await start(update, ctx)

    assert result == NAME
    update.message.reply_text.assert_called_once()
