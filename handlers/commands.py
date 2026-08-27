import logging
from datetime import date, timedelta
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler
from models.user import get_user
from models.plan import get_current_plan
from models.log import upsert_daily_log, get_week_logs
from groq_client.client import call_groq
from groq_client.prompts import swap_prompt

logger = logging.getLogger(__name__)


def _day_name() -> str:
    return date.today().strftime("%A").lower()


async def cmd_plan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start to set up your profile first.")
        return
    plan = await get_current_plan(update.effective_user.id)
    if not plan:
        await update.message.reply_text("No plan found. Please contact support or re-run /start.")
        return
    today = _day_name()
    meals = plan["meal_framework"].get(today, {})
    workout_today = next(
        (w for w in plan["workout_plan"] if w.get("day", "").lower() == today), None
    )
    workout_text = (
        f"{workout_today['type'].title()} — {workout_today['duration_min']} min"
        f"\n{workout_today.get('notes','')}"
        if workout_today else "Rest day"
    )
    text = (
        f"Today's plan ({today.title()}) — {plan['daily_calories']} cal target\n\n"
        f"Breakfast: {meals.get('breakfast','—')}\n"
        f"Lunch: {meals.get('lunch','—')}\n"
        f"Dinner: {meals.get('dinner','—')}\n"
        f"Snack: {meals.get('snack','—')}\n\n"
        f"Workout: {workout_text}"
    )
    await update.message.reply_text(text)


async def cmd_progress(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start first.")
        return
    start_date = date.today() - timedelta(days=6)
    logs = await get_week_logs(update.effective_user.id, start_date)
    meals_on = sum(1 for l in logs if l.get("meal_status") == "on_track")
    workouts = sum(1 for l in logs if l.get("workout_done"))
    weights = [l["weight_kg"] for l in logs if l.get("weight_kg")]
    weight_line = f"Weight logged: {weights[-1]} kg (latest)" if weights else "No weight logs this week"
    await update.message.reply_text(
        f"Your last 7 days:\n"
        f"Meals on track: {meals_on}/7\n"
        f"Workouts done: {workouts}/7\n"
        f"{weight_line}\n\n"
        f"Keep going! Every consistent day counts."
    )


async def cmd_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start first.")
        return
    args = context.args
    if not args:
        await update.message.reply_text("Usage: /weight 68.5")
        return
    try:
        kg = float(args[0])
        if not (30 <= kg <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please provide a valid weight. Example: /weight 68.5")
        return
    await upsert_daily_log(update.effective_user.id, date.today(), weight_kg=kg)
    diff = round(kg - float(user["weight_kg"]), 1)
    sign = "+" if diff > 0 else ""
    await update.message.reply_text(
        f"Logged: {kg} kg ({sign}{diff} kg from your starting weight of {user['weight_kg']} kg)"
    )


async def cmd_swap(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = await get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("Please send /start first.")
        return
    plan = await get_current_plan(update.effective_user.id)
    if not plan:
        await update.message.reply_text("No active plan found. Please complete onboarding with /start first.")
        return
    args = context.args
    meal_type = args[0].lower() if args else "breakfast"
    if meal_type not in ("breakfast", "lunch", "dinner", "snack"):
        await update.message.reply_text("Usage: /swap breakfast  (or lunch, dinner, snack)")
        return
    today = _day_name()
    current_meal = plan["meal_framework"].get(today, {}).get(meal_type, "")
    calories = plan.get("daily_calories", 1400) // 4
    system, user_content = swap_prompt(current_meal or meal_type, meal_type, calories, user)
    try:
        response = await call_groq(system, user_content)
        await update.message.reply_text(f"Swap options for {meal_type}:\n\n{response}")
    except Exception as e:
        logger.error(f"Swap Groq call failed: {e}")
        await update.message.reply_text("Having trouble reaching the coach right now. Try again in a moment.")


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Available commands:\n\n"
        "/plan — today's meal and workout plan\n"
        "/progress — last 7 days adherence stats\n"
        "/weight 68.5 — log today's weight\n"
        "/swap breakfast — get alternative meal options\n"
        "/help — show this list\n\n"
        "You can also just type what you ate and I'll analyze it!"
    )


def build_commands_handlers() -> list:
    return [
        CommandHandler("plan", cmd_plan),
        CommandHandler("progress", cmd_progress),
        CommandHandler("weight", cmd_weight),
        CommandHandler("swap", cmd_swap),
        CommandHandler("help", cmd_help),
    ]
