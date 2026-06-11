"""
Core operations package for BharatJobBot.
Contains database wrapper, deduplication logic, scheduling triggers, and notification systems.
"""
from core.database import SupabaseDB
from core.deduplication import Deduplicator, generate_job_hash
from core.notifier import Notifier
from core.scheduler import JobScheduler

__all__ = [
    "SupabaseDB",
    "Deduplicator",
    "generate_job_hash",
    "Notifier",
    "JobScheduler"
]
