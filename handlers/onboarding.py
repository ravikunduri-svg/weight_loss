import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, CommandHandler,
    MessageHandler, CallbackQueryHandler, filters,
)
from models.user import create_user, get_user
from groq_client.plan_generator import generate_plan
from scheduler.jobs import register_user_jobs

logger = logging.getLogger(__name__)

(NAME, AGE, GENDER, HEIGHT, WEIGHT, TARGET_WEIGHT,
 CONDITIONS, FOOD_PREF, ACTIVITY, GOAL_MONTHS) = range(10)

CONDITIONS_OPTIONS = ["Diabetes", "Thyroid", "PCOD", "High BP", "None"]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = await get_user(update.effective_user.id)
    if user:
        await update.message.reply_text(
            f"Welcome back, {user['name']}! Use /plan to see today's plan or /help for commands."
        )
        return ConversationHandler.END
    context.user_data.clear()
    await update.message.reply_text(
        "Welcome! I'm your personal Indian weight loss coach for adults 35+.\n\n"
        "Let's set up your profile in about 3 minutes.\n\nWhat's your first name?"
    )
    return NAME


async def get_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["name"] = update.message.text.strip()
    await update.message.reply_text("What's your age?")
    return AGE


async def get_age(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        age = int(update.message.text.strip())
        if not (20 <= age <= 80):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter a valid age (20-80):")
        return AGE
    context.user_data["age"] = age
    keyboard = [[
        InlineKeyboardButton("Male", callback_data="gender_male"),
        InlineKeyboardButton("Female", callback_data="gender_female"),
    ]]
    await update.message.reply_text("What's your gender?", reply_markup=InlineKeyboardMarkup(keyboard))
    return GENDER


async def get_gender(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["gender"] = query.data.replace("gender_", "")
    await query.edit_message_text("What's your height in cm? (e.g. 165)")
    return HEIGHT


async def get_height(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        h = int(update.message.text.strip())
        if not (100 <= h <= 250):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter height in cm (e.g. 165):")
        return HEIGHT
    context.user_data["height_cm"] = h
    await update.message.reply_text("What's your current weight in kg? (e.g. 72.5)")
    return WEIGHT


async def get_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        w = float(update.message.text.strip())
        if not (30 <= w <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter weight in kg (e.g. 72.5):")
        return WEIGHT
    context.user_data["weight_kg"] = w
    await update.message.reply_text("What's your target weight in kg?")
    return TARGET_WEIGHT


async def get_target_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        t = float(update.message.text.strip())
        if not (30 <= t <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("Please enter target weight in kg:")
        return TARGET_WEIGHT
    context.user_data["target_weight_kg"] = t
    context.user_data["conditions_selected"] = []
    await _send_conditions_keyboard(update.message, context)
    return CONDITIONS


async def _send_conditions_keyboard(message_or_query, context):
    selected = context.user_data.get("conditions_selected", [])
    keyboard = []
    row = []
    for opt in CONDITIONS_OPTIONS:
        label = f"✓ {opt}" if opt in selected else opt
        row.append(InlineKeyboardButton(label, callback_data=f"cond_{opt}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)
    keyboard.append([InlineKeyboardButton("Done", callback_data="cond_done")])
    text = "Any health conditions? (tap to select, tap again to deselect, then Done)"
    if hasattr(message_or_query, "reply_text"):
        await message_or_query.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await message_or_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))


async def get_conditions(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data.replace("cond_", "")

    if data == "done":
        if not context.user_data["conditions_selected"]:
            context.user_data["conditions_selected"] = []
        keyboard = [
            [InlineKeyboardButton("Veg", callback_data="food_veg"),
             InlineKeyboardButton("Egg+Veg", callback_data="food_eggetarian")],
            [InlineKeyboardButton("Non-Veg", callback_data="food_nonveg")],
        ]
        await query.edit_message_text("Food preference?", reply_markup=InlineKeyboardMarkup(keyboard))
        return FOOD_PREF

    selected = context.user_data["conditions_selected"]
    if data == "None":
        selected.clear()
        selected.append("None")
    elif data in selected:
        selected.remove(data)
    else:
        if "None" in selected:
            selected.remove("None")
        selected.append(data)
    context.user_data["conditions_selected"] = selected
    await _send_conditions_keyboard(query, context)
    return CONDITIONS


async def get_food_pref(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["food_pref"] = query.data.replace("food_", "")
    keyboard = [
        [InlineKeyboardButton("Desk job (mostly sitting)", callback_data="act_sedentary")],
        [InlineKeyboardButton("Light walking / housework", callback_data="act_light")],
        [InlineKeyboardButton("Regular exercise", callback_data="act_moderate")],
    ]
    await query.edit_message_text("Activity level?", reply_markup=InlineKeyboardMarkup(keyboard))
    return ACTIVITY


async def get_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["activity_level"] = query.data.replace("act_", "")
    keyboard = [
        [InlineKeyboardButton("2 months", callback_data="goal_2"),
         InlineKeyboardButton("3 months", callback_data="goal_3"),
         InlineKeyboardButton("6 months", callback_data="goal_6")],
    ]
    await query.edit_message_text(
        "How many months to reach your goal?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return GOAL_MONTHS


async def get_goal_months(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data["goal_months"] = int(query.data.replace("goal_", ""))

    await query.edit_message_text(
        f"Perfect, {context.user_data['name']}! Generating your personalized Week 1 plan... (this takes ~10 seconds)"
    )

    conditions = context.user_data.get("conditions_selected", [])
    if "None" in conditions:
        conditions = []

    user_data = {
        "telegram_id": update.effective_user.id,
        "name": context.user_data["name"],
        "age": context.user_data["age"],
        "gender": context.user_data["gender"],
        "height_cm": context.user_data["height_cm"],
        "weight_kg": context.user_data["weight_kg"],
        "target_weight_kg": context.user_data["target_weight_kg"],
        "health_conditions": [c.lower().replace(" ", "_") for c in conditions],
        "food_pref": context.user_data["food_pref"],
        "activity_level": context.user_data["activity_level"],
        "goal_months": context.user_data["goal_months"],
    }

    try:
        await create_user(user_data)
        plan = await generate_plan(user_data, week_number=1)
        scheduler = context.application.bot_data.get("scheduler")
        if scheduler:
            register_user_jobs(scheduler, context.bot, update.effective_user.id)

        notes = plan.get("personalization_notes", "")
        calories = plan.get("daily_calories", "?")
        await context.bot.send_message(
            chat_id=update.effective_user.id,
            text=(
                f"Your Week 1 plan is ready!\n\n"
                f"Daily calorie target: {calories} cal\n"
                f"Coach note: {notes}\n\n"
                f"I'll check in with you every morning at 7 AM.\n"
                f"Use /plan to see today's meals and workout anytime."
            ),
        )
    except Exception as e:
        logger.error(f"Onboarding failed for {update.effective_user.id}: {e}")
        await context.bot.send_message(
            chat_id=update.effective_user.id,
            text="Sorry, I hit a snag setting up your plan. Please try /start again in a moment.",
        )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Setup cancelled. Send /start to begin again.")
    return ConversationHandler.END


def build_onboarding_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            NAME:          [MessageHandler(filters.TEXT & ~filters.COMMAND, get_name)],
            AGE:           [MessageHandler(filters.TEXT & ~filters.COMMAND, get_age)],
            GENDER:        [CallbackQueryHandler(get_gender, pattern="^gender_")],
            HEIGHT:        [MessageHandler(filters.TEXT & ~filters.COMMAND, get_height)],
            WEIGHT:        [MessageHandler(filters.TEXT & ~filters.COMMAND, get_weight)],
            TARGET_WEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_target_weight)],
            CONDITIONS:    [CallbackQueryHandler(get_conditions, pattern="^cond_")],
            FOOD_PREF:     [CallbackQueryHandler(get_food_pref, pattern="^food_")],
            ACTIVITY:      [CallbackQueryHandler(get_activity, pattern="^act_")],
            GOAL_MONTHS:   [CallbackQueryHandler(get_goal_months, pattern="^goal_")],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=False,
    )
