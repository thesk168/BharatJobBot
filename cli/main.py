"""
CLI Interface for BharatJobBot.
Provides administrative commands for searching jobs, manually running scrapers,
checking database statistics, and listing active subscribers.
"""

import asyncio
import click
import logging
from datetime import date, datetime, timedelta

from core.database import SupabaseDB
from core.scheduler import JobScheduler
from models.job import JobListing

logger = logging.getLogger("bharatjob.cli")

db = SupabaseDB()

def coroutine(f):
    """
    Decorator to run async functions inside click commands.
    """
    def wrapper(*args, **kwargs):
        return asyncio.run(f(*args, **kwargs))
    return wrapper

@click.group(name="bharatjob")
@click.option("--log-level", default="INFO", help="Set logging level.")
def cli(log_level: str):
    """
    BharatJobBot Command Line Administrative Tool.
    """
    logging.basicConfig(
        level=getattr(logging, log_level.upper()),
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )

@cli.command(name="search")
@click.option("--category", default=None, help="Filter jobs by category (banking/railway/civil_services/state_psc/defence).")
@click.option("--qualification", default=None, help="Filter jobs by qualification (graduate/12th/10th/postgraduate).")
@click.option("--keyword", default=None, help="Search jobs using text keywords via FTS.")
@click.option("--days", default=None, type=int, help="Limit search to jobs closing in next N days.")
@coroutine
async def search_jobs_cmd(category: str, qualification: str, keyword: str, days: int):
    """
    Search job notices in the Supabase database.
    """
    click.echo(f"🔍 Searching database... (Filters: category={category}, qualification={qualification}, keyword={keyword}, days={days})")
    
    jobs = []
    if keyword:
        # FTS query
        jobs = await db.search_jobs(keyword)
    else:
        # Fetch all future jobs and filter manually
        today = date.today().isoformat()
        try:
            def get_all():
                return db.client.table("jobs").select("*").gte("application_deadline", today).execute()
            res = await db._execute_sync(get_all)
            jobs = [JobListing(**row) for row in res.data]
        except Exception as e:
            click.echo(f"Error connecting to Supabase: {e}", err=True)
            return

    # Apply manual criteria
    filtered_jobs = []
    for job in jobs:
        if category and job.category.lower() != category.lower():
            continue
        if qualification and job.qualification.lower() != qualification.lower():
            continue
        if days is not None:
            max_date = date.today() + timedelta(days=days)
            if job.application_deadline > max_date:
                continue
        filtered_jobs.append(job)

    if not filtered_jobs:
        click.echo("❌ No matching job listings found.")
        return

    # Print results
    click.echo(f"\nFound {len(filtered_jobs)} matching job listings:\n")
    for idx, job in enumerate(filtered_jobs, 1):
        click.echo(
            f"{idx}. {job.title}\n"
            f"   🏢 Org: {job.organisation} | 🎓 Qualification: {job.qualification} | 👥 Vacancies: {job.total_vacancies}\n"
            f"   📅 Deadline: {job.application_deadline} | 🔗 Link: {job.official_link}\n"
        )

@cli.command(name="stats")
@coroutine
async def stats_cmd():
    """
    Display portal scraping health statistics from Supabase view.
    """
    click.echo("📊 Fetching scraper health summary...")
    health_records = await db.get_scrape_health()
    
    if not health_records:
        click.echo("❌ No scraping stats found. Run a scraper first.")
        return

    headers = ["Portal", "Last Successful Run", "Total New Jobs", "Total Errors"]
    rows = []
    for r in health_records:
        last_run = r.get("last_successful_run", "Never")
        if last_run and last_run != "Never":
            # Format datetime ISO string nicely
            try:
                dt = datetime.fromisoformat(last_run.replace("Z", "+00:00"))
                last_run = dt.strftime("%Y-%m-%d %H:%M:%S")
            except Exception:
                pass
        
        rows.append([
            r.get("portal", "Unknown").upper(),
            last_run,
            r.get("total_new_jobs", 0),
            r.get("total_errors", 0)
        ])
    
    # Render table simply
    click.echo(f"\n{headers[0]:<12} | {headers[1]:<22} | {headers[2]:<15} | {headers[3]:<12}")
    click.echo("-" * 71)
    for r in rows:
        click.echo(f"{r[0]:<12} | {r[1]:<22} | {r[2]:<15} | {r[3]:<12}")
    click.echo("")

@cli.command(name="run-scraper")
@click.argument("portal")
@coroutine
async def run_scraper_cmd(portal: str):
    """
    Manually trigger a job scraping execution for PORTAL (ssc/upsc/ibps/railway/state_psc/all).
    """
    portal_clean = portal.lower().strip()
    
    if portal_clean != "all" and portal_clean not in ["ssc", "upsc", "ibps", "railway", "state_psc"]:
        click.echo("❌ Invalid portal name. Choices are: ssc, upsc, ibps, railway, state_psc, all")
        return
        
    click.echo(f"🚀 Manually triggering scraping cycle for: {portal_clean.upper()}...")
    scheduler = JobScheduler(db)
    
    if portal_clean == "all":
        await scheduler.run_scrape_cycle()
    else:
        await scheduler.run_scrape_cycle(portal_clean)
        
    click.echo("🏁 Scraping execution complete.")

@cli.command(name="users")
@coroutine
async def users_cmd():
    """
    Show active subscribers count and preferences details.
    """
    click.echo("👤 Retrieving active subscriber demographics...")
    users = await db.get_all_active_users()
    
    if not users:
        click.echo("No active subscribers found in database.")
        return
        
    click.echo(f"\nTotal Active Subscribers: {len(users)}\n")
    headers = ["Telegram ID", "Username", "Categories", "Qualifications", "Age Limit"]
    
    click.echo(f"{headers[0]:<15} | {headers[1]:<15} | {headers[2]:<30} | {headers[3]:<25} | {headers[4]:<10}")
    click.echo("-" * 105)
    for u in users:
        username = u.username or "None"
        cats = ",".join(u.filter_categories) if u.filter_categories else "All"
        quals = ",".join(u.filter_qualifications) if u.filter_qualifications else "All"
        age = str(u.filter_age_max) if u.filter_age_max is not None else "None"
        click.echo(f"{u.telegram_id:<15} | {username:<15} | {cats:<30} | {quals:<25} | {age:<10}")
    click.echo("")

if __name__ == "__main__":
    cli()
