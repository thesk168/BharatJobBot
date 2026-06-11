"""
Configuration settings for BharatJobBot.
Loads environment variables from .env file or environment.
"""

from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    """
    Application settings loaded from environment variables and .env file.
    """
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_ADMIN_CHAT_ID: str = ""
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    
    # Supabase connection pooler (e.g. PgBouncer port 6543 URL)
    SUPABASE_POOLER_URL: str = ""
    
    # Rate Limiting Configurations
    COMMAND_COOLDOWN_SECONDS: int = 10
    SCRAPER_CONCURRENCY_LIMIT: int = 3
    
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    
    SCRAPE_INTERVAL_HOURS: int = 6
    LOG_LEVEL: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    def validate_keys(self) -> None:
        """
        Verify that all required environment variables are set.
        Raises ValueError if critical values are missing.
        """
        missing = []
        if not self.TELEGRAM_BOT_TOKEN:
            missing.append("TELEGRAM_BOT_TOKEN")
        
        # We need either SUPABASE_URL or SUPABASE_POOLER_URL
        if not self.SUPABASE_URL and not self.SUPABASE_POOLER_URL:
            missing.append("SUPABASE_URL or SUPABASE_POOLER_URL")
            
        if not self.SUPABASE_SERVICE_ROLE_KEY:
            missing.append("SUPABASE_SERVICE_ROLE_KEY")
        if missing:
            raise ValueError(f"Missing required configuration variables: {', '.join(missing)}")

settings = Settings()
