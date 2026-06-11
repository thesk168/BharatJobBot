"""
Base scraper definition for BharatJobBot.
Contains User-Agent lists, rate-limiting helpers, retry wrapper, and settings.
"""

import abc
import asyncio
import random
import logging
from typing import List, Dict, Any
from models.job import JobListing

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Edge/122.0.0.0"
]

class BaseScraper(abc.ABC):
    """
    Abstract base class for all portals scrapers.
    Handles general configurations like user agents, retries, and errors.
    """
    def __init__(self, portal_name: str):
        self.portal_name = portal_name
        self.headers = {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://www.google.com/"
        }

    def get_random_headers(self) -> Dict[str, str]:
        """
        Return a copy of headers populated with a random User-Agent.
        """
        headers = self.headers.copy()
        headers["User-Agent"] = random.choice(USER_AGENTS)
        return headers

    async def random_delay(self):
        """
        Introduce a random sleep delay of 1 to 3 seconds to avoid rate limiting.
        """
        delay = random.uniform(1.0, 3.0)
        logger.debug(f"[{self.portal_name}] Sleeping for {delay:.2f} seconds...")
        await asyncio.sleep(delay)

    async def launch_browser(self, p):
        """
        Launch Chromium browser, falling back to system Chrome or Edge if default fails.
        """
        try:
            return await p.chromium.launch(headless=True)
        except Exception as e:
            logger.warning(f"[{self.portal_name}] Failed to launch default chromium: {e}. Trying system Chrome...")
            try:
                return await p.chromium.launch(headless=True, channel="chrome")
            except Exception as e2:
                logger.warning(f"[{self.portal_name}] Failed to launch system chrome: {e2}. Trying system Edge...")
                try:
                    return await p.chromium.launch(headless=True, channel="msedge")
                except Exception as e3:
                    logger.error(f"[{self.portal_name}] All browser launch options failed: {e3}")
                    raise e3

    @abc.abstractmethod
    async def _run_scrape(self) -> List[JobListing]:
        """
        Method that actual scrapers implement to perform the work.
        """
        pass

    async def scrape(self) -> List[JobListing]:
        """
        Execute the scraper with retry logic and error containment.
        Retries up to 3 times on failure with exponential backoff (1s, 2s, 4s).
        Returns an empty list on failure.
        """
        max_attempts = 3
        backoff = 1.0
        
        for attempt in range(1, max_attempts + 1):
            try:
                logger.info(f"[{self.portal_name}] Scrape attempt {attempt}/{max_attempts} starting...")
                if attempt > 1:
                    await asyncio.sleep(backoff)
                    backoff *= 2.0  # Exponential backoff (1s, 2s, 4s...)
                
                # Run the actual scraper logic
                results = await self._run_scrape()
                logger.info(f"[{self.portal_name}] Successfully completed. Scraped {len(results)} jobs.")
                return results
                
            except Exception as e:
                logger.error(
                    f"[{self.portal_name}] Error on attempt {attempt}: {str(e)}", 
                    exc_info=True
                )
        
        logger.error(f"[{self.portal_name}] Scraper failed after {max_attempts} attempts.")
        return []
