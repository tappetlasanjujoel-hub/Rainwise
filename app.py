import json
import math
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from dotenv import load_dotenv
from flask import Flask, g, jsonify, render_template, request, session
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
DATABASE = Path(os.environ.get("RAINWISE_DATABASE", BASE_DIR / "rainwise.db"))

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
    MAX_CONTENT_LENGTH=64 * 1024,
)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def valid_email(value):
    return len(value) <= 254 and re.fullmatch(r"[^\s@]+@[^\s@.]+(?:\.[^\s@.]+)+", value) is not None


@app.teardown_appcontext
def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def initialize_db():
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE) as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS buildings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                building_type TEXT NOT NULL,
                roof_area REAL NOT NULL,
                annual_rainfall REAL NOT NULL,
                coefficient REAL NOT NULL,
                contribution_liters REAL NOT NULL,
                created_by INTEGER REFERENCES users(id),
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sensor_readings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                level_cm REAL NOT NULL,
                tank_height_cm REAL NOT NULL,
                tank_capacity_liters REAL NOT NULL,
                source TEXT NOT NULL,
                device_id TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS contact_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )


def current_user():
    user_id = session.get("user_id")
    if user_id is None:
        return None
    row = get_db().execute(
        "SELECT id, name, email, created_at FROM users WHERE id = ?", (user_id,)
    ).fetchone()
    if row is None:
        session.clear()
        return None
    return dict(row)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user() is None:
            return jsonify(error="Please sign in to continue."), 401
        return view(*args, **kwargs)

    return wrapped


def parse_calculation(data):
    try:
        area = float(data.get("roof_area", 0))
        rainfall = float(data.get("rainfall", 0))
        coefficient = float(data.get("coefficient", 0))
        capacity = float(data.get("tank_capacity", 0))
    except (TypeError, ValueError):
        raise ValueError("Enter valid numbers for every calculator field.") from None
    if not all(math.isfinite(value) for value in (area, rainfall, coefficient, capacity)):
        raise ValueError("Values must be finite numbers.")
    if area <= 0 or area > 1_000_000:
        raise ValueError("Roof area must be between 0 and 1,000,000 m².")
    if rainfall < 0 or rainfall > 10_000:
        raise ValueError("Rainfall must be between 0 and 10,000 mm.")
    if not 0 < coefficient <= 1:
        raise ValueError("Runoff coefficient must be greater than 0 and at most 1.")
    if capacity < 0 or capacity > 1_000_000_000:
        raise ValueError("Tank capacity must be between 0 and 1,000,000,000 litres.")
    harvestable = rainfall * area * coefficient
    stored = min(harvestable, capacity)
    overflow = max(harvestable - capacity, 0)
    return {
        "harvestable_liters": round(harvestable, 1),
        "storage_capacity_liters": round(capacity, 1),
        "stored_liters": round(stored, 1),
        "overflow_liters": round(overflow, 1),
        "recharge_liters": round(overflow, 1),
        "capacity_utilization_percent": round(stored / capacity * 100, 1) if capacity else 0,
    }, area, rainfall, coefficient, capacity


def recommendations(result, area, rainfall, capacity):
    harvest = result["harvestable_liters"]
    overflow = result["overflow_liters"]
    items = []
    suggested_capacity = max(harvest, 0)
    if capacity < harvest:
        items.append({
            "title": "Plan for more storage",
            "detail": f"Your estimated event yield is about {harvest:,.0f} L. Consider adding storage in stages toward that amount, subject to space and demand.",
            "kind": "storage",
        })
    else:
        items.append({
            "title": "Your storage can capture this estimate",
            "detail": "Available capacity meets this rainfall-event estimate. Check that first-flush diversion and maintenance are included in your design.",
            "kind": "storage",
        })
    if rainfall > 0 and area > 0:
        items.append({
            "title": "Keep the collection path clear",
            "detail": "Inspect gutters, leaf screens and first-flush diversion before the rainy season to protect water quality and maintain flow.",
            "kind": "collection",
        })
    if overflow > 0:
        items.append({
            "title": "Give overflow a safe destination",
            "detail": f"Plan a controlled route for up to {overflow:,.0f} L of estimated excess. Prevent ponding near foundations and avoid erosion.",
            "kind": "overflow",
        })
    else:
        items.append({
            "title": "Review overflow routing",
            "detail": "Even when this estimate fits the tank, design an overflow outlet for larger storms and keep it directed away from buildings.",
            "kind": "overflow",
        })
    items.append({
        "title": "Assess recharge before building",
        "detail": "A recharge feature may help manage excess water, but suitability depends on local soil, groundwater depth, contamination risks and permits.",
        "kind": "recharge",
    })
    items.append({
        "title": "Use stored water thoughtfully",
        "detail": "Prioritize non-potable uses such as garden irrigation or cleaning, and use efficient fixtures to reduce demand.",
        "kind": "conservation",
    })
    return {"suggested_capacity_liters": round(suggested_capacity, 1), "items": items}


@app.get("/")
def home():
    return render_template("index.html")


@app.get("/api/health")
def health():
    return jsonify(status="ok", service="RainWise")


@app.post("/api/calculator")
def calculate():
    try:
        result, area, rainfall, coefficient, capacity = parse_calculation(json_body())
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    return jsonify(
        result=result,
        recommendations=recommendations(result, area, rainfall, capacity),
        estimate=True,
        formula="rainfall_mm × roof_area_m² × runoff_coefficient = litres",
    )


@app.post("/api/auth/register")
def register():
    data = json_body()
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    if not name or len(name) > 80:
        return jsonify(error="Name is required and must be 80 characters or fewer."), 400
    if not valid_email(email):
        return jsonify(error="Enter a valid email address."), 400
    if not isinstance(password, str) or len(password) < 8 or len(password) > 128:
        return jsonify(error="Password must be between 8 and 128 characters."), 400
    db = get_db()
    try:
        cursor = db.execute(
            "INSERT INTO users (name, email, password_hash, created_at) VALUES (?, ?, ?, ?)",
            (name, email, generate_password_hash(password), datetime.now(timezone.utc).isoformat()),
        )
        db.commit()
    except sqlite3.IntegrityError:
        return jsonify(error="An account with that email already exists."), 409
    session.clear()
    session["user_id"] = cursor.lastrowid
    return jsonify(user=current_user()), 201


@app.post("/api/auth/login")
def login():
    data = json_body()
    email = str(data.get("email", "")).strip().lower()
    password = data.get("password", "")
    row = get_db().execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
    if row is None or not isinstance(password, str) or not check_password_hash(row["password_hash"], password):
        return jsonify(error="Email or password is incorrect."), 401
    session.clear()
    session["user_id"] = row["id"]
    return jsonify(user=current_user())


@app.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@app.get("/api/auth/me")
def me():
    return jsonify(user=current_user())


@app.patch("/api/auth/profile")
@login_required
def update_profile():
    data = json_body()
    name = str(data.get("name", "")).strip()
    if not name or len(name) > 80:
        return jsonify(error="Name is required and must be 80 characters or fewer."), 400
    get_db().execute("UPDATE users SET name = ? WHERE id = ?", (name, session["user_id"]))
    get_db().commit()
    return jsonify(user=current_user())


@app.get("/api/buildings")
def buildings():
    demo = [
        {"id": "demo-1", "name": "Northside Learning Hub", "building_type": "School", "contribution_liters": 184000, "demo": True},
        {"id": "demo-2", "name": "Cedar Grove Homes", "building_type": "Apartment", "contribution_liters": 126500, "demo": True},
        {"id": "demo-3", "name": "Meadow Community Centre", "building_type": "Community", "contribution_liters": 97800, "demo": True},
    ]
    rows = get_db().execute(
        "SELECT id, name, building_type, contribution_liters, created_at FROM buildings ORDER BY id DESC LIMIT 50"
    ).fetchall()
    saved = [dict(row, demo=False) for row in rows]
    return jsonify(buildings=demo + saved, demo_data=True)


@app.post("/api/buildings")
def add_building():
    data = json_body()
    name = str(data.get("name", "")).strip()
    building_type = str(data.get("building_type", "House")).strip()
    try:
        area = float(data.get("roof_area", 0))
        rainfall = float(data.get("annual_rainfall", 0))
        coefficient = float(data.get("coefficient", 0.8))
    except (TypeError, ValueError):
        return jsonify(error="Enter valid numeric building details."), 400
    if not name or len(name) > 100 or not building_type or len(building_type) > 40:
        return jsonify(error="Building name and type are required."), 400
    if not (0 < area <= 1_000_000 and 0 <= rainfall <= 10_000 and 0 < coefficient <= 1):
        return jsonify(error="Check roof area, rainfall and runoff coefficient."), 400
    contribution = area * rainfall * coefficient
    cursor = get_db().execute(
        """INSERT INTO buildings
        (name, building_type, roof_area, annual_rainfall, coefficient, contribution_liters, created_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (name, building_type, area, rainfall, coefficient, contribution, session.get("user_id"),
         datetime.now(timezone.utc).isoformat()),
    )
    get_db().commit()
    return jsonify(building={
        "id": cursor.lastrowid, "name": name, "building_type": building_type,
        "contribution_liters": round(contribution, 1), "demo": False,
    }), 201


@app.post("/api/sensor/readings")
def sensor_reading():
    expected_token = os.environ.get("SENSOR_API_TOKEN")
    if not expected_token:
        return jsonify(error="Sensor ingestion is disabled until SENSOR_API_TOKEN is configured."), 503
    if request.headers.get("X-Device-Token") != expected_token:
        return jsonify(error="Invalid device token."), 401
    data = json_body()
    try:
        level = float(data.get("level_cm"))
        height = float(data.get("tank_height_cm"))
        capacity = float(data.get("tank_capacity_liters"))
    except (TypeError, ValueError):
        return jsonify(error="level_cm, tank_height_cm and tank_capacity_liters are required numbers."), 400
    if not all(math.isfinite(value) for value in (level, height, capacity)):
        return jsonify(error="Sensor values must be finite numbers."), 400
    if height <= 0 or not 0 <= level <= height or not 0 < capacity <= 1_000_000_000:
        return jsonify(error="Sensor readings are outside the allowed range."), 400
    device_id = str(data.get("device_id", ""))[:80] or None
    created_at = datetime.now(timezone.utc).isoformat()
    db = get_db()
    db.execute(
        """INSERT INTO sensor_readings
        (level_cm, tank_height_cm, tank_capacity_liters, source, device_id, created_at)
        VALUES (?, ?, ?, 'hardware', ?, ?)""",
        (level, height, capacity, device_id, created_at),
    )
    db.commit()
    return jsonify(reading={
        "level_cm": level, "tank_height_cm": height, "tank_capacity_liters": capacity,
        "source": "hardware", "device_id": device_id, "updated_at": created_at,
    }), 201


@app.get("/api/sensor/latest")
def latest_sensor():
    row = get_db().execute("SELECT * FROM sensor_readings ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return jsonify(reading=None, mode="demo")
    reading = dict(row)
    reading["updated_at"] = reading.pop("created_at")
    reading.pop("id", None)
    updated_at = datetime.fromisoformat(reading["updated_at"])
    reading["stale"] = (datetime.now(timezone.utc) - updated_at).total_seconds() > 120
    return jsonify(reading=reading, mode="hardware")


@app.get("/api/weather")
def weather_data():
    demo_series = {
        "daily": {"title": "Rainfall, day by day", "labels": ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"], "values": [0, 3, 0, 8, 14, 2, 0, 19, 7, 0, 12, 4]},
        "weekly": {"title": "This week, at a glance", "labels": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "values": [4, 12, 0, 21, 8, 17, 6]},
        "monthly": {"title": "Rainfall across the month", "labels": ["Wk 1", "Wk 2", "Wk 3", "Wk 4"], "values": [36, 58, 24, 71]},
    }
    api_url = os.environ.get("WEATHER_API_URL")
    api_key = os.environ.get("WEATHER_API_KEY")
    if not api_url or not api_key:
        return jsonify(mode="demo", series=demo_series)
    query = urlencode({
        "lat": os.environ.get("WEATHER_LATITUDE", ""),
        "lon": os.environ.get("WEATHER_LONGITUDE", ""),
        "appid": api_key,
    })
    separator = "&" if "?" in api_url else "?"
    upstream_request = Request(
        f"{api_url}{separator}{query}",
        headers={"Accept": "application/json", "User-Agent": "RainWise/1.0"},
    )
    try:
        with urlopen(upstream_request, timeout=8) as response:
            data = response.read(256 * 1024 + 1)
        if len(data) > 256 * 1024:
            return jsonify(error="Weather provider response exceeded the size limit."), 502
        provider_data = json.loads(data)
    except (URLError, TimeoutError, ValueError) as exc:
        app.logger.warning("Weather provider request failed: %s", exc)
        return jsonify(error="The configured weather provider could not be reached."), 502
    try:
        series = provider_data["series"]
        for period in ("daily", "weekly", "monthly"):
            labels = series[period]["labels"]
            values = series[period]["values"]
            if not isinstance(labels, list) or not isinstance(values, list) or len(labels) != len(values) or not values:
                raise ValueError
            if len(values) > 31 or any(
                not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0
                for value in values
            ):
                raise ValueError
            series[period] = {
                "title": str(series[period].get("title", period.title()))[:80],
                "labels": [str(label)[:20] for label in labels],
                "values": values,
            }
    except (KeyError, TypeError, ValueError):
        return jsonify(error="Weather provider must return valid RainWise daily, weekly and monthly series."), 502
    return jsonify(mode="live", series=series)


@app.get("/api/dashboard")
def dashboard():
    db = get_db()
    stats = db.execute(
        "SELECT COUNT(*) AS count, COALESCE(SUM(contribution_liters), 0) AS total FROM buildings"
    ).fetchone()
    sensor_count = db.execute("SELECT COUNT(*) AS count FROM sensor_readings").fetchone()["count"]
    user = current_user()
    user_buildings = []
    if user:
        user_buildings = [dict(row) for row in db.execute(
            "SELECT name, building_type, contribution_liters, created_at FROM buildings WHERE created_by = ? ORDER BY id DESC",
            (user["id"],),
        ).fetchall()]
    demo_total = 408300
    return jsonify(
        registered_buildings=stats["count"] + 3,
        estimated_collected_liters=round(stats["total"] + demo_total, 1),
        monitored_tanks=sensor_count + 18,
        potential_conservation_liters=round((stats["total"] + demo_total) * 0.72, 1),
        demo_data=True,
        user=user,
        user_buildings=user_buildings,
    )


@app.post("/api/contact")
def contact():
    data = json_body()
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip()
    message = str(data.get("message", "")).strip()
    if not name or len(name) > 100 or not valid_email(email):
        return jsonify(error="Enter a valid name and email address."), 400
    if not message or len(message) > 3000:
        return jsonify(error="Message is required and must be 3,000 characters or fewer."), 400
    get_db().execute(
        "INSERT INTO contact_messages (name, email, message, created_at) VALUES (?, ?, ?, ?)",
        (name, email, message, datetime.now(timezone.utc).isoformat()),
    )
    get_db().commit()
    return jsonify(message="Thanks for reaching out. Your message has been received."), 201


initialize_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
