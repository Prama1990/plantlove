import os
import uuid
import json
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
try:
    from PIL import Image
except ImportError:
    Image = None

import config
import database
import analyzer
import scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.init_db()
    os.makedirs(config.UPLOAD_DIR, exist_ok=True)
    scheduler.start_scheduler()
    yield
    scheduler.stop_scheduler()


app = FastAPI(title="PlantLove", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/uploads", StaticFiles(directory=config.UPLOAD_DIR), name="uploads")
templates = Jinja2Templates(directory="templates")


# --- Template helpers ---

def _today():
    return datetime.now().strftime("%Y-%m-%d")


# --- Dashboard ---

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    tasks = database.get_tasks_due(days_ahead=7)
    today = _today()
    overdue = []
    due_today = []
    upcoming = []
    for t in tasks:
        due_date = t["next_due_at"][:10]
        if due_date < today:
            overdue.append(t)
        elif due_date == today:
            due_today.append(t)
        else:
            upcoming.append(t)
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "overdue": overdue,
        "due_today": due_today,
        "upcoming": upcoming,
        "today": today,
        "page": "dashboard"
    })


# --- Plants ---

@app.get("/plants", response_class=HTMLResponse)
async def plant_list(request: Request):
    plants = database.get_all_plants()
    return templates.TemplateResponse("plants.html", {
        "request": request,
        "plants": plants,
        "page": "plants"
    })


@app.get("/plants/new", response_class=HTMLResponse)
async def plant_form_new(request: Request):
    return templates.TemplateResponse("plant_form.html", {
        "request": request,
        "plant": None,
        "page": "plants"
    })


@app.post("/plants")
async def create_plant(
    name: str = Form(...),
    species: str = Form(""),
    location: str = Form(""),
    notes: str = Form("")
):
    plant_id = database.create_plant(name, species, location, notes)
    return RedirectResponse(f"/plants/{plant_id}", status_code=303)


@app.get("/plants/{plant_id}", response_class=HTMLResponse)
async def plant_detail(request: Request, plant_id: int):
    plant = database.get_plant(plant_id)
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    photos = database.get_plant_photos(plant_id)
    schedules = database.get_plant_schedules(plant_id)

    # Parse analysis JSON for display
    for photo in photos:
        if photo.get("analysis"):
            try:
                photo["analysis_data"] = json.loads(photo["analysis"])
            except json.JSONDecodeError:
                photo["analysis_data"] = {"overall_assessment": photo["analysis"]}
        else:
            photo["analysis_data"] = None

    return templates.TemplateResponse("plant_detail.html", {
        "request": request,
        "plant": plant,
        "photos": photos,
        "schedules": schedules,
        "page": "plants",
        "today": _today()
    })


@app.get("/plants/{plant_id}/edit", response_class=HTMLResponse)
async def plant_form_edit(request: Request, plant_id: int):
    plant = database.get_plant(plant_id)
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")
    return templates.TemplateResponse("plant_form.html", {
        "request": request,
        "plant": plant,
        "page": "plants"
    })


@app.post("/plants/{plant_id}/edit")
async def update_plant(
    plant_id: int,
    name: str = Form(...),
    species: str = Form(""),
    location: str = Form(""),
    notes: str = Form("")
):
    database.update_plant(plant_id, name, species, location, notes)
    return RedirectResponse(f"/plants/{plant_id}", status_code=303)


@app.post("/plants/{plant_id}/delete")
async def delete_plant(plant_id: int):
    database.delete_plant(plant_id)
    return RedirectResponse("/plants", status_code=303)


# --- Photos ---

@app.post("/plants/{plant_id}/photos")
async def upload_photo(plant_id: int, photo: UploadFile = File(...)):
    plant = database.get_plant(plant_id)
    if not plant:
        raise HTTPException(status_code=404, detail="Plant not found")

    # Create plant upload directory
    plant_dir = os.path.join(config.UPLOAD_DIR, str(plant_id))
    os.makedirs(plant_dir, exist_ok=True)

    # Save with unique filename
    ext = photo.filename.rsplit(".", 1)[-1].lower() if "." in photo.filename else "jpg"
    filename = f"{uuid.uuid4().hex[:12]}.{ext}"
    filepath = os.path.join(plant_dir, filename)

    content = await photo.read()
    if len(content) > config.MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail="File too large")

    with open(filepath, "wb") as f:
        f.write(content)

    # Resize if needed (max 1024px on longest side)
    if Image:
        try:
            img = Image.open(filepath)
            if max(img.size) > 1024:
                img.thumbnail((1024, 1024), Image.LANCZOS)
                img.save(filepath, quality=85)
        except Exception:
            pass  # If resize fails, keep original

    db_filename = f"{plant_id}/{filename}"
    database.create_photo(plant_id, db_filename)

    return RedirectResponse(f"/plants/{plant_id}", status_code=303)


@app.post("/plants/{plant_id}/photos/{photo_id}/analyze")
async def analyze_photo(plant_id: int, photo_id: int):
    plant = database.get_plant(plant_id)
    photo = database.get_photo(photo_id)
    if not plant or not photo:
        raise HTTPException(status_code=404, detail="Not found")

    filepath = os.path.join(config.UPLOAD_DIR, photo["filename"])
    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="Photo file not found")

    result = await analyzer.analyze_plant_photo(filepath, plant["name"], plant["species"])

    database.update_photo_analysis(
        photo_id,
        json.dumps(result),
        result.get("health_score")
    )

    return RedirectResponse(f"/plants/{plant_id}", status_code=303)


# --- Care Schedules ---

@app.post("/plants/{plant_id}/schedules")
async def create_schedule(
    plant_id: int,
    task_type: str = Form(...),
    interval_days: int = Form(...),
    notes: str = Form("")
):
    database.create_schedule(plant_id, task_type, interval_days, notes)
    return RedirectResponse(f"/plants/{plant_id}", status_code=303)


@app.post("/schedules/{schedule_id}/done")
async def mark_done(schedule_id: int, redirect_to: str = Form("/")):
    database.mark_schedule_done(schedule_id)
    return RedirectResponse(redirect_to, status_code=303)


@app.post("/schedules/{schedule_id}/delete")
async def delete_schedule(schedule_id: int, redirect_to: str = Form("/")):
    database.delete_schedule(schedule_id)
    return RedirectResponse(redirect_to, status_code=303)


# --- Settings ---

@app.get("/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    settings = database.get_all_settings()
    return templates.TemplateResponse("settings.html", {
        "request": request,
        "settings": settings,
        "page": "settings",
        "message": None
    })


@app.post("/settings")
async def save_settings(
    request: Request,
    smtp_host: str = Form(""),
    smtp_port: str = Form("587"),
    smtp_user: str = Form(""),
    smtp_pass: str = Form(""),
    notification_email: str = Form(""),
    notifications_enabled: str = Form("false"),
    notification_hour: str = Form("8"),
    notification_minute: str = Form("0"),
    anthropic_api_key: str = Form("")
):
    database.set_setting("smtp_host", smtp_host)
    database.set_setting("smtp_port", smtp_port)
    database.set_setting("smtp_user", smtp_user)
    if smtp_pass:  # Don't overwrite with empty
        database.set_setting("smtp_pass", smtp_pass)
    database.set_setting("notification_email", notification_email)
    database.set_setting("notifications_enabled", notifications_enabled)
    database.set_setting("notification_hour", notification_hour)
    database.set_setting("notification_minute", notification_minute)
    if anthropic_api_key:
        database.set_setting("anthropic_api_key", anthropic_api_key)
        config.ANTHROPIC_API_KEY = anthropic_api_key

    # Restart scheduler with new time
    scheduler.stop_scheduler()
    scheduler.start_scheduler()

    settings = database.get_all_settings()
    return templates.TemplateResponse("settings.html", {
        "request": request,
        "settings": settings,
        "page": "settings",
        "message": "Settings saved successfully!"
    })


@app.post("/settings/test-email")
async def test_email(request: Request):
    try:
        scheduler.send_test_email()
        message = "Test email sent successfully!"
    except Exception as e:
        message = f"Failed to send test email: {e}"

    settings = database.get_all_settings()
    return templates.TemplateResponse("settings.html", {
        "request": request,
        "settings": settings,
        "page": "settings",
        "message": message
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
