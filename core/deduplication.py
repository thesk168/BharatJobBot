"""
Deduplication engine for BharatJobBot.
Generates SHA256 hashes of scraped job notice details and queries the database
to verify if the posting has been previously scraped.
"""

import hashlib
import logging
from core.database import SupabaseDB
from models.job import JobListing

logger = logging.getLogger(__name__)

def generate_job_hash(title: str, organisation: str, deadline_str: str) -> str:
    """
    Generate SHA256 hash from job parameters.
    """
    input_str = f"{title.lower().strip()}{organisation.lower().strip()}{deadline_str.strip()}"
    return hashlib.sha256(input_str.encode("utf-8")).hexdigest()

class Deduplicator:
    """
    Handles comparison of incoming listings against the Supabase database.
    """
    def __init__(self, db: SupabaseDB):
        self.db = db

    async def process_listing(self, job: JobListing) -> tuple[bool, JobListing]:
        """
        Check if a job listing already exists in the database.
        Sets the job ID to the SHA256 hash of the unique fields (title, organisation, deadline).
        Returns a tuple: (is_new, updated_job)
        """
        deadline_str = str(job.application_deadline)
        job_id = generate_job_hash(job.title, job.organisation, deadline_str)
        job.id = job_id  # Ensure the job's ID is set to the generated hash
        
        # Check against database
        exists = await self.db.job_exists(job_id)
        if exists:
            logger.debug(f"Duplicate job detected: {job.title} from {job.organisation} (ID: {job_id})")
            return False, job
        
        logger.debug(f"New job listing resolved: {job.title} from {job.organisation} (ID: {job_id})")
        return True, job
