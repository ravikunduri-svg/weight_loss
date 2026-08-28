import logging
from datetime import date
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from models.user import get_user
from models.plan import get_current_plan

logger = logging.getLogger(__name__)


def _day_name() -> str:
    return date.today().strftime("%A").lower()


async def send_morning_plan(bot, telegram_id: int) -> None:
    try:
        user = await get_user(telegram_id)
        plan = await get_current_plan(telegram_id)
        if not user or not plan:
            return
        today = _day_name()
        meals = plan["meal_framework"].get(today, {})
        workout_today = next(
            (w for w in plan["workout_plan"] if w.get("day", "").lower() == today), None
        )
        workout_text = (
            f"{workout_today['type'].title()} — {workout_today['duration_min']} min. {workout_today.get('notes','')}"
            if workout_today else "Rest day today — listen to your body."
        )
        text = (
            f"Good morning, {user['name']}! Here's your plan for {today.title()}:\n\n"
            f"Breakfast: {meals.get('breakfast','—')}\n"
            f"Lunch: {meals.get('lunch','—')}\n"
            f"Dinner: {meals.get('dinner','—')}\n"
            f"Snack: {meals.get('snack','—')}\n"
            f"Target: {plan['daily_calories']} cal\n\n"
            f"Workout: {workout_text}\n\n"
            f"Type anything if you want a meal swap or have a question!"
        )
        await bot.send_message(chat_id=telegram_id, text=text)
    except Exception as e:
        logger.error(f"send_morning_plan failed for {telegram_id}: {e}")


async def send_midday_nudge(bot, telegram_id: int) -> None:
    try:
        user = await get_user(telegram_id)
        if not user:
            return
        keyboard = [[
            InlineKeyboardButton("Going well!", callback_data="midday_great"),
            InlineKeyboardButton("Struggling a bit", callback_data="midday_struggling"),
        ]]
        await bot.send_message(
            chat_id=telegram_id,
            text=f"Hydration check, {user['name']}! Have you had 6+ glasses of water today? How's your morning going?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception as e:
        logger.error(f"send_midday_nudge failed for {telegram_id}: {e}")


async def send_evening_checkin(bot, telegram_id: int) -> None:
    try:
        user = await get_user(telegram_id)
        if not user:
            return
        keyboard = [[
            InlineKeyboardButton("On track", callback_data="meal_on_track"),
            InlineKeyboardButton("Partially", callback_data="meal_partial"),
            InlineKeyboardButton("Tough day", callback_data="meal_off_track"),
        ]]
        await bot.send_message(
            chat_id=telegram_id,
            text=f"Evening check-in, {user['name']}! How were your meals today?",
            reply_markup=InlineKeyboardMarkup(keyboard),
        )
    except Exception as e:
        logger.error(f"send_evening_checkin failed for {telegram_id}: {e}")


def register_user_jobs(scheduler, bot, telegram_id: int) -> None:
    job_id_prefix = f"user_{telegram_id}"
    for suffix in ("morning", "midday", "evening"):
        try:
            scheduler.remove_job(f"{job_id_prefix}_{suffix}")
        except Exception:
            pass

    scheduler.add_job(
        send_morning_plan, "cron", hour=7, minute=0,
        args=[bot, telegram_id], id=f"{job_id_prefix}_morning",
        timezone="Asia/Kolkata",
    )
    scheduler.add_job(
        send_midday_nudge, "cron", hour=13, minute=0,
        args=[bot, telegram_id], id=f"{job_id_prefix}_midday",
        timezone="Asia/Kolkata",
    )
    scheduler.add_job(
        send_evening_checkin, "cron", hour=20, minute=0,
        args=[bot, telegram_id], id=f"{job_id_prefix}_evening",
        timezone="Asia/Kolkata",
    )
    logger.info(f"Registered daily jobs for user {telegram_id}")
