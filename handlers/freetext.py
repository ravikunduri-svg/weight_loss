import logging
from datetime import date
from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters
from models.user import get_user
from models.plan import get_current_plan
from models.log import upsert_daily_log
from groq_client.client import call_groq
from groq_client.prompts import freetext_prompt

logger = logging.getLogger(__name__)


async def handle_freetext(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    tid = update.effective_user.id
    text = update.message.text.strip()
    if not text:
        return

    user = await get_user(tid)
    if not user:
        await update.message.reply_text("Send /start to set up your profile first.")
        return

    plan = await get_current_plan(tid)
    system, user_content = freetext_prompt(user, plan or {}, text)

    try:
        response = await call_groq(system, user_content)
        await upsert_daily_log(tid, date.today(), free_text=text, groq_analysis=response)
        await update.message.reply_text(response)
    except Exception as e:
        logger.error(f"Freetext Groq call failed for {tid}: {e}")
        await update.message.reply_text(
            "Having trouble reaching your coach right now. Your message was saved — try again in a moment."
        )


def build_freetext_handler() -> MessageHandler:
    return MessageHandler(filters.TEXT & ~filters.COMMAND, handle_freetext)
