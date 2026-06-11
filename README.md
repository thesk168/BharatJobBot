---
title: BharatJobBot
emoji: 💼
colorFrom: indigo
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
---

# BharatJobBot


[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Supabase](https://img.shields.io/badge/Database-Supabase-green.svg)](https://supabase.com)
[![Render](https://img.shields.io/badge/Deployment-Render-blueviolet.svg)](https://render.com)
[![Telegram Bot](https://img.shields.io/badge/Bot-Telegram-blue.svg)](https://telegram.org)
[![Maintained](https://img.shields.io/badge/Maintained-yes-green.svg)](https://github.com/)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

![BharatJobBot Banner](assets/banner.png)

BharatJobBot is an enterprise-grade, fully automated government job alert aggregator and customized Telegram notification bot. Specially designed for Indian competitive exam aspirants, it continuously monitors, extracts, parses, and delivers personalized recruitment updates from multiple national and state portals. The system leverages Playwright and BeautifulSoup for robust scraping, implements an asynchronous scheduling loop, validates scraped entries through Pydantic schemas, and manages state, user preferences, and full-text searches using a cloud-hosted Supabase PostgreSQL backend.

---

## 2. Live Demo

Try the bot: [@BharatJobBot_bot](https://t.me/BharatJobBot_bot) on Telegram

---

## 3. Problem Statement

Every year, over **40 million aspirants** in India spend hundreds of hours navigating a chaotic web of recruitment portals. Important exam bodies like the Union Public Service Commission (UPSC), Staff Selection Commission (SSC), Institute of Banking Personnel Selection (IBPS), Railway Recruitment Board (RRB), and dozens of state-level Public Service Commissions (PSCs) operate independent, slow, and fragmented portals.

A typical candidate, like an **SSC aspirant in Lucknow**, must manually check up to 8 different portals every single morning before college to ensure they don't miss an application window. Even then, due to website crashes, browser incompatibility, or obscure notices, she is highly likely to miss crucial updates—such as missing the SSC CGL 2024 notification by 3 days and losing an entire year of eligibility.

> [!CAUTION]
> *"No RSS feeds. No APIs. No consistency."* Government websites rely on legacy layouts that change without notice, making automated tracking difficult and manual tracking painful.

### Portal Tracking Demographics

| Exam Body | Portals to Monitor | Avg Vacancies/Year | Typical Applicants |
| :--- | :--- | :--- | :--- |
| **SSC** | 1 (ssc.gov.in notice board) | 15,000 - 30,000 | 3 - 4 Million |
| **UPSC** | 1 (upsc.gov.in active exams) | 1,000 - 1,500 | 1 - 1.2 Million |
| **IBPS** | 1 (ibps.in scrolling news alerts) | 10,000 - 20,000 | 1.5 - 2 Million |
| **Railways (RRB)** | 21 (individual regional boards) | 10,000 - 50,000 | 10 - 20 Million |
| **State PSCs** | 28+ (separate state portals) | 200 - 1,000 per state | 300K - 800K per state |

---

## 4. Features

*   🔄 **Multi-Portal Scraping:** Uses custom scrapers triggered via an async worker. Static portals are scraped using `httpx` and `BeautifulSoup` for speed, while dynamic JavaScript-heavy portals (like SSC and UPSC) utilize headless `Playwright` to handle client-side rendering.
*   ⚡ **Intelligent Cryptographic Deduplication:** Generates a unique SHA256 signature for every scraped job listing based on stable fields (title, organisation, and deadline). The database enforces primary key uniqueness and the client queries existence prior to transaction calls, preventing spam.
*   🎯 **Personalized Eligibility Filters:** Aspiring candidates configure age limits, academic qualifications (10th, 12th, Graduate, Postgraduate), and reservation categories. The bot matches these attributes dynamically against scraped posts using in-memory vector array checks.
*   🚨 **Deadline Reminders:** Evaluates application closing dates against the database via a Postgres Cron-like view, automatically compiling a list of exams closing in the next 7 days and warning affected candidates every morning at 8:00 AM IST.
*   📬 **Consolidated Daily Digests:** An automated daily task compiles all newly discovered jobs added within the past 24 hours. At 7:00 PM IST, it delivers a styled summary to users via Telegram message and HTML-formatted emails through SMTP.
*   🔍 **Full-Text Search:** Users execute ranked keyword queries against a PostgreSQL database. The backend updates a GIN-indexed `tsvector` automatically when jobs are inserted, matching queries using `plainto_tsquery` and ranking with `ts_rank`.
*   🛠️ **Administrative Command Line Interface:** Built with Click, the admin CLI interacts directly with the database view. Admins trigger isolated scraper runs, check scrape history health logs, search jobs, and monitor registered user demographics.

---

## 5. Architecture Diagram

```text
Portals (SSC/UPSC/IBPS/RRB/PSC)
           ↓
Playwright / BeautifulSoup Scrapers
           ↓
Deduplication Engine (SHA256 hash)
           ↓
Supabase (PostgreSQL) ←──────→ Full-Text Search (tsvector)
├── jobs table
├── users table
├── notifications log
└── scrape_runs audit
           ↓
APScheduler (6hr scrape / 8AM reminders / 7PM digest)
           ↓
┌──────────────────┬──────────────────┬──────────┐
│  Telegram Bot    │    Email SMTP    │ CLI Tool │
└──────────────────┴──────────────────┴──────────┘
```

---

## 5.5 Rate Limiting & Scaling Architecture

To scale the bot from a few users to tens of thousands of active aspirants, BharatJobBot implements four distinct rate limiting and scale mitigation layers.

### Layer 1 — Telegram API Rate Limiting
Telegram enforces a strict limit of 30 messages/second globally and 1 message/second per individual chat. Violating these bounds results in a `429 Too Many Requests` response.
*   **Implementation:** The bot leverages `python-telegram-bot`'s native `AIORateLimiter` when initializing the application:
    ```python
    from telegram.ext import AIORateLimiter

    application = (
        Application.builder()
        .token(settings.TELEGRAM_BOT_TOKEN)
        .rate_limiter(AIORateLimiter(max_retries=3))
        .build()
    )
    ```
    This intercepts all outgoing messages, placing broadcasts into an internal queue with appropriate delays and automatically retrying failed requests.

### Layer 2 — Supabase / PostgreSQL Connection Pooling
The Supabase database free tier enforces a maximum concurrent limit of 60 direct connections (port 5432). High concurrent user activity or scraping threads would exhaust this pool immediately.
*   **Implementation:** The backend routes queries through Supabase's built-in PgBouncer pooler (port 6543) in Transaction mode, enabling thousands of client-side queries to multiplex safely into a smaller pool of active server connections.
    ```ini
    # WRONG - direct connection, hits 60 connection limit
    SUPABASE_URL=https://xxxx.supabase.co
    
    # CORRECT - PgBouncer pooler, handles thousands of concurrent client runs
    SUPABASE_POOLER_URL=postgresql://postgres.xxxx:[password]@aws-0-ap-south-1.pooler.supabase.com:6543/postgres?pgbouncer=true
    ```

### Layer 3 — Scraper Concurrency Control
Running all 5 scrapers concurrently could overload local resources or trigger IP blocks/bans on government portals due to sudden bursts.
*   **Implementation:** Scraper executions are throttled using an `asyncio.Semaphore(3)` limit combined with randomized request spacing (1 to 3 seconds):
    ```python
    scrape_semaphore = asyncio.Semaphore(settings.SCRAPER_CONCURRENCY_LIMIT)

    async def run_scraper_safe(scraper):
        async with scrape_semaphore:
            return await scraper.scrape()

    results = await asyncio.gather(*[run_scraper_safe(s) for s in scrapers])
    ```

### Layer 4 — Per-User Command Cooldown
Prevents malicious or spammy users from hammering the `/search` command and exhausting database compute resources.
*   **Implementation:** Subscriptions include a `last_request_at` timestamp in Supabase that is checked on every query. The bot checks whether the user's cooldown window is active before performing a database look-up:
    ```python
    async def update_last_request(self, telegram_id: int):
        self.client.table("users").update(
            {"last_request_at": datetime.utcnow().isoformat()}
        ).eq("telegram_id", telegram_id).execute()

    async def is_user_in_cooldown(self, telegram_id: int) -> bool:
        result = self.client.table("users").select("last_request_at").eq("telegram_id", telegram_id).single().execute()
        if not result.data or not result.data.get("last_request_at"):
            return False
        last = datetime.fromisoformat(result.data["last_request_at"])
        return (datetime.utcnow() - last).seconds < settings.COMMAND_COOLDOWN_SECONDS
    ```

### Scaling Limits Matrix

| Limit | Free Tier Cap | Our Solution | Handles Up To |
| :--- | :--- | :--- | :--- |
| **Telegram messages/sec** | 30 global | `AIORateLimiter` (auto-queue) | Unlimited (queued) |
| **Supabase DB connections** | 60 direct | PgBouncer port 6543 | ~10,000 concurrent |
| **Scraper concurrency** | IP ban risk | `asyncio.Semaphore(3)` | Safe indefinitely |
| **Per-user `/search` spam** | No native limit | In-memory & DB Cooldown checking | Any scale |

---

## 6. Tech Stack

| Tool | Purpose | Why This Choice |
| :--- | :--- | :--- |
| **Python 3.11+** | Core Logic & Scrapers | Extensive scraping libraries, async capabilities, and clean syntax. |
| **Playwright (Async)** | Dynamic JS Rendering | Bypasses complex JS page loads on portals like SSC and Railway. |
| **BeautifulSoup4 & httpx** | Static HTML Parsing | Fast, lightweight requests for static pages like IBPS. |
| **Supabase (PostgreSQL)** | DB & Full-Text Search | Offers hosted PostgreSQL, relational integrity, RLS, and built-in search. |
| **APScheduler** | Job Scheduling | Async-compatible scheduler for multi-interval background tasks. |
| **python-telegram-bot** | Bot Interface | Robust async library supporting inline keyboards and conversations. |
| **Pydantic v2** | Data Validation | Strict typing and validation for incoming scraped postings. |

---

## 7. Supported Portals

| Portal | URL | Method | Status |
| :--- | :--- | :--- | :--- |
| Staff Selection Commission (SSC) | `https://ssc.gov.in/` | Playwright (Async) | Active |
| Union Public Service Commission (UPSC) | `https://www.upsc.gov.in/` | Playwright (Async) | Active |
| Institute of Banking Personnel (IBPS) | `https://www.ibps.in/` | BeautifulSoup + HTTPX | Active |
| Railway Recruitment Board (RRB) | `https://rrbcdg.gov.in/` | Playwright (Async) | Active |
| Uttar Pradesh PSC (UPPSC) | `https://uppsc.up.nic.in/` | BeautifulSoup + HTTPX | Active |

---

## 8. Project Structure

```text
bharatjobbot/
├── .env.example                       # Template for environment variables
├── .gitignore                         # Standard git ignore definitions
├── main.py                            # Main application entry point (Bot + Scheduler / CLI)
├── README.md                          # Project documentation
├── requirements.txt                   # Dependency libraries (pinned)
├── bot/
│   ├── __init__.py
│   ├── commands.py                    # Handlers for bot commands (/start, /upcoming...)
│   └── telegram_bot.py                # Setup for ConversationHandler & Inline keyboards
├── cli/
│   ├── __init__.py
│   └── main.py                        # Click-based command line interface
├── config/
│   ├── __init__.py
│   └── settings.py                    # Settings loader using Pydantic Settings
├── core/
│   ├── __init__.py
│   ├── database.py                    # Supabase database async wrapper
│   ├── deduplication.py               # SHA256 deduplication logic
│   ├── notifier.py                    # Telegram and Email dispatch handlers
│   └── scheduler.py                   # APScheduler background automation triggers
├── models/
│   ├── __init__.py
│   └── job.py                         # Pydantic models (JobListing, UserSubscription)
├── scrapers/
│   ├── __init__.py                    # Scraper registry
│   ├── base_scraper.py                # Abstract class with User-Agents & retry logic
│   ├── ibps_scraper.py                # BeautifulSoup scraper for IBPS
│   ├── railway_scraper.py             # Playwright scraper for RRB
│   ├── ssc_scraper.py                 # Playwright scraper for SSC
│   ├── state_psc_scraper.py           # BeautifulSoup scraper for UPPSC
│   └── upsc_scraper.py                # Playwright scraper for UPSC
└── supabase/
    └── schema.sql                     # Supabase database initialization SQL
```

---

## 9. Supabase Setup

![Supabase SQL Editor](assets/supabase-setup.png)

1. Create a free account and database project at [Supabase.com](https://supabase.com).
2. Open the **SQL Editor** in the Supabase Dashboard.
3. Paste the contents of [supabase/schema.sql](file:///d:/poftfolio%20projects/BharatJobBot/supabase/schema.sql) and click **Run**.
4. Go to **Project Settings** -> **API**.
5. Copy your **Project URL** and the **service_role** API key.
6. Save these values into your `.env` file.

> [!WARNING]
> **⚠️ IMPORTANT:** Always use the `service_role` key on the server side (in `.env`). Never expose this key in frontend client code or commit it to a public GitHub repository. The `anon` key is strictly for frontend client-side apps under Row Level Security constraints.

### Troubleshooting Database Connections

*   **Error: `relation "jobs" does not exist`**
    *   *Cause:* The database tables were not created.
    *   *Fix:* Make sure you pasted and successfully executed the full contents of `supabase/schema.sql` inside the Supabase SQL editor.
*   **Error: `JWT expired`**
    *   *Cause:* The credentials token is invalid or expired.
    *   *Fix:* Go to the API settings tab in the Supabase dashboard, regenerate your service_role token, and update the `.env` file.
*   **Error: `Too many connections`**
    *   *Cause:* You hit the direct connection limit (60 direct requests) on the Supabase free tier.
    *   *Fix:* Ensure you configure and use the PgBouncer pooler URL (port 6543) in your `SUPABASE_POOLER_URL` environment configuration instead of direct postgres connections.

---

## 10. Local Setup

### Prerequisites
*   Python 3.11 or higher
*   Git

### Installation
1. Clone the repository and navigate to the project directory:
   ```bash
   git clone https://github.com/yourusername/BharatJobBot.git
   cd BharatJobBot
   ```
2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On macOS/Linux:
   source venv/bin/activate
   ```
3. Install required packages:
   ```bash
   pip install -r requirements.txt
   ```
4. Install Playwright browser binaries:
   ```bash
   playwright install chromium
   ```
5. Copy `.env.example` to `.env` and fill in your credentials:
   ```bash
   copy .env.example .env
   ```

### Quick Sanity Check
Confirm that your environment is loading and database credentials communicate successfully:
```bash
python main.py stats
```
*Expected Output:*
```text
Portal       | Last Successful Run    | Total New Jobs  | Total Errors
-----------------------------------------------------------------------
(Empty table/0 rows, confirming successful database connectivity without tables error)
```

### Common Errors and Fixes

*   **`playwright._impl._errors.Error: Executable doesn't exist`**
    *   *Fix:* Playwright browser packages were not downloaded. Run `playwright install chromium` inside your active virtual environment.
*   **`supabase.lib.errors.APIError: Invalid API key`**
    *   *Fix:* Double check that `SUPABASE_SERVICE_ROLE_KEY` in `.env` is copy-pasted correctly and has no trailing whitespaces.
*   **`Port 5432 connection refused` / Connection Timeout**
    *   *Fix:* Port 5432 is blocked by local firewalls or the connection limit is reached. Switch your connection URL in `.env` to route through port 6543 (PgBouncer pooler).

---

## 11. Bot Commands

| Command | Description |
| :--- | :--- |
| `/start` | Welcome message and features tour. |
| `/subscribe` | Launches the conversation wizard to set filters. |
| `/filter` | Opens the interactive inline keyboard to update current filters. |
| `/upcoming` | Lists active jobs closing within the next 7 days. |
| `/search <keyword>` | Search vacancies via full-text query. |
| `/unsubscribe` | Deactivates notifications (is_active = false). |
| `/help` | Lists available commands. |

---

## 12. CLI Usage

Run administrative tasks directly from your terminal using Click.

### Search Jobs
```bash
python main.py search --category banking --qualification graduate
```
*Example Output:*
```text
Found 1 matching job listings:
1. Common Recruitment Process for Recruitment of Probationary Officers (CRP PO/MT-XVI)
   🏢 Org: Institute of Banking Personnel Selection (IBPS) | 🎓 Qualification: graduate | 👥 Vacancies: 4458
   📅 Deadline: 2026-06-30 | 🔗 Link: https://www.ibps.in/
```

### View Portal Scraping Health
```bash
python main.py stats
```
*Example Output:*
```text
Portal       | Last Successful Run    | Total New Jobs  | Total Errors
-----------------------------------------------------------------------
SSC          | 2026-06-10 01:30:15    | 2               | 0
UPSC         | 2026-06-10 01:32:00    | 2               | 0
IBPS         | 2026-06-10 01:33:10    | 2               | 0
RAILWAY      | 2026-06-10 01:34:05    | 2               | 0
STATE PSC    | 2026-06-10 01:35:12    | 2               | 0
```

### Manually Run Scraper
```bash
python main.py run-scraper ssc
```

### List Active Subscribers Demographics
```bash
python main.py users
```
*Example Output:*
```text
Total Active Subscribers: 1

Telegram ID     | Username        | Categories                     | Qualifications            | Age Limit 
---------------------------------------------------------------------------------------------------------
123456789       | ramesh_dev      | civil_services,railway         | graduate                  | 28        
```

---

## 13. Deployment on Render.com

For production deployment, deploy the application as a **Render Background Worker** rather than a Web Service.

> [!NOTE]
> **Render Background Worker vs Web Service:** Web Services on Render's free tier sleep after 15 minutes of inactivity. Background Workers remain active continuously as long as the process is running, which is required for APScheduler triggers to fire on time.

### `render.yaml` Configuration (IaC)
Define your infrastructure as code using this manifest:

```yaml
services:
  - type: worker
    name: bharatjobbot
    runtime: python
    buildCommand: pip install -r requirements.txt && playwright install chromium
    startCommand: python main.py
    envVars:
      - key: TELEGRAM_BOT_TOKEN
        sync: false
      - key: SUPABASE_URL
        sync: false
      - key: SUPABASE_SERVICE_ROLE_KEY
        sync: false
```

### Post-Deployment Verification Steps
1. Open Telegram, search for your bot username, and send the `/start` command. It should reply within 5 seconds.
2. Check the logs dashboard on Render to verify the entries `"Scheduler started successfully"` and `"Bot polling started"` appear.
3. Verify notifications by executing a stats lookup locally pointing to the remote Supabase database:
   ```bash
   python main.py stats
   ```

---

## 14. Deduplication Algorithm

To prevent sending duplicate notifications for identical vacancies reposted or updated slightly, the system computes a SHA256 hash using the lowercase values of three stable identifiers: `title`, `organisation`, and `application_deadline`.

```python
import hashlib

def generate_job_hash(title: str, organisation: str, deadline_str: str) -> str:
    input_str = f"{title.lower().strip()}{organisation.lower().strip()}{deadline_str.strip()}"
    return hashlib.sha256(input_str.encode("utf-8")).hexdigest()
```
The hash acts as the `PRIMARY KEY` in the database. When a scraper completes, `db.job_exists(hash)` verifies uniqueness before inserting.

---

## 15. Adding a New Scraper

Adding a new government recruitment board is simple. Follow this 5-step guide:

1. Create a new file under `scrapers/` (e.g. `scrapers/defence_scraper.py`).
2. Inherit from the `BaseScraper` class.
3. Implement the `async def _run_scrape(self) -> List[JobListing]` method.
4. Parse the notices and map them to the Pydantic `JobListing` structure.
5. Register the scraper in `scrapers/__init__.py` inside the `SCRAPER_MAP` dictionary.

---

## 16. FAQ

**Q: Will government portals block my scraper?**
**A:** We mitigate this threat by using three defenses: rotating User-Agents across a pool, injecting randomized delays (1 to 3 seconds) between page fetches, and placing a semaphore bottleneck limiting concurrent scraper execution. If a portal blocks you, the scraper logs the error to `logs/bharatjobbot.log` and continues execution without crashing the supervisor loop.

**Q: Is this legal to scrape?**
**A:** Yes. These are public-facing government portals containing vacancy alerts, with no Terms of Service prohibiting automated indexation. The bot collects publicly available metadata—it does not authenticate, bypass access walls, or touch proprietary data.

**Q: Can I self-host instead of Render?**
**A:** Absolutely. Any virtual private server running Linux (such as DigitalOcean, Hetzner, or AWS EC2) will work. Run the main process in the background using `screen` or `tmux`, or configure it as a `systemd` daemon.

**Q: What happens if Supabase goes down?**
**A:** Scrapers will catch execution exceptions, log them, and terminate safely. The Telegram bot will still respond to static commands, but search queries will return empty values. The scheduler automatically retries the scraping run on the next 6-hour interval.

---

## 17. Contributing

1. Fork the Project.
2. Create your Feature Branch (`git checkout -b feature/AmazingFeature`).
3. Commit your Changes (`git commit -m 'Add some AmazingFeature'`).
4. Push to the Branch (`git push origin feature/AmazingFeature`).
5. Open a Pull Request.

---

## 18. License

Distributed under the MIT License. See `LICENSE` for more information.

---

## 19. Author

Built with ❤️ in Mumbai by **Soham kadam**.

If this project helped you, give it a ⭐ — it helps other aspirants find it.
