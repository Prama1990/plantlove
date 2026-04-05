import sqlite3
from datetime import datetime, timedelta
from contextlib import contextmanager
import config


def get_connection():
    conn = sqlite3.connect(config.DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS plants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                species TEXT DEFAULT '',
                location TEXT DEFAULT '',
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS photos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_id INTEGER NOT NULL REFERENCES plants(id) ON DELETE CASCADE,
                filename TEXT NOT NULL,
                analysis TEXT,
                health_score INTEGER,
                analyzed_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS care_schedules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_id INTEGER NOT NULL REFERENCES plants(id) ON DELETE CASCADE,
                task_type TEXT NOT NULL,
                interval_days INTEGER NOT NULL,
                last_done_at TIMESTAMP,
                next_due_at TIMESTAMP NOT NULL,
                notes TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
        """)


# --- Plant queries ---

def get_all_plants():
    with get_db() as conn:
        rows = conn.execute("""
            SELECT p.*,
                   (SELECT filename FROM photos WHERE plant_id = p.id ORDER BY created_at DESC LIMIT 1) as latest_photo,
                   (SELECT health_score FROM photos WHERE plant_id = p.id AND health_score IS NOT NULL ORDER BY created_at DESC LIMIT 1) as latest_health_score
            FROM plants p ORDER BY p.name
        """).fetchall()
        return [dict(r) for r in rows]


def get_plant(plant_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM plants WHERE id = ?", (plant_id,)).fetchone()
        return dict(row) if row else None


def create_plant(name: str, species: str, location: str, notes: str):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO plants (name, species, location, notes) VALUES (?, ?, ?, ?)",
            (name, species, location, notes)
        )
        return cursor.lastrowid


def update_plant(plant_id: int, name: str, species: str, location: str, notes: str):
    with get_db() as conn:
        conn.execute(
            "UPDATE plants SET name=?, species=?, location=?, notes=? WHERE id=?",
            (name, species, location, notes, plant_id)
        )


def delete_plant(plant_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM plants WHERE id = ?", (plant_id,))


# --- Photo queries ---

def get_plant_photos(plant_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM photos WHERE plant_id = ? ORDER BY created_at DESC",
            (plant_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def create_photo(plant_id: int, filename: str):
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO photos (plant_id, filename) VALUES (?, ?)",
            (plant_id, filename)
        )
        return cursor.lastrowid


def update_photo_analysis(photo_id: int, analysis: str, health_score: int | None):
    with get_db() as conn:
        conn.execute(
            "UPDATE photos SET analysis=?, health_score=?, analyzed_at=? WHERE id=?",
            (analysis, health_score, datetime.now().isoformat(), photo_id)
        )


def get_photo(photo_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
        return dict(row) if row else None


# --- Care schedule queries ---

def get_plant_schedules(plant_id: int):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM care_schedules WHERE plant_id = ? ORDER BY next_due_at",
            (plant_id,)
        ).fetchall()
        return [dict(r) for r in rows]


def create_schedule(plant_id: int, task_type: str, interval_days: int, notes: str = ""):
    next_due = datetime.now().strftime("%Y-%m-%d")
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO care_schedules (plant_id, task_type, interval_days, next_due_at, notes) VALUES (?, ?, ?, ?, ?)",
            (plant_id, task_type, interval_days, next_due, notes)
        )
        return cursor.lastrowid


def update_schedule(schedule_id: int, task_type: str, interval_days: int, notes: str = ""):
    with get_db() as conn:
        conn.execute(
            "UPDATE care_schedules SET task_type=?, interval_days=?, notes=? WHERE id=?",
            (task_type, interval_days, notes, schedule_id)
        )


def delete_schedule(schedule_id: int):
    with get_db() as conn:
        conn.execute("DELETE FROM care_schedules WHERE id = ?", (schedule_id,))


def mark_schedule_done(schedule_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM care_schedules WHERE id = ?", (schedule_id,)).fetchone()
        if row:
            now = datetime.now()
            next_due = now + timedelta(days=row["interval_days"])
            conn.execute(
                "UPDATE care_schedules SET last_done_at=?, next_due_at=? WHERE id=?",
                (now.strftime("%Y-%m-%d %H:%M:%S"), next_due.strftime("%Y-%m-%d"), schedule_id)
            )


def get_tasks_due(days_ahead: int = 7):
    """Get all tasks due within the next N days (including overdue)."""
    cutoff = (datetime.now() + timedelta(days=days_ahead)).strftime("%Y-%m-%d 23:59:59")
    with get_db() as conn:
        rows = conn.execute("""
            SELECT cs.*, p.name as plant_name, p.id as plant_id
            FROM care_schedules cs
            JOIN plants p ON cs.plant_id = p.id
            WHERE cs.next_due_at <= ?
            ORDER BY cs.next_due_at
        """, (cutoff,)).fetchall()
        return [dict(r) for r in rows]


# --- Settings queries ---

def get_setting(key: str, default: str = ""):
    with get_db() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default


def set_setting(key: str, value: str):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=?",
            (key, value, value)
        )


def get_all_settings():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}
