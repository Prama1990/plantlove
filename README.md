# PlantLove

A personal plant care web app that helps you track, analyze, and nurture your houseplants.

## Features

- **Photo Capture** — Take photos of your plants directly from your phone's camera or upload from gallery
- **AI Health Analysis** — Uses Claude's vision AI to analyze plant health, identify issues, and suggest care routines
- **Care Schedules** — Set up custom watering, fertilizing, pruning, misting, and rotation schedules per plant
- **Dashboard** — See all overdue, today's, and upcoming care tasks at a glance
- **Email Notifications** — Get daily email reminders for plant care tasks via SMTP

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Set up your environment
cp .env.example .env
# Edit .env and add your ANTHROPIC_API_KEY

# Run the app
python app.py
```

Open **http://localhost:8000** in your browser (works great on mobile too).

## Setup

### Required
- Python 3.10+
- Anthropic API key (for AI plant analysis) — get one at [console.anthropic.com](https://console.anthropic.com/)

### Email Notifications (Optional)
Configure SMTP settings in the Settings page. For Gmail:
1. Enable 2-Factor Authentication on your Google account
2. Create an App Password at [myaccount.google.com](https://myaccount.google.com/apppasswords)
3. Use your Gmail address as SMTP username and the App Password as SMTP password
4. SMTP Host: `smtp.gmail.com`, Port: `587`

## Tech Stack

- **Backend**: FastAPI + Uvicorn
- **Database**: SQLite
- **Frontend**: Jinja2 templates + Pico CSS (mobile-first, no build step)
- **AI**: Anthropic Claude API (vision)
- **Scheduler**: APScheduler for daily email notifications
