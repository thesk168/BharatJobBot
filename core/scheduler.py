"""
Scheduler module for BharatJobBot.
Configures and starts the background job scheduler (APScheduler) for:
- Scraping job portals (every 6 hours)
- Daily deadline reminders (8:00 AM IST)
- Daily digests (7:00 PM IST)
"""

import asyncio
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from config.settings import settings
from core.database import SupabaseDB
from core.deduplication import Deduplicator
from scrapers import SCRAPER_MAP
from core.notifier import Notifier

logger = logging.getLogger(__name__)

class JobScheduler:
    """
    APScheduler implementation for periodic scraping and notification dispatch.
    """
    def __init__(self, db: SupabaseDB):
        self.db = db
        self.deduplicator = Deduplicator(db)
        self.notifier = Notifier(db)
        self.scheduler = AsyncIOScheduler(timezone=ZoneInfo("Asia/Kolkata"))
        self.scrape_semaphore = asyncio.Semaphore(settings.SCRAPER_CONCURRENCY_LIMIT)

    async def run_scraper_with_semaphore(self, portal: str):
        """
        Runs a single scraper portal within the concurrency semaphore limit.
        """
        async with self.scrape_semaphore:
            if portal not in SCRAPER_MAP:
                logger.error(f"Portal '{portal}' not found in registered scrapers.")
                return

            scraper_class = SCRAPER_MAP[portal]
            scraper = scraper_class()
            
            # Start audit log in Supabase
            run_id = await self.db.start_scrape_run(portal)
            
            stats = {
                "count_new": 0,
                "count_duplicate": 0,
                "count_errors": 0,
                "error_details": None
            }

            try:
                listings = await scraper.scrape()
                for listing in listings:
                    try:
                        # Process through deduplication engine
                        is_new, processed_job = await self.deduplicator.process_listing(listing)
                        
                        if is_new:
                            success = await self.db.insert_job(processed_job)
                            if success:
                                stats["count_new"] += 1
                            else:
                                stats["count_duplicate"] += 1
                        else:
                            stats["count_duplicate"] += 1
                    except Exception as item_err:
                        logger.error(f"Error processing scraped listing: {item_err}")
                        stats["count_errors"] += 1
                        stats["error_details"] = str(item_err)
                        
            except Exception as scraper_err:
                logger.error(f"Scraper execution error for portal {portal}: {scraper_err}")
                stats["count_errors"] += 1
                stats["error_details"] = str(scraper_err)
            finally:
                # Update audit log in Supabase
                await self.db.complete_scrape_run(run_id, stats)
                logger.info(f"Finished scraping cycle for {portal}. Stats: {stats}")

    async def run_scrape_cycle(self, portal_name: str = None):
        """
        Runs the scraping cycle. If portal_name is specified, runs only that portal,
        otherwise runs all registered scrapers in parallel using a semaphore constraint.
        """
        portals_to_run = [portal_name] if portal_name else list(SCRAPER_MAP.keys())
        logger.info(f"Starting scraping cycle for portals: {portals_to_run}")

        # Gather tasks and run them under the semaphore
        await asyncio.gather(
            *[self.run_scraper_with_semaphore(p) for p in portals_to_run],
            return_exceptions=True
        )

        # After scrapers finish, trigger the broadcast of new alerts
        await self.notifier.broadcast_new_jobs()

    async def run_deadline_reminders(self):
        """
        Triggers daily reminders for jobs closing within 7 days.
        """
        logger.info("Starting daily deadline reminders job...")
        await self.notifier.send_deadline_reminders(days=7)
        logger.info("Finished daily deadline reminders job.")

    async def run_daily_digests(self):
        """
        Triggers daily job digest notifications to subscribers.
        """
        logger.info("Starting daily digest job...")
        await self.notifier.send_daily_digests()
        logger.info("Finished daily digest job.")

    def start(self):
        """
        Configures triggers and starts the scheduler in background.
        """
        logger.info("Initializing APScheduler triggers...")
        
        # Scrape job portals: every 6 hours
        self.scheduler.add_job(
            self.run_scrape_cycle,
            trigger="interval",
            hours=settings.SCRAPE_INTERVAL_HOURS,
            id="scrape_portals_job",
            replace_existing=True
        )

        # Deadline reminders: daily at 8:00 AM IST
        self.scheduler.add_job(
            self.run_deadline_reminders,
            trigger=CronTrigger(hour=8, minute=0),
            id="deadline_reminders_job",
            replace_existing=True
        )

        # Daily digest: daily at 7:00 PM IST
        self.scheduler.add_job(
            self.run_daily_digests,
            trigger=CronTrigger(hour=19, minute=0),
            id="daily_digests_job",
            replace_existing=True
        )

        self.scheduler.start()
        logger.info("APScheduler started successfully.")

    def shutdown(self):
        """
        Stops the scheduler.
        """
        self.scheduler.shutdown()
        logger.info("APScheduler shut down.")
