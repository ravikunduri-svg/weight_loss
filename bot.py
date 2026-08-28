import asyncio
import logging
from telegram.ext import Application
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from config import Config
from db.connection import init_pool, close_pool
from models.user import get_all_active
from handlers.onboarding import build_onboarding_handler
from handlers.commands import build_commands_handlers
from handlers.checkin import build_checkin_handler
from handlers.freetext import build_freetext_handler
from scheduler.jobs import register_user_jobs
from scheduler.weekly_review import register_weekly_review

logging.basicConfig(
    format="%(asctime)s — %(name)s — %(levelname)s — %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def post_init(application: Application) -> None:
    await init_pool(Config.DATABASE_URL)
    scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")
    application.bot_data["scheduler"] = scheduler

    register_weekly_review(scheduler, application.bot)

    users = await get_all_active()
    logger.info(f"Registering jobs for {len(users)} existing users")
    for user in users:
        register_user_jobs(scheduler, application.bot, user["telegram_id"])

    scheduler.start()
    logger.info("Scheduler started. Bot is running.")


async def post_shutdown(application: Application) -> None:
    scheduler = application.bot_data.get("scheduler")
    if scheduler and scheduler.running:
        scheduler.shutdown(wait=False)
    await close_pool()
    logger.info("Shutdown complete.")


def main() -> None:
    app = (
        Application.builder()
        .token(Config.TELEGRAM_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    app.add_handler(build_onboarding_handler())
    for handler in build_commands_handlers():
        app.add_handler(handler)
    app.add_handler(build_checkin_handler())
    app.add_handler(build_freetext_handler())

    logger.info("Starting bot (polling)...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
