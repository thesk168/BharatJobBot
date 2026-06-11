# BharatJobBot Production Deployment Guide

This document describes how to deploy **BharatJobBot** to a live, production server ("real world live") to run continuously 24/7.

---

## 🏗️ Deployment Architecture Overview

In production, the app runs as a **Background Daemon**. 
* Unlike standard web applications, BharatJobBot does **not** listen on an HTTP port.
* It maintains a persistent polling connection to the Telegram Bot API and runs an active `APScheduler` event loop to scrape government portals periodically (every 6 hours).

---

## 🚀 Option A: Deploying on Render.com (Recommended & Easiest)

Render is an excellent platform for hosting background workers. Since Render Web Services sleep after 15 minutes of inactivity on the free tier, you **must deploy this as a Background Worker**.

### Step 1: Create a Render Background Worker
1. Go to the [Render Dashboard](https://dashboard.render.com/) and click **New > Background Worker**.
2. Connect your GitHub repository containing the bot code.
3. Configure the service settings:
   * **Name**: `bharatjobbot`
   * **Runtime**: `Python`
   * **Build Command**: 
     ```bash
     pip install -r requirements.txt && playwright install chromium
     ```
   * **Start Command**: 
     ```bash
     python main.py
     ```

### Step 2: Add Environment Variables
Add your production configuration variables in the Render settings panel:

| Key | Value | Note |
| :--- | :--- | :--- |
| `TELEGRAM_BOT_TOKEN` | *Your production bot token* | Get from [@BotFather](https://t.me/BotFather) |
| `TELEGRAM_ADMIN_CHAT_ID` | *Your admin Telegram user ID* | For system audit alerts |
| `SUPABASE_URL` | `https://xxxxxxxxxxxx.supabase.co` | Production Supabase URL |
| `SUPABASE_SERVICE_ROLE_KEY` | *Your secret service role key* | **Never** expose this key publicly |
| `SUPABASE_POOLER_URL` | *Your PgBouncer Connection String* | Port `6543` connection string |
| `SMTP_HOST` | `smtp.gmail.com` | Email delivery host |
| `SMTP_PORT` | `587` | TLS SMTP Port |
| `SMTP_USER` | *Your production Gmail address* | E.g. `alerts@gmail.com` |
| `SMTP_PASSWORD` | *Your 16-character Google App Password* | Generated from Google Account Settings |
| `SCRAPE_INTERVAL_HOURS` | `6` | 6 hours is optimal for production |
| `LOG_LEVEL` | `INFO` | Keeps production logs clean |

---

## 🖥️ Option B: Deploying on a Linux VPS (DigitalOcean / AWS EC2 / Linode)

For full control, deploy on a virtual private server running Ubuntu Linux.

### Step 1: Prepare the Server
Connect to your VPS via SSH and install the system dependencies:
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install python3-pip python3-venv git -y
```

### Step 2: Clone & Setup the Virtual Environment
```bash
git clone https://github.com/yourusername/BharatJobBot.git /opt/BharatJobBot
cd /opt/BharatJobBot

# Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate

# Install requirements
pip install -r requirements.txt

# Install Playwright browser binaries
playwright install chromium
```

### Step 3: Configure Environment Variables
Create a production `.env` file:
```bash
nano .env
```
Paste your production settings (refer to the environment table in Option A) and save the file.

### Step 4: Configure systemd (For 24/7 Auto-Restart)
Create a systemd service descriptor to ensure the bot automatically restarts if it crashes or the server reboots:
```bash
sudo nano /etc/systemd/system/bharatjobbot.service
```

Paste the following configuration:
```ini
[Unit]
Description=BharatJobBot Telegram Aggregator Service
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/BharatJobBot
ExecStart=/opt/BharatJobBot/venv/bin/python main.py
Restart=always
RestartSec=5
StandardOutput=syslog
StandardError=syslog
SyslogIdentifier=bharatjobbot

[Install]
WantedBy=multi-user.target
```

### Step 5: Start and Enable the Service
```bash
# Reload systemd to load the new config
sudo systemctl daemon-reload

# Start the bot service
sudo systemctl start bharatjobbot

# Enable it to start automatically on system boot
sudo systemctl enable bharatjobbot
```

### Step 6: Monitor Production Logs
```bash
# Watch logs in real-time
sudo journalctl -u bharatjobbot -f
```

---

## 🔒 Production Security Best Practices

1. **Database Connection Pooling**:
   Always use the **`SUPABASE_POOLER_URL`** (pointing to Port `6543`) in production rather than `SUPABASE_URL` direct connection to avoid exhausting PostgreSQL connections.
2. **Never Commit Secrets**:
   Ensure `.env` is listed in your `.gitignore` file. Never commit credentials to GitHub.
3. **Restrict Supabase Tables**:
   Enable Row Level Security (RLS) on your Supabase tables. Only allow your server (using the `service_role` key) to perform writes and deletions.
