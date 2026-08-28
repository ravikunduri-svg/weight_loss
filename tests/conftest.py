import pytest
from unittest.mock import AsyncMock, MagicMock

@pytest.fixture
def sample_user():
    return {
        "telegram_id": 123456789,
        "name": "Priya",
        "age": 38,
        "gender": "female",
        "height_cm": 162,
        "weight_kg": 72.0,
        "target_weight_kg": 62.0,
        "health_conditions": ["diabetes"],
        "food_pref": "veg",
        "activity_level": "sedentary",
        "goal_months": 3,
        "timezone": "Asia/Kolkata",
        "active": True,
    }

@pytest.fixture
def sample_plan():
    return {
        "daily_calories": 1450,
        "macro_split": {"carbs": 50, "protein": 25, "fat": 25},
        "meal_framework": {
            "monday": {
                "breakfast": "Moong dal chilla (2) + mint chutney",
                "lunch": "Jowar roti (2) + palak dal + salad",
                "dinner": "Grilled paneer tikka + moong dal soup",
                "snack": "Roasted chana (30g) + chaas",
                "calories": 1450,
            }
        },
        "workout_plan": [
            {"day": "monday", "type": "walk", "duration_min": 30, "notes": "Brisk walk, flat surface"}
        ],
        "personalization_notes": "Low GI focus for diabetes management.",
    }

@pytest.fixture
def mock_bot():
    bot = AsyncMock()
    bot.send_message = AsyncMock()
    return bot

@pytest.fixture
def mock_pool(sample_user):
    conn = AsyncMock()
    acquire_ctx = MagicMock()
    acquire_ctx.__aenter__ = AsyncMock(return_value=conn)
    acquire_ctx.__aexit__ = AsyncMock(return_value=False)
    pool = MagicMock()
    pool.acquire = MagicMock(return_value=acquire_ctx)
    return pool, conn
