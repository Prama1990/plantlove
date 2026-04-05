import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from apscheduler.schedulers.background import BackgroundScheduler
import database


scheduler = BackgroundScheduler()


def send_notification_email():
    """Send daily plant care notification email."""
    settings = database.get_all_settings()

    smtp_host = settings.get("smtp_host", "")
    smtp_port = settings.get("smtp_port", "587")
    smtp_user = settings.get("smtp_user", "")
    smtp_pass = settings.get("smtp_pass", "")
    recipient = settings.get("notification_email", "")
    enabled = settings.get("notifications_enabled", "false")

    if enabled != "true" or not all([smtp_host, smtp_user, smtp_pass, recipient]):
        return

    # Get tasks due today and this week
    today = datetime.now().strftime("%Y-%m-%d")
    tasks = database.get_tasks_due(days_ahead=7)

    if not tasks:
        return

    overdue = []
    due_today = []
    upcoming = []

    for task in tasks:
        due_date = task["next_due_at"][:10]
        if due_date < today:
            overdue.append(task)
        elif due_date == today:
            due_today.append(task)
        else:
            upcoming.append(task)

    # Build email HTML
    html = """
    <html><body style="font-family: -apple-system, sans-serif; max-width: 600px; margin: 0 auto; padding: 20px;">
    <h1 style="color: #2d6a4f;">PlantLove Daily Care Reminder</h1>
    """

    if overdue:
        html += '<h2 style="color: #d00;">Overdue</h2><ul>'
        for t in overdue:
            html += f'<li><strong>{t["plant_name"]}</strong> - {t["task_type"]} (due {t["next_due_at"][:10]})</li>'
        html += '</ul>'

    if due_today:
        html += '<h2 style="color: #e67e22;">Due Today</h2><ul>'
        for t in due_today:
            html += f'<li><strong>{t["plant_name"]}</strong> - {t["task_type"]}</li>'
        html += '</ul>'

    if upcoming:
        html += '<h2 style="color: #2d6a4f;">Coming This Week</h2><ul>'
        for t in upcoming:
            html += f'<li><strong>{t["plant_name"]}</strong> - {t["task_type"]} (due {t["next_due_at"][:10]})</li>'
        html += '</ul>'

    html += """
    <hr style="border: 1px solid #eee;">
    <p style="color: #888; font-size: 12px;">Sent by PlantLove</p>
    </body></html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"PlantLove: {len(overdue)} overdue, {len(due_today)} due today"
    msg["From"] = smtp_user
    msg["To"] = recipient
    msg.attach(MIMEText(html, "html"))

    try:
        with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
    except Exception as e:
        print(f"Failed to send notification email: {e}")


def send_test_email():
    """Send a test email to verify SMTP settings."""
    settings = database.get_all_settings()
    smtp_host = settings.get("smtp_host", "")
    smtp_port = settings.get("smtp_port", "587")
    smtp_user = settings.get("smtp_user", "")
    smtp_pass = settings.get("smtp_pass", "")
    recipient = settings.get("notification_email", "")

    if not all([smtp_host, smtp_user, smtp_pass, recipient]):
        raise ValueError("SMTP settings incomplete. Please configure all fields.")

    msg = MIMEText("If you received this email, your PlantLove notifications are working!")
    msg["Subject"] = "PlantLove Test Notification"
    msg["From"] = smtp_user
    msg["To"] = recipient

    with smtplib.SMTP(smtp_host, int(smtp_port)) as server:
        server.starttls()
        server.login(smtp_user, smtp_pass)
        server.send_message(msg)


def start_scheduler():
    """Start the background scheduler for daily notifications."""
    notification_hour = int(database.get_setting("notification_hour", "8"))
    notification_minute = int(database.get_setting("notification_minute", "0"))

    scheduler.add_job(
        send_notification_email,
        "cron",
        hour=notification_hour,
        minute=notification_minute,
        id="daily_notification",
        replace_existing=True
    )
    scheduler.start()


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
