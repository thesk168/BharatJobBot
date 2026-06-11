# BharatJobBot Quickstart & Scraping Guide

This guide details how to quickly get **BharatJobBot** up and running, scrape live government job notifications (exam details), and start the Telegram bot service on Windows.

---

## 🚀 1. Quick Setup & Environment Activation

Ensure you have your virtual environment activated and the required dependencies installed:

```powershell
# 1. Activate the virtual environment
.\venv\Scripts\activate.ps1

# 2. Install/update required dependencies
pip install -r requirements.txt

# 3. Double-check your configuration in the .env file
# Ensure TELEGRAM_BOT_TOKEN, SUPABASE_URL, and SUPABASE_SERVICE_ROLE_KEY are set up.
```

---

## 🔍 2. Scraping Exam Details (Live Scraping)

You can manually trigger the scrapers to gather exam/job vacancy details from national and state government portals.

### Run All Scrapers in Parallel:
This will fetch active jobs from all 5 supported portals (SSC, UPSC, IBPS, Railway, UPPSC) and save them to your Supabase database:
```powershell
python main.py run-scraper all
```

### Run an Individual Scraper:
If you want to test or run a single portal scraper, use any of these commands:
```powershell
# Bank jobs (BeautifulSoup + HTTPX)
python main.py run-scraper ibps

# Uttar Pradesh PSC state jobs (BeautifulSoup + HTTPX)
python main.py run-scraper state_psc

# Central Civil Services (Playwright using system browser fallback)
python main.py run-scraper upsc

# Staff Selection Commission notices (Playwright using system browser fallback)
python main.py run-scraper ssc

# Railway Recruitment Board notices (Playwright using system browser fallback)
python main.py run-scraper railway
```

---

## 📊 3. Inspecting Scraped Exam Details

After running the scrapers, use these administrative CLI commands to verify the scraped data:

### View Scraper Run Audit Statistics:
Displays a summary of when each portal was last successfully scraped, how many new jobs were found, and if any errors occurred:
```powershell
python main.py stats
```

### Search the Database for Specific Exams:
Search for exam notice titles, qualifications, or categories (e.g. `clerk`, `civil_services`, `graduate`):
```powershell
# Text keyword search (Full-Text Search on Supabase)
python main.py search --keyword clerk

# Filtered search (by category or qualification)
python main.py search --category state_psc --qualification graduate
```

---

## 🤖 4. Running the Live Bot & Scheduler Service

To run the interactive Telegram bot and start the background scheduler loop (which automatically scrapes portals every 6 hours and sends daily updates/reminders to users):

```powershell
python main.py
```

### Checking Bot Users:
To verify who has subscribed to notifications and check their filters (e.g., categories, qualification, age limits):
```powershell
python main.py users
```

---

## 🛠️ CLI Cheat Sheet

| Command | Description | Example |
| :--- | :--- | :--- |
| `python main.py run-scraper <portal>` | Triggers scraping for `ssc`, `upsc`, `ibps`, `railway`, `state_psc`, or `all`. | `python main.py run-scraper ssc` |
| `python main.py stats` | Shows the scraping health and count of scraped listings. | `python main.py stats` |
| `python main.py search` | Searches stored jobs via keywords/filters. | `python main.py search --keyword PO` |
| `python main.py users` | Lists active subscribers and their filter criteria. | `python main.py users` |
| `python main.py` | Starts the bot long-polling loop + background scheduler. | `python main.py` |
