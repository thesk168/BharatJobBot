"""
Supabase client database wrapper for BharatJobBot.
Provides async-compatible methods for CRUD operations on jobs, users,
notifications, and scraping audit logs using the supabase-py v2 client.
"""

import asyncio
import logging
from datetime import date, datetime, timedelta
from typing import List, Optional, Any, Dict

from supabase import create_client, Client
from config.settings import settings
from models.job import JobListing, UserSubscription

logger = logging.getLogger(__name__)

class SupabaseDB:
    """
    Database client class that interacts with Supabase PostgreSQL tables.
    Executes database operations asynchronously using thread executors.
    """
    def __init__(self):
        settings.validate_keys()
        
        # Use pooler URL if provided, fall back to direct URL
        db_url = settings.SUPABASE_POOLER_URL or settings.SUPABASE_URL
        # Ensure we use the HTTP API endpoint for the Supabase HTTP client, not pg connection string
        if db_url.startswith(("postgresql://", "postgres://")):
            db_url = settings.SUPABASE_URL
            
        self.client: Client = create_client(
            db_url,
            settings.SUPABASE_SERVICE_ROLE_KEY
        )

    def _execute_sync(self, func, *args, **kwargs):
        """
        Helper to run blocking client calls in an executor.
        """
        # Uses the default loop executor
        loop = asyncio.get_event_loop()
        return loop.run_in_executor(None, lambda: func(*args, **kwargs))

    # --- Jobs Operations ---

    async def insert_job(self, job: JobListing) -> bool:
        """
        Insert a new job listing.
        Returns True if successful, False if it already exists or fails.
        """
        try:
            data = job.model_dump(mode="json")
            
            def db_call():
                return self.client.table("jobs").insert(data).execute()
            
            await self._execute_sync(db_call)
            logger.info(f"Successfully inserted job: {job.title} ({job.id})")
            return True
        except Exception as e:
            # Check for duplicate key violation (23505) in error message
            err_str = str(e)
            if "23505" in err_str or "already exists" in err_str:
                logger.debug(f"Job already exists in database: {job.id}")
            else:
                logger.error(f"Error inserting job {job.id}: {e}", exc_info=True)
            return False

    async def job_exists(self, job_id: str) -> bool:
        """
        Check if a job listing already exists by its ID hash.
        """
        try:
            def db_call():
                return self.client.table("jobs").select("id").eq("id", job_id).execute()
            
            res = await self._execute_sync(db_call)
            return len(res.data) > 0
        except Exception as e:
            logger.error(f"Error checking job existence {job_id}: {e}")
            return False

    async def get_upcoming_deadlines(self, days: int = 7) -> List[JobListing]:
        """
        Get job listings closing in the next N days.
        Queries the upcoming_deadlines view if days=7, otherwise queries jobs directly.
        """
        try:
            if days == 7:
                def db_call_view():
                    return self.client.table("upcoming_deadlines").select("*").execute()
                res = await self._execute_sync(db_call_view)
            else:
                today = date.today().isoformat()
                future = (date.today() + timedelta(days=days)).isoformat()
                
                def db_call_table():
                    return (self.client.table("jobs")
                            .select("*")
                            .gte("application_deadline", today)
                            .lte("application_deadline", future)
                            .eq("notification_sent", True)
                            .order("application_deadline", desc=False)
                            .execute())
                res = await self._execute_sync(db_call_table)
            
            return [JobListing(**row) for row in res.data]
        except Exception as e:
            logger.error(f"Error fetching upcoming deadlines: {e}")
            return []

    async def get_jobs_for_user(self, telegram_id: int) -> List[JobListing]:
        """
        Get job listings matching user subscription eligibility filters.
        Fetches all active jobs (deadline >= today) and filters them in-memory
        to handle array overlaps and value ranges gracefully.
        """
        try:
            user = await self.get_user(telegram_id)
            if not user or not user.is_active:
                return []
            
            today = date.today().isoformat()
            
            # Fetch all unsent jobs that are not expired yet
            def db_call():
                return (self.client.table("jobs")
                        .select("*")
                        .gte("application_deadline", today)
                        .eq("notification_sent", False)
                        .execute())
            
            res = await self._execute_sync(db_call)
            all_jobs = [JobListing(**row) for row in res.data]
            
            matched_jobs = []
            for job in all_jobs:
                # 1. Filter by categories
                if user.filter_categories and job.category not in user.filter_categories:
                    continue
                
                # 2. Filter by qualifications
                if user.filter_qualifications and job.qualification not in user.filter_qualifications:
                    continue
                
                # 3. Filter by age
                if user.filter_age_max is not None:
                    if job.age_min and job.age_min > user.filter_age_max:
                        continue
                
                # 4. Filter by reservations
                if user.filter_reservations and job.reservations:
                    # Check if there is any overlap
                    has_overlap = any(r in user.filter_reservations for r in job.reservations)
                    if not has_overlap:
                        continue
                
                matched_jobs.append(job)
                
            return matched_jobs
        except Exception as e:
            logger.error(f"Error filtering jobs for user {telegram_id}: {e}")
            return []

    async def mark_notification_sent(self, job_id: str):
        """
        Mark a job notification as sent so it is not resent in future broadcasts.
        """
        try:
            def db_call():
                return self.client.table("jobs").update({"notification_sent": True}).eq("id", job_id).execute()
            await self._execute_sync(db_call)
            logger.debug(f"Marked job {job_id} as notification sent.")
        except Exception as e:
            logger.error(f"Error marking notification sent for {job_id}: {e}")

    async def search_jobs(self, query: str) -> List[JobListing]:
        """
        Search jobs using full-text search RPC.
        """
        try:
            def db_call():
                return self.client.rpc("search_jobs", {"query": query}).execute()
            
            res = await self._execute_sync(db_call)
            return [JobListing(**row) for row in res.data]
        except Exception as e:
            logger.error(f"Error searching jobs with query '{query}': {e}")
            return []

    # --- Users Operations ---

    async def upsert_user(self, user: UserSubscription):
        """
        Upsert user subscription data.
        """
        try:
            data = user.model_dump(mode="json")
            
            def db_call():
                return self.client.table("users").upsert(data).execute()
            
            await self._execute_sync(db_call)
            logger.info(f"Upserted user: {user.telegram_id} (active: {user.is_active})")
        except Exception as e:
            logger.error(f"Error upserting user {user.telegram_id}: {e}")

    async def get_user(self, telegram_id: int) -> Optional[UserSubscription]:
        """
        Retrieve a single user subscription details.
        """
        try:
            def db_call():
                return self.client.table("users").select("*").eq("telegram_id", telegram_id).execute()
            
            res = await self._execute_sync(db_call)
            if res.data:
                return UserSubscription(**res.data[0])
            return None
        except Exception as e:
            logger.error(f"Error getting user {telegram_id}: {e}")
            return None

    async def get_all_active_users(self) -> List[UserSubscription]:
        """
        Get all active Telegram subscribers.
        """
        try:
            def db_call():
                return self.client.table("users").select("*").eq("is_active", True).execute()
            
            res = await self._execute_sync(db_call)
            return [UserSubscription(**row) for row in res.data]
        except Exception as e:
            logger.error(f"Error fetching active users: {e}")
            return []

    async def update_user_filters(self, telegram_id: int, filters: dict):
        """
        Update user-specific filters in the database.
        """
        try:
            def db_call():
                return self.client.table("users").update(filters).eq("telegram_id", telegram_id).execute()
            
            await self._execute_sync(db_call)
            logger.info(f"Updated filters for user {telegram_id}: {filters}")
        except Exception as e:
            logger.error(f"Error updating filters for user {telegram_id}: {e}")

    async def deactivate_user(self, telegram_id: int):
        """
        Deactivate subscription for a Telegram user.
        """
        try:
            def db_call():
                return self.client.table("users").update({"is_active": False}).eq("telegram_id", telegram_id).execute()
            
            await self._execute_sync(db_call)
            logger.info(f"Deactivated user: {telegram_id}")
        except Exception as e:
            logger.error(f"Error deactivating user {telegram_id}: {e}")

    async def update_last_request(self, telegram_id: int):
        """
        Update last_request_at timestamp for cooldown tracking.
        """
        try:
            def db_call():
                return self.client.table("users").update(
                    {"last_request_at": datetime.utcnow().isoformat()}
                ).eq("telegram_id", telegram_id).execute()
            await self._execute_sync(db_call)
        except Exception as e:
            logger.error(f"Error updating last request timestamp for {telegram_id}: {e}")

    async def is_user_in_cooldown(self, telegram_id: int) -> bool:
        """
        Check if user made a request within COOLDOWN_SECONDS.
        """
        try:
            def db_call():
                return self.client.table("users").select(
                    "last_request_at"
                ).eq("telegram_id", telegram_id).single().execute()
            result = await self._execute_sync(db_call)
            
            if not result.data or not result.data.get("last_request_at"):
                return False
                
            ts_str = result.data["last_request_at"].replace("Z", "+00:00")
            last = datetime.fromisoformat(ts_str)
            if last.tzinfo is not None:
                last = last.replace(tzinfo=None)
                
            elapsed = (datetime.utcnow() - last).total_seconds()
            return elapsed < settings.COMMAND_COOLDOWN_SECONDS
        except Exception as e:
            logger.error(f"Error checking cooldown status for {telegram_id}: {e}")
            return False

    # --- Notifications Operations ---

    async def log_notification(self, telegram_id: int, job_id: str, notif_type: str):
        """
        Log a delivered notification run.
        """
        try:
            data = {
                "telegram_id": telegram_id,
                "job_id": job_id,
                "notification_type": notif_type
            }
            
            def db_call():
                return self.client.table("notifications").insert(data).execute()
            
            await self._execute_sync(db_call)
        except Exception as e:
            logger.error(f"Error logging notification for user {telegram_id}, job {job_id}: {e}")

    async def was_notified(self, telegram_id: int, job_id: str) -> bool:
        """
        Check if a user has already received notification for a specific job.
        """
        try:
            def db_call():
                return (self.client.table("notifications")
                        .select("id")
                        .eq("telegram_id", telegram_id)
                        .eq("job_id", job_id)
                        .execute())
            
            res = await self._execute_sync(db_call)
            return len(res.data) > 0
        except Exception as e:
            logger.error(f"Error checking notification status for user {telegram_id}, job {job_id}: {e}")
            return False

    # --- Scrape Run Audit Operations ---

    async def start_scrape_run(self, portal: str) -> int:
        """
        Log start of a scraper execution. Returns the database primary key ID.
        """
        try:
            data = {
                "portal": portal,
                "started_at": datetime.utcnow().isoformat(),
                "completed_at": None,
                "count_new": 0,
                "count_duplicate": 0,
                "count_errors": 0
            }
            
            def db_call():
                return self.client.table("scrape_runs").insert(data).execute()
            
            res = await self._execute_sync(db_call)
            if res.data:
                return res.data[0]["id"]
            return 0
        except Exception as e:
            logger.error(f"Error starting scrape run for portal {portal}: {e}")
            return 0

    async def complete_scrape_run(self, run_id: int, stats: dict):
        """
        Update the log of a completed scrape run.
        """
        if not run_id:
            return
        try:
            data = {
                "completed_at": datetime.utcnow().isoformat(),
                "count_new": stats.get("count_new", 0),
                "count_duplicate": stats.get("count_duplicate", 0),
                "count_errors": stats.get("count_errors", 0),
                "error_details": stats.get("error_details", None)
            }
            
            def db_call():
                return self.client.table("scrape_runs").update(data).eq("id", run_id).execute()
            
            await self._execute_sync(db_call)
        except Exception as e:
            logger.error(f"Error completing scrape run {run_id}: {e}")

    async def get_scrape_health(self) -> List[Dict[str, Any]]:
        """
        Fetch metrics from the scrape_health view.
        """
        try:
            def db_call():
                return self.client.table("scrape_health").select("*").execute()
            
            res = await self._execute_sync(db_call)
            return res.data
        except Exception as e:
            logger.error(f"Error fetching scrape health summary: {e}")
            return []
