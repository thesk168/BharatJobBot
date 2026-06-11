"""
Main entry point for BharatJobBot.
Starts the background scheduler and Telegram bot concurrent loops when run without arguments,
or delegates execution to the click CLI utility if arguments are provided.
"""

import os
import sys
import logging
from logging.handlers import RotatingFileHandler

from config.settings import settings
from core.database import SupabaseDB
from core.scheduler import JobScheduler
from bot.telegram_bot import build_telegram_bot
from cli.main import cli

def configure_logging():
    """
    Sets up structured logging for Console and a Rotating File logger.
    Logs are written to logs/bharatjobbot.log (max 5MB, 3 backups).
    """
    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)
    log_file = os.path.join(log_dir, "bharatjobbot.log")

    log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)

    # Base formatter: timestamp | level | module | message
    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)

    # Rotating File Handler (5MB, 3 backups)
    file_handler = RotatingFileHandler(
        filename=log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    # Remove existing handlers to avoid double logging
    root_logger.handlers = []
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)

    # Suppress third-party noise
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)

async def post_init(application) -> None:
    logger = logging.getLogger("bharatjob.main")
    logger.info("Starting background scheduler in the running event loop...")
    db = SupabaseDB()
    scheduler = JobScheduler(db)
    scheduler.start()
    application.bot_data["scheduler"] = scheduler

async def post_shutdown(application) -> None:
    logger = logging.getLogger("bharatjob.main")
    scheduler = application.bot_data.get("scheduler")
    if scheduler:
        logger.info("Shutting down background scheduler...")
        scheduler.shutdown()

def run_service():
    """
    Starts the full bot service: initializes the scheduler and launches the Telegram bot.
    """
    logger = logging.getLogger("bharatjob.main")
    logger.info("Initializing BharatJobBot service...")
    
    # Validate database credentials
    try:
        settings.validate_keys()
    except ValueError as e:
        logger.critical(f"Configuration validation failed: {e}")
        sys.exit(1)

    # Build and start Telegram Bot
    logger.info("Building Telegram bot application...")
    bot_app = build_telegram_bot(post_init=post_init, post_shutdown=post_shutdown)
    
    logger.info("Launching Telegram bot polling loop. Service is now fully operational.")
    
    try:
        # run_polling runs the asyncio loop and blocks until interrupted (Ctrl+C / SIGTERM)
        bot_app.run_polling()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received.")
    finally:
        logger.info("BharatJobBot service stopped.")

if __name__ == "__main__":
    # Ensure stdout/stderr use UTF-8 on Windows to handle emoji rendering correctly
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding='utf-8')
            sys.stderr.reconfigure(encoding='utf-8')
        except AttributeError:
            pass

    # If arguments are passed, route to click CLI. Otherwise run the bot service.
    if len(sys.argv) > 1:
        cli()
    else:
        configure_logging()
        run_service()
