import logging
from datetime import date
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes, CallbackQueryHandler
from models.log import upsert_daily_log

logger = logging.getLogger(__name__)

# Callback data patterns:
# meal_on_track | meal_partial | meal_off_track
# workout_done | workout_skipped
# midday_great | midday_struggling


async def handle_checkin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data
    tid = update.effective_user.id
    today = date.today()

    if data.startswith("meal_"):
        status_map = {
            "meal_on_track": "on_track",
            "meal_partial": "partial",
            "meal_off_track": "off_track",
        }
        await upsert_daily_log(tid, today, meal_status=status_map.get(data, "partial"))
        keyboard = [[
            InlineKeyboardButton("Done", callback_data="workout_done"),
            InlineKeyboardButton("Skipped", callback_data="workout_skipped"),
        ]]
        await query.edit_message_text(
            "Got it! How about your workout today?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    elif data.startswith("workout_"):
        done = data == "workout_done"
        await upsert_daily_log(tid, today, workout_done=done)
        status = "Great job completing it!" if done else "No worries, rest is part of the plan too."
        await query.edit_message_text(
            f"{status}\n\nFeel free to tell me what you ate today and I'll give you feedback!"
        )

    elif data.startswith("midday_"):
        if data == "midday_struggling":
            await query.edit_message_text(
                "That's okay! The afternoon is a fresh start.\n"
                "Stick to your lunch plan and drink a big glass of water right now."
            )
        else:
            await query.edit_message_text("Love it! Keep the momentum going.")


def build_checkin_handler() -> CallbackQueryHandler:
    return CallbackQueryHandler(
        handle_checkin_callback,
        pattern="^(meal_|workout_|midday_)"
    )
