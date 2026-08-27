"""Tests for DB models: user, plan, log."""
import pytest
from unittest.mock import AsyncMock, patch
from datetime import date


# ============================================================================
# User model tests
# ============================================================================

@pytest.mark.asyncio
async def test_get_user_returns_none_when_not_found(mock_pool):
    """get_user should return None when no user exists."""
    pool, conn = mock_pool
    conn.fetchrow = AsyncMock(return_value=None)
    with patch("models.user.get_pool", return_value=pool):
        from models.user import get_user
        result = await get_user(999)
    assert result is None


@pytest.mark.asyncio
async def test_get_user_returns_dict(mock_pool, sample_user):
    """get_user should return a dict with user data."""
    pool, conn = mock_pool
    conn.fetchrow = AsyncMock(return_value=sample_user)
    with patch("models.user.get_pool", return_value=pool):
        from models.user import get_user
        result = await get_user(sample_user["telegram_id"])
    assert result["name"] == "Priya"
    assert result["telegram_id"] == 123456789


@pytest.mark.asyncio
async def test_create_user_calls_insert(mock_pool, sample_user):
    """create_user should execute INSERT with correct parameters."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.user.get_pool", return_value=pool):
        from models.user import create_user
        await create_user(sample_user)
    conn.execute.assert_called_once()
    call_args = conn.execute.call_args
    # Verify INSERT is in the SQL
    assert "INSERT INTO users" in call_args[0][0]
    # Verify parameters are passed
    assert call_args[0][1] == sample_user["telegram_id"]
    assert call_args[0][2] == sample_user["name"]


@pytest.mark.asyncio
async def test_get_all_active_returns_list(mock_pool, sample_user):
    """get_all_active should return list of dicts."""
    pool, conn = mock_pool
    conn.fetch = AsyncMock(return_value=[sample_user])
    with patch("models.user.get_pool", return_value=pool):
        from models.user import get_all_active
        result = await get_all_active()
    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["name"] == "Priya"


@pytest.mark.asyncio
async def test_get_all_active_returns_empty_list(mock_pool):
    """get_all_active should return empty list when no active users."""
    pool, conn = mock_pool
    conn.fetch = AsyncMock(return_value=[])
    with patch("models.user.get_pool", return_value=pool):
        from models.user import get_all_active
        result = await get_all_active()
    assert result == []


# ============================================================================
# Plan model tests
# ============================================================================

@pytest.mark.asyncio
async def test_get_current_plan_returns_none_when_not_found(mock_pool):
    """get_current_plan should return None when no plan exists."""
    pool, conn = mock_pool
    conn.fetchrow = AsyncMock(return_value=None)
    with patch("models.plan.get_pool", return_value=pool):
        from models.plan import get_current_plan
        result = await get_current_plan(999)
    assert result is None


@pytest.mark.asyncio
async def test_get_current_plan_orders_by_week_number_desc(mock_pool, sample_plan):
    """get_current_plan should order by week_number DESC and LIMIT 1."""
    pool, conn = mock_pool
    plan_dict = {**sample_plan, "id": 1, "week_number": 2, "telegram_id": 123}
    conn.fetchrow = AsyncMock(return_value=plan_dict)
    with patch("models.plan.get_pool", return_value=pool):
        from models.plan import get_current_plan
        result = await get_current_plan(123)
    assert result is not None
    # Verify SQL includes ORDER BY DESC and LIMIT 1
    call_args = conn.fetchrow.call_args
    assert "ORDER BY week_number DESC" in call_args[0][0]
    assert "LIMIT 1" in call_args[0][0]


@pytest.mark.asyncio
async def test_save_plan_serializes_json_fields(mock_pool, sample_plan):
    """save_plan should json.dumps macro_split, meal_framework, workout_plan."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.plan.get_pool", return_value=pool):
        from models.plan import save_plan
        await save_plan(123, 1, sample_plan)
    conn.execute.assert_called_once()
    call_args = conn.execute.call_args
    # Parameters: telegram_id, week_number, start_date, daily_calories,
    #            macro_split (JSON), meal_framework (JSON), workout_plan (JSON), notes
    assert call_args[0][1] == 123  # telegram_id
    assert call_args[0][2] == 1    # week_number
    # Verify JSON serialization happened (strings, not dicts)
    assert isinstance(call_args[0][5], str)  # macro_split
    assert isinstance(call_args[0][6], str)  # meal_framework
    assert isinstance(call_args[0][7], str)  # workout_plan


@pytest.mark.asyncio
async def test_save_plan_uses_personalization_notes(mock_pool, sample_plan):
    """save_plan should use plan.get('personalization_notes', '') for groq_notes."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.plan.get_pool", return_value=pool):
        from models.plan import save_plan
        await save_plan(123, 1, sample_plan)
    call_args = conn.execute.call_args
    # groq_notes is the last parameter
    assert call_args[0][8] == sample_plan.get("personalization_notes", "")


# ============================================================================
# Daily log model tests
# ============================================================================

@pytest.mark.asyncio
async def test_upsert_daily_log_filters_unknown_fields(mock_pool):
    """upsert_daily_log should ignore fields not in allowed set."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.log.get_pool", return_value=pool):
        from models.log import upsert_daily_log
        # Pass a mix of valid and invalid fields
        await upsert_daily_log(
            123, date.today(),
            meal_status="on_track",
            workout_done=True,
            bad_field="should_be_ignored",
            another_bad="also_ignored"
        )
    conn.execute.assert_called_once()
    call_args = conn.execute.call_args[0][0]
    # Verify bad fields are not in SQL
    assert "bad_field" not in call_args
    assert "another_bad" not in call_args
    # Verify valid fields ARE in SQL
    assert "meal_status" in call_args
    assert "workout_done" in call_args


@pytest.mark.asyncio
async def test_upsert_daily_log_does_nothing_with_no_valid_fields(mock_pool):
    """upsert_daily_log should not execute if all fields are invalid."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.log.get_pool", return_value=pool):
        from models.log import upsert_daily_log
        # Pass only invalid fields
        await upsert_daily_log(123, date.today(), bad_field="x", another="y")
    # execute should NOT be called
    conn.execute.assert_not_called()


@pytest.mark.asyncio
async def test_upsert_daily_log_all_allowed_fields(mock_pool):
    """upsert_daily_log should handle all 5 allowed fields."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    with patch("models.log.get_pool", return_value=pool):
        from models.log import upsert_daily_log
        await upsert_daily_log(
            123, date.today(),
            meal_status="on_track",
            workout_done=True,
            free_text="Feeling good",
            groq_analysis="Analysis here",
            weight_kg=70.5
        )
    conn.execute.assert_called_once()
    call_args = conn.execute.call_args[0][0]
    # Verify all 5 fields are in SQL
    assert "meal_status" in call_args
    assert "workout_done" in call_args
    assert "free_text" in call_args
    assert "groq_analysis" in call_args
    assert "weight_kg" in call_args
    # Verify ON CONFLICT clause
    assert "ON CONFLICT" in call_args
    assert "DO UPDATE SET" in call_args


@pytest.mark.asyncio
async def test_upsert_daily_log_uses_correct_params(mock_pool):
    """upsert_daily_log should pass telegram_id, log_date, and field values."""
    pool, conn = mock_pool
    conn.execute = AsyncMock()
    test_date = date(2026, 8, 27)
    with patch("models.log.get_pool", return_value=pool):
        from models.log import upsert_daily_log
        await upsert_daily_log(123, test_date, meal_status="off_track")
    call_args = conn.execute.call_args[0]
    # call_args[0] is SQL, call_args[1:] are parameters
    params = call_args[1:]
    assert params[0] == 123  # telegram_id
    assert params[1] == test_date  # log_date
    assert params[2] == "off_track"  # meal_status


@pytest.mark.asyncio
async def test_get_week_logs_returns_list(mock_pool):
    """get_week_logs should return list of dicts."""
    pool, conn = mock_pool
    log_dict = {
        "id": 1,
        "telegram_id": 123,
        "log_date": date.today(),
        "meal_status": "on_track",
        "workout_done": True,
    }
    conn.fetch = AsyncMock(return_value=[log_dict])
    with patch("models.log.get_pool", return_value=pool):
        from models.log import get_week_logs
        result = await get_week_logs(123, date.today())
    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["meal_status"] == "on_track"


@pytest.mark.asyncio
async def test_get_week_logs_returns_empty_list(mock_pool):
    """get_week_logs should return empty list when no logs exist."""
    pool, conn = mock_pool
    conn.fetch = AsyncMock(return_value=[])
    with patch("models.log.get_pool", return_value=pool):
        from models.log import get_week_logs
        result = await get_week_logs(123, date.today())
    assert result == []


@pytest.mark.asyncio
async def test_get_week_logs_filters_7_day_window(mock_pool):
    """get_week_logs should query 7-day window from start_date."""
    pool, conn = mock_pool
    conn.fetch = AsyncMock(return_value=[])
    test_date = date(2026, 8, 27)
    with patch("models.log.get_pool", return_value=pool):
        from models.log import get_week_logs
        await get_week_logs(123, test_date)
    call_args = conn.fetch.call_args[0]
    sql = call_args[0]
    # Verify 7-day interval
    assert "INTERVAL '7 days'" in sql
    # Verify log_date >= start_date AND log_date < start_date + 7 days
    assert "log_date >= $2" in sql
    assert "log_date < $2" in sql
    # Verify parameters
    assert call_args[1] == 123
    assert call_args[2] == test_date
