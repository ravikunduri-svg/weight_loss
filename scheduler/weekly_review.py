import logging
from datetime import date, timedelta
from models.user import get_all_active
from models.log import get_week_logs
from groq_client.plan_generator import generate_weekly_review

logger = logging.getLogger(__name__)


async def run_weekly_review(bot) -> None:
    users = await get_all_active()
    logger.info(f"Running weekly review for {len(users)} users")
    for user in users:
        try:
            start_date = date.today() - timedelta(days=6)
            logs = await get_week_logs(user["telegram_id"], start_date)
            result = await generate_weekly_review(user, logs)
            summary = result.get("weekly_summary", {})
            text = (
                f"Week wrap-up for {user['name']}!\n\n"
                f"Meals: {summary.get('adherence_score', '?')}\n"
                f"What worked: {summary.get('wins', '—')}\n"
                f"Watch out: {summary.get('watch_outs', '—')}\n\n"
                f"{summary.get('message', 'Keep going!')}\n\n"
                f"Your next week's plan is ready! Use /plan to see tomorrow's meals."
            )
            await bot.send_message(chat_id=user["telegram_id"], text=text)
        except Exception as e:
            logger.error(f"Weekly review failed for user {user['telegram_id']}: {e}")
            try:
                await bot.send_message(
                    chat_id=user["telegram_id"],
                    text="Your weekly review hit a snag. Your coach will catch up with you tomorrow!",
                )
            except Exception:
                pass


def register_weekly_review(scheduler, bot) -> None:
    scheduler.add_job(
        run_weekly_review,
        "cron",
        day_of_week="sun",
        hour=20,
        minute=0,
        args=[bot],
        id="weekly_review",
        timezone="Asia/Kolkata",
    )
    logger.info("Weekly review job registered (Sunday 8 PM IST)")
