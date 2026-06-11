"""
JobListing and UserSubscription data models for BharatJobBot.
"""

from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, Field

class JobListing(BaseModel):
    """
    Model representing a job notice scraped from a government portal.
    """
    id: str                    # SHA256(title+org+deadline)
    title: str
    organisation: str
    category: str              # banking/railway/civil_services/state_psc/defence
    qualification: str         # graduate/12th/10th/postgraduate
    age_min: int = 18
    age_max: int = 40
    reservations: List[str] = Field(default_factory=lambda: ["General"])
    total_vacancies: int = 0
    application_start: Optional[date] = None
    application_deadline: date
    official_link: str
    scraped_at: datetime = Field(default_factory=datetime.utcnow)
    notification_sent: bool = False

    class Config:
        json_encoders = {
            date: lambda v: v.isoformat(),
            datetime: lambda v: v.isoformat()
        }

class UserSubscription(BaseModel):
    """
    Model representing a Telegram subscriber and their preferences.
    """
    telegram_id: int
    username: Optional[str] = None
    full_name: Optional[str] = None
    subscribed_at: datetime = Field(default_factory=datetime.utcnow)
    is_active: bool = True
    filter_categories: List[str] = Field(default_factory=list)
    filter_qualifications: List[str] = Field(default_factory=list)
    filter_age_max: Optional[int] = None
    filter_reservations: List[str] = Field(default_factory=list)
    notify_email: Optional[str] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }
