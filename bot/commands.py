"""
Command handlers for BharatJobBot Telegram Bot.
Includes /start, /help, /upcoming, /search, and /unsubscribe commands.
"""

import logging
from datetime import date
from telegram import Update
from telegram.ext import ContextTypes

from core.database import SupabaseDB
from models.job import UserSubscription

logger = logging.getLogger(__name__)

db = SupabaseDB()

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handler for /start command.
    Welcomes user and displays basic options.
    """
    user = update.effective_user
    welcome_text = (
        f"🇮🇳 <b>Welcome to BharatJobBot, {user.first_name}!</b>\n\n"
        f"I am your automated aggregator for Indian competitive exam vacancies. "
        f"I monitor 20+ government recruitment portals (SSC, UPSC, IBPS, RRBs, state PSCs) "
        f"and deliver customized alerts straight to your chat.\n\n"
        f"🚀 <b>Getting Started:</b>\n"
        f"1. Setup your eligibility filters using <b>/subscribe</b>.\n"
        f"2. Search listings instantly using <b>/search &lt;keyword&gt;</b>.\n"
        f"3. View applications closing soon using <b>/upcoming</b>.\n\n"
        f"Click /help to see all commands."
    )
    await update.message.reply_text(welcome_text, parse_mode="HTML")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handler for /help command.
    Displays available commands.
    """
    help_text = (
        f"💡 <b>BharatJobBot Command Reference</b>\n\n"
        f"👤 <b>Preferences:</b>\n"
        f"/subscribe - Run the setup wizard to configure filters\n"
        f"/filter - Access inline menu to modify existing filters\n"
        f"/unsubscribe - Temporarily pause alerts and notifications\n\n"
        f"🔍 <b>Discovery:</b>\n"
        f"/upcoming - View all postings closing in the next 7 days\n"
        f"/search &lt;keyword&gt; - Query jobs database using keywords\n\n"
        f"ℹ️ <b>Support:</b>\n"
        f"/help - Display this commands reference page"
    )
    await update.message.reply_text(help_text, parse_mode="HTML")

async def upcoming_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handler for /upcoming command.
    Lists applications closing in the next 7 days.
    """
    await update.message.reply_chat_action("typing")
    
    # Query upcoming deadlines view via database wrapper
    jobs = await db.get_upcoming_deadlines(days=7)
    
    if not jobs:
        await update.message.reply_text(
            "📅 <b>No applications closing in the next 7 days.</b>",
            parse_mode="HTML"
        )
        return

    message_lines = ["📅 <b>CLOSING SOON (NEXT 7 DAYS)</b>\n"]
    for idx, job in enumerate(jobs, 1):
        days_left = (job.application_deadline - date.today()).days
        days_str = f"{days_left} days left" if days_left >= 0 else "Closing Today"
        
        message_lines.append(
            f"{idx}. <b>{job.title}</b>\n"
            f"   🏢 {job.organisation}\n"
            f"   📅 Deadline: {job.application_deadline.strftime('%d %b %Y')} ({days_str})\n"
            f"   🔗 <a href='{job.official_link}'>Apply Link</a>\n"
        )

    await update.message.reply_text(
        "\n".join(message_lines),
        parse_mode="HTML",
        disable_web_page_preview=True
    )

async def search_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handler for /search <keyword> command.
    Searches jobs table via full-text search.
    Implements a cooldown mechanism to prevent database resource exhaustion.
    """
    telegram_id = update.effective_user.id
    
    # Check rate limit cooldown
    if await db.is_user_in_cooldown(telegram_id):
        await update.message.reply_text(
            "⏳ Please wait 10 seconds before searching again."
        )
        return

    if not context.args:
        await update.message.reply_text(
            "🔍 <b>Please provide a search keyword.</b>\n"
            "Example: <code>/search clerk</code> or <code>/search engineer</code>",
            parse_mode="HTML"
        )
        return

    # Update cooldown request timestamp
    await db.update_last_request(telegram_id)

    keyword = " ".join(context.args)
    await update.message.reply_chat_action("typing")
    
    results = await db.search_jobs(keyword)
    
    if not results:
        await update.message.reply_text(
            f"🔍 No jobs found matching: <b>{keyword}</b>",
            parse_mode="HTML"
        )
        return

    message_lines = [f"🔍 <b>SEARCH RESULTS FOR '{keyword}' (Top 10)</b>\n"]
    for idx, job in enumerate(results[:10], 1):
        deadline_str = job.application_deadline.strftime("%d %b %Y")
        message_lines.append(
            f"{idx}. <b>{job.title}</b>\n"
            f"   🏢 {job.organisation}\n"
            f"   🎓 {job.qualification.title()} | 👥 Vacancies: {job.total_vacancies:,}\n"
            f"   📅 Apply by: {deadline_str}\n"
            f"   🔗 <a href='{job.official_link}'>Official Link</a>\n"
        )

    await update.message.reply_text(
        "\n".join(message_lines),
        parse_mode="HTML",
        disable_web_page_preview=True
    )

async def unsubscribe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handler for /unsubscribe command.
    Deactivates user in Supabase.
    """
    telegram_id = update.effective_user.id
    
    # Check if user exists
    user = await db.get_user(telegram_id)
    if not user or not user.is_active:
        await update.message.reply_text(
            "ℹ️ You are not currently subscribed to notifications."
        )
        return

    await db.deactivate_user(telegram_id)
    
    farewell_text = (
        "❌ <b>Subscription Paused</b>\n\n"
        "You have successfully unsubscribed from BharatJobBot alerts. "
        "We won't send you any more vacancy alerts or daily digests.\n\n"
        "To resume alerts, run the <b>/subscribe</b> wizard at any time."
    )
    await update.message.reply_text(farewell_text, parse_mode="HTML")
