#!/usr/bin/env python3
"""
LifeTrack - Personal Life Analytics Server
Receives GPS pings, tracks visits, classifies activities
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import sqlite3
from datetime import datetime, timedelta
import math
import os

app = Flask(__name__)
CORS(app)

DB_PATH = "/home/pi/lifetrack/lifetrack.db"
PLACE_RADIUS_METERS = 100

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate distance between two GPS points in meters"""
    R = 6371000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    a = math.sin(delta_phi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(delta_lambda/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))

def find_place(lat, lon):
    """Find if coordinates match a known place"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, latitude, longitude, radius_meters FROM places")
    for row in cursor.fetchall():
        dist = haversine_distance(lat, lon, row["latitude"], row["longitude"])
        if dist <= (row["radius_meters"] or PLACE_RADIUS_METERS):
            conn.close()
            return {"id": row["id"], "name": row["name"]}
    conn.close()
    return None

def get_current_visit():
    """Get the current open visit (no departure time)"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT v.*, p.name as place_name
        FROM visits_v2 v
        LEFT JOIN places p ON v.place_id = p.id
        WHERE v.departed_at IS NULL
        ORDER BY v.arrived_at DESC LIMIT 1
    """)
    row = cursor.fetchone()
    conn.close()
    return dict(row) if row else None

def close_visit(visit_id):
    """Close a visit by setting departure time"""
    conn = get_db()
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat() + "Z"
    cursor.execute("SELECT arrived_at FROM visits_v2 WHERE id = ?", (visit_id,))
    row = cursor.fetchone()
    if row:
        arrived = datetime.fromisoformat(row["arrived_at"].replace("Z", "+00:00"))
        duration = int((datetime.utcnow() - arrived.replace(tzinfo=None)).total_seconds() / 60)
        cursor.execute("UPDATE visits_v2 SET departed_at = ?, duration_minutes = ? WHERE id = ?", (now, duration, visit_id))
    conn.commit()
    conn.close()

def start_visit(place_id):
    """Start a new visit at a place"""
    conn = get_db()
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat() + "Z"
    cursor.execute("INSERT INTO visits_v2 (place_id, arrived_at) VALUES (?, ?)", (place_id, now))
    visit_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return visit_id

def update_place_suggestion(lat, lon):
    """Track frequently visited unknown locations"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, latitude, longitude, visit_count FROM place_suggestions WHERE dismissed = 0")
    for row in cursor.fetchall():
        if haversine_distance(lat, lon, row["latitude"], row["longitude"]) < PLACE_RADIUS_METERS:
            cursor.execute("UPDATE place_suggestions SET visit_count = visit_count + 1 WHERE id = ?", (row["id"],))
            conn.commit()
            conn.close()
            return
    cursor.execute("INSERT INTO place_suggestions (latitude, longitude) VALUES (?, ?)", (lat, lon))
    conn.commit()
    conn.close()


# ============= API ENDPOINTS =============

@app.route("/api/ping", methods=["POST"])
def receive_ping():
    """Receive GPS ping from phone (OwnTracks format)"""
    data = request.get_json() or {}

    lat = data.get("lat") or data.get("latitude")
    lon = data.get("lon") or data.get("longitude")

    if not lat or not lon:
        return jsonify({"error": "Missing lat/lon"}), 400

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO locations (timestamp, latitude, longitude, accuracy, altitude, speed, battery)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        data.get("timestamp") or datetime.utcnow().isoformat() + "Z",
        lat, lon,
        data.get("acc") or data.get("accuracy"),
        data.get("alt") or data.get("altitude"),
        data.get("vel") or data.get("speed"),
        data.get("batt") or data.get("battery")
    ))
    conn.commit()
    conn.close()

    place = find_place(lat, lon)
    current_visit = get_current_visit()

    if place:
        if current_visit:
            if current_visit["place_id"] != place["id"]:
                close_visit(current_visit["id"])
                start_visit(place["id"])
        else:
            start_visit(place["id"])
    else:
        if current_visit:
            close_visit(current_visit["id"])
        update_place_suggestion(lat, lon)

    return jsonify({"status": "ok", "place": place["name"] if place else None})

@app.route("/api/status")
def get_status():
    """Get current tracking status"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM locations ORDER BY timestamp DESC LIMIT 1")
    last_loc = cursor.fetchone()

    visit = get_current_visit()

    cursor.execute("""
        SELECT COUNT(*) as visits, SUM(duration_minutes) as total_mins
        FROM visits_v2 WHERE date(arrived_at) = date('now')
    """)
    today = cursor.fetchone()
    conn.close()

    duration = None
    if visit and visit.get("arrived_at"):
        try:
            arrived = datetime.fromisoformat(visit["arrived_at"].replace("Z", "+00:00"))
            mins = int((datetime.utcnow() - arrived.replace(tzinfo=None)).total_seconds() / 60)
            hours = mins // 60
            duration = f"{hours}h {mins % 60}m" if hours else f"{mins}m"
        except:
            pass

    return jsonify({
        "current_place": visit["place_name"] if visit else "Unknown",
        "duration": duration,
        "last_ping": last_loc["timestamp"] if last_loc else None,
        "today_visits": today["visits"] or 0,
        "today_minutes": today["total_mins"] or 0
    })

@app.route("/api/places", methods=["GET", "POST"])
def handle_places():
    """List or create places"""
    conn = get_db()
    cursor = conn.cursor()

    if request.method == "POST":
        data = request.get_json()
        cursor.execute("""
            INSERT INTO places (name, latitude, longitude, radius_meters)
            VALUES (?, ?, ?, ?)
        """, (data["name"], data["latitude"], data["longitude"], data.get("radius", 100)))
        place_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO place_profiles (place_id, is_home, is_workplace, category)
            VALUES (?, ?, ?, ?)
        """, (place_id, data.get("is_home", 0), data.get("is_workplace", 0), data.get("category")))
        conn.commit()
        conn.close()
        return jsonify({"id": place_id})

    cursor.execute("""
        SELECT p.*, pp.is_home, pp.is_workplace, pp.category
        FROM places p LEFT JOIN place_profiles pp ON p.id = pp.place_id
    """)
    places = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(places)

@app.route("/api/timeline")
def get_timeline():
    """Get today's timeline"""
    date = request.args.get("date", datetime.now().strftime("%Y-%m-%d"))
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT v.*, p.name as place_name, pp.is_workplace
        FROM visits_v2 v
        LEFT JOIN places p ON v.place_id = p.id
        LEFT JOIN place_profiles pp ON p.id = pp.place_id
        WHERE date(v.arrived_at) = ?
        ORDER BY v.arrived_at ASC
    """, (date,))
    timeline = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(timeline)

@app.route("/api/weekly")
def get_weekly():
    """Get weekly stats"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT date(arrived_at) as day,
               COUNT(*) as visits,
               SUM(duration_minutes) as total_mins,
               SUM(CASE WHEN pp.is_workplace = 1 THEN duration_minutes ELSE 0 END) as work_mins
        FROM visits_v2 v
        LEFT JOIN place_profiles pp ON v.place_id = pp.place_id
        WHERE arrived_at >= date('now', '-7 days')
        GROUP BY date(arrived_at)
        ORDER BY day DESC
    """)
    weekly = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(weekly)

@app.route("/api/suggestions")
def get_suggestions():
    """Get place suggestions"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT * FROM place_suggestions
        WHERE dismissed = 0 AND visit_count >= 3
        ORDER BY visit_count DESC
    """)
    suggestions = [dict(row) for row in cursor.fetchall()]
    conn.close()
    return jsonify(suggestions)

@app.route("/api/suggestions/<int:sid>/promote", methods=["POST"])
def promote_suggestion(sid):
    """Convert suggestion to place"""
    data = request.get_json()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM place_suggestions WHERE id = ?", (sid,))
    sug = cursor.fetchone()
    if not sug:
        conn.close()
        return jsonify({"error": "Not found"}), 404
    cursor.execute("INSERT INTO places (name, latitude, longitude) VALUES (?, ?, ?)",
                   (data["name"], sug["latitude"], sug["longitude"]))
    place_id = cursor.lastrowid
    cursor.execute("DELETE FROM place_suggestions WHERE id = ?", (sid,))
    conn.commit()
    conn.close()
    return jsonify({"place_id": place_id})

@app.route("/api/suggestions/<int:sid>/dismiss", methods=["POST"])
def dismiss_suggestion(sid):
    """Dismiss a suggestion"""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE place_suggestions SET dismissed = 1 WHERE id = ?", (sid,))
    conn.commit()
    conn.close()
    return jsonify({"status": "dismissed"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=True)
