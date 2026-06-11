"""
Scrapers package for BharatJobBot.
Exports all specific portal scrapers.
"""
from scrapers.base_scraper import BaseScraper
from scrapers.ssc_scraper import SSCScraper
from scrapers.upsc_scraper import UPSCScraper
from scrapers.ibps_scraper import IBPSScraper
from scrapers.railway_scraper import RailwayScraper
from scrapers.state_psc_scraper import StatePSCScraper

# Helper map to instantiate scrapers by key name
SCRAPER_MAP = {
    "ssc": SSCScraper,
    "upsc": UPSCScraper,
    "ibps": IBPSScraper,
    "railway": RailwayScraper,
    "state_psc": StatePSCScraper
}

__all__ = [
    "BaseScraper",
    "SSCScraper",
    "UPSCScraper",
    "IBPSScraper",
    "RailwayScraper",
    "StatePSCScraper",
    "SCRAPER_MAP"
]
