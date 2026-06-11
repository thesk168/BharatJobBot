"""
Notifier module for BharatJobBot.
Handles formatting and dispatching Telegram alerts and email notifications.
"""

import asyncio
import logging
import smtplib
from datetime import date, datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import List, Optional

from telegram import Bot
from config.settings import settings
from core.database import SupabaseDB
from models.job import JobListing, UserSubscription

logger = logging.getLogger(__name__)

class Notifier:
    """
    Handles delivery of job alerts via Telegram and Email.
    """
    def __init__(self, db: SupabaseDB):
        self.db = db

    def _format_telegram_alert(self, job: JobListing) -> str:
        """
        Format a single job listing into the standard vacancy Telegram alert.
        """
        days_left = (job.application_deadline - date.today()).days
        days_str = f"{days_left} days left" if days_left >= 0 else "Closed"
        
        deadline_formatted = job.application_deadline.strftime("%d %B %Y")
        
        hashtag_category = job.category.replace("_", "").capitalize()
        
        return (
            f"🏛️ <b>NEW VACANCY ALERT</b>\n\n"
            f"📋 <b>Post:</b> {job.title}\n"
            f"🏢 <b>Organisation:</b> {job.organisation}\n"
            f"📁 <b>Category:</b> {job.category.replace('_', ' ').title()}\n"
            f"🎓 <b>Qualification:</b> {job.qualification.title()}\n"
            f"👥 <b>Vacancies:</b> {job.total_vacancies:,}\n"
            f"📅 <b>Apply By:</b> {deadline_formatted} ⏰ ({days_str})\n\n"
            f"🔗 <b>Apply:</b> {job.official_link}\n\n"
            f"#{hashtag_category} #Government #JobAlert"
        )

    def _format_digest_message(self, jobs: List[JobListing]) -> str:
        """
        Format list of jobs into a daily digest message.
        """
        today_str = date.today().strftime("%d %B %Y")
        message_lines = [
            f"📬 <b>DAILY JOB DIGEST — {today_str}</b>\n",
            f"Here are the vacancies matching your profile today:\n"
        ]
        
        for idx, job in enumerate(jobs, 1):
            deadline_formatted = job.application_deadline.strftime("%d %B %Y")
            message_lines.append(
                f"{idx}. <b>{job.title}</b>\n"
                f"   🏢 {job.organisation}\n"
                f"   🎓 {job.qualification.title()} | 👥 Vacancies: {job.total_vacancies:,}\n"
                f"   📅 Apply by: {deadline_formatted}\n"
                f"   🔗 <a href='{job.official_link}'>Apply Here</a>\n"
            )
            
        message_lines.append("\nUse /filter to adjust your preferences.")
        return "\n".join(message_lines)

    async def send_telegram_message(self, telegram_id: int, text: str) -> bool:
        """
        Send an HTML-formatted message to a user via Telegram.
        """
        if not settings.TELEGRAM_BOT_TOKEN:
            logger.warning("Telegram Bot Token is not configured. Skipping message dispatch.")
            return False
            
        try:
            async with Bot(token=settings.TELEGRAM_BOT_TOKEN) as bot:
                await bot.send_message(
                    chat_id=telegram_id,
                    text=text,
                    parse_mode="HTML",
                    disable_web_page_preview=True
                )
            return True
        except Exception as e:
            logger.error(f"Failed to send Telegram message to {telegram_id}: {e}")
            # If forbidden (user blocked the bot), deactivate user
            if "Forbidden" in str(e) or "bot was blocked" in str(e):
                logger.info(f"User {telegram_id} blocked the bot. Deactivating subscription.")
                await self.db.deactivate_user(telegram_id)
            return False

    def _send_email_sync(self, recipient: str, subject: str, body_html: str):
        """
        Blocking operation to dispatch SMTP email. Called inside a thread.
        """
        if not all([settings.SMTP_HOST, settings.SMTP_PORT, settings.SMTP_USER, settings.SMTP_PASSWORD]):
            logger.debug("SMTP is not fully configured. Skipping email dispatch.")
            return
            
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = settings.SMTP_USER
            msg["To"] = recipient
            
            part = MIMEText(body_html, "html")
            msg.attach(part)
            
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
                server.starttls()
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.sendmail(settings.SMTP_USER, [recipient], msg.as_string())
                
            logger.info(f"Email digest sent successfully to {recipient}")
        except Exception as e:
            logger.error(f"SMTP email dispatch failed for {recipient}: {e}", exc_info=True)

    async def send_email(self, recipient: str, subject: str, body_html: str):
        """
        Asynchronously run blocking SMTP operations in a thread.
        """
        await asyncio.to_thread(self._send_email_sync, recipient, subject, body_html)

    async def broadcast_new_jobs(self):
        """
        Broadcast newly scraped, unsent jobs to all matching subscribers.
        """
        logger.info("Starting broadcast of new job notices...")
        active_users = await self.db.get_all_active_users()
        
        if not active_users:
            logger.info("No active users found for broadcast.")
            return

        # Fetch jobs currently pending notification
        # To avoid multiple users scanning simultaneously, we fetch once
        # jobs that need notification_sent = False and deadline >= today.
        # But wait, get_jobs_for_user does that filter. Let's query them.
        today = date.today().isoformat()
        try:
            def db_call():
                return (self.db.client.table("jobs")
                        .select("*")
                        .gte("application_deadline", today)
                        .eq("notification_sent", False)
                        .execute())
            res = await self.db._execute_sync(db_call)
            pending_jobs = [JobListing(**row) for row in res.data]
        except Exception as e:
            logger.error(f"Failed to fetch pending broadcast jobs: {e}")
            return

        if not pending_jobs:
            logger.info("No unsent jobs found for broadcast.")
            return

        logger.info(f"Found {len(pending_jobs)} unsent jobs. Processing broadcasts for {len(active_users)} active users.")

        for user in active_users:
            for job in pending_jobs:
                # Apply user filter matching in python
                category_match = not user.filter_categories or job.category in user.filter_categories
                qual_match = not user.filter_qualifications or job.qualification in user.filter_qualifications
                age_match = user.filter_age_max is None or (job.age_min is None or job.age_min <= user.filter_age_max)
                res_match = not user.filter_reservations or not job.reservations or any(
                    r in user.filter_reservations for r in job.reservations
                )
                
                if category_match and qual_match and age_match and res_match:
                    # Check if already notified
                    already_sent = await self.db.was_notified(user.telegram_id, job.id)
                    if not already_sent:
                        message_text = self._format_telegram_alert(job)
                        sent = await self.send_telegram_message(user.telegram_id, message_text)
                        if sent:
                            await self.db.log_notification(user.telegram_id, job.id, "new_job")
                            # Short sleep to prevent Telegram flooding limits (max 30 messages/sec)
                            await asyncio.sleep(0.05)

        # After attempting to notify all users, mark the pending jobs as notified
        for job in pending_jobs:
            await self.db.mark_notification_sent(job.id)

        logger.info("New job broadcast cycle completed.")

    async def send_deadline_reminders(self, days: int = 7):
        """
        Send alerts for jobs closing in next N days that have been previously sent.
        Uses upcoming_deadlines view.
        """
        upcoming_jobs = await self.db.get_upcoming_deadlines(days=days)
        if not upcoming_jobs:
            logger.info("No upcoming deadlines found for notifications.")
            return
            
        active_users = await self.db.get_all_active_users()
        logger.info(f"Sending deadline reminders for {len(upcoming_jobs)} jobs to {len(active_users)} users.")

        for user in active_users:
            for job in upcoming_jobs:
                category_match = not user.filter_categories or job.category in user.filter_categories
                qual_match = not user.filter_qualifications or job.qualification in user.filter_qualifications
                age_match = user.filter_age_max is None or (job.age_min is None or job.age_min <= user.filter_age_max)
                
                if category_match and qual_match and age_match:
                    # Verify we haven't already sent a deadline reminder for this job to this user
                    already_sent = await self.db.was_notified(user.telegram_id, job.id)
                    # For reminders, check if a 'deadline_reminder' type has been sent
                    # Let's search notification log
                    try:
                        def check_reminder():
                            return (self.db.client.table("notifications")
                                    .select("id")
                                    .eq("telegram_id", user.telegram_id)
                                    .eq("job_id", job.id)
                                    .eq("notification_type", "deadline_reminder")
                                    .execute())
                        res = await self.db._execute_sync(check_reminder)
                        reminder_sent = len(res.data) > 0
                    except Exception:
                        reminder_sent = False
                        
                    if not reminder_sent:
                        days_left = (job.application_deadline - date.today()).days
                        reminder_text = (
                            f"🚨 <b>DEADLINE REMINDER</b>\n\n"
                            f"The application for <b>{job.title}</b> at <b>{job.organisation}</b> "
                            f"is closing on <b>{job.application_deadline.strftime('%d %B %Y')}</b> "
                            f"⏰ (<b>{days_left} days left</b>).\n\n"
                            f"🔗 <b>Official Link:</b> {job.official_link}\n\n"
                            f"Don't miss the deadline! #Reminder"
                        )
                        sent = await self.send_telegram_message(user.telegram_id, reminder_text)
                        if sent:
                            await self.db.log_notification(user.telegram_id, job.id, "deadline_reminder")
                            await asyncio.sleep(0.05)

    async def send_daily_digests(self):
        """
        Gather new postings added in the last 24 hours and send a combined report.
        """
        active_users = await self.db.get_all_active_users()
        if not active_users:
            return

        today = date.today().isoformat()
        
        # We fetch jobs added today (or with scraped_at >= yesterday)
        # For simplicity, we filter in memory from all active jobs scraped in last 24h
        yesterday = (datetime.utcnow() - asyncio.subprocess.sys.modules['datetime'].timedelta(days=1)).isoformat()
        
        try:
            def db_call():
                return (self.db.client.table("jobs")
                        .select("*")
                        .gte("scraped_at", yesterday)
                        .execute())
            res = await self.db._execute_sync(db_call)
            jobs_last_24h = [JobListing(**row) for row in res.data]
        except Exception as e:
            logger.error(f"Failed to fetch jobs for daily digest: {e}")
            return

        if not jobs_last_24h:
            logger.info("No jobs found in the last 24h. Skipping daily digest.")
            return

        logger.info(f"Processing daily digests for {len(active_users)} users with {len(jobs_last_24h)} jobs.")

        for user in active_users:
            user_jobs = []
            for job in jobs_last_24h:
                category_match = not user.filter_categories or job.category in user.filter_categories
                qual_match = not user.filter_qualifications or job.qualification in user.filter_qualifications
                age_match = user.filter_age_max is None or (job.age_min is None or job.age_min <= user.filter_age_max)
                
                if category_match and qual_match and age_match:
                    user_jobs.append(job)
            
            if user_jobs:
                # 1. Send via Telegram
                digest_text = self._format_digest_message(user_jobs)
                await self.send_telegram_message(user.telegram_id, digest_text)
                
                # 2. Send via Email if subscribed
                if user.notify_email:
                    email_subject = f"BharatJobBot Daily Digest - {date.today().strftime('%d %B %Y')}"
                    email_html = self._format_digest_email(user_jobs)
                    await self.send_email(user.notify_email, email_subject, email_html)
                    
                await asyncio.sleep(0.05)

    def _format_digest_email(self, jobs: List[JobListing]) -> str:
        """
        Format HTML email body for digests.
        """
        today_str = date.today().strftime("%d %B %Y")
        
        job_rows_html = ""
        for idx, job in enumerate(jobs, 1):
            deadline_str = job.application_deadline.strftime("%d %B %Y")
            job_rows_html += f"""
            <tr style="border-bottom: 1px solid #dddddd;">
                <td style="padding: 12px 15px; font-weight: bold; color: #333333;">{idx}. {job.title}</td>
                <td style="padding: 12px 15px; color: #555555;">{job.organisation}</td>
                <td style="padding: 12px 15px; color: #777777;">{job.qualification.title()}</td>
                <td style="padding: 12px 15px; color: #e74c3c; font-weight: bold;">{deadline_str}</td>
                <td style="padding: 12px 15px;"><a href="{job.official_link}" style="background-color: #3498db; color: white; padding: 6px 12px; text-decoration: none; border-radius: 4px; font-size: 13px;">Apply</a></td>
            </tr>
            """

        return f"""
        <html>
        <head>
            <meta charset="utf-8">
        </head>
        <body style="font-family: Arial, sans-serif; line-height: 1.6; margin: 0; padding: 20px; background-color: #f4f6f9;">
            <div style="max-width: 600px; margin: 0 auto; background-color: #ffffff; padding: 20px; border-radius: 8px; box-shadow: 0 4px 6px rgba(0,0,0,0.1);">
                <div style="background-color: #2c3e50; padding: 15px; text-align: center; border-radius: 6px 6px 0 0; color: #ffffff;">
                    <h1 style="margin: 0; font-size: 24px;">BharatJobBot Vacancy Digest</h1>
                    <p style="margin: 5px 0 0 0; font-size: 14px;">Latest updates for {today_str}</p>
                </div>
                <div style="padding: 20px 0;">
                    <p>Hello Aspirant,</p>
                    <p>Here are the latest government job vacancies matching your profile:</p>
                    <table style="width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 14px; text-align: left;">
                        <thead>
                            <tr style="background-color: #f2f2f2; border-bottom: 2px solid #dddddd;">
                                <th style="padding: 12px 15px; color: #333333;">Post</th>
                                <th style="padding: 12px 15px; color: #333333;">Organisation</th>
                                <th style="padding: 12px 15px; color: #333333;">Qual.</th>
                                <th style="padding: 12px 15px; color: #333333;">Deadline</th>
                                <th style="padding: 12px 15px; color: #333333;">Link</th>
                            </tr>
                        </thead>
                        <tbody>
                            {job_rows_html}
                        </tbody>
                    </table>
                </div>
                <div style="border-top: 1px solid #eeeeee; padding-top: 15px; font-size: 12px; color: #888888; text-align: center;">
                    <p>This is an automated notification from BharatJobBot.</p>
                    <p>Adjust your preferences on Telegram using the <b>/filter</b> command.</p>
                </div>
            </div>
        </body>
        </html>
        """
