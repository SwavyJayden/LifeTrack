#!/usr/bin/env python3
"""
LifeTrack - Standalone Flask Application
Personal life tracking and intelligence system
"""
from flask import Flask, render_template, jsonify, request, session, redirect, url_for
from functools import wraps
import subprocess
import json
import urllib.request
import sqlite3
import os
import sys
import traceback
from datetime import datetime, timedelta, date

app = Flask(__name__)
app.secret_key = "lifetrack-standalone-secret-key-2024"
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = 3600

LOGIN_PASSWORD = "pirouterLO2024"
LIFETRACK_DB = "/home/pi/lifetrack/lifetrack.db"

# ===============================
# Authentication
# ===============================

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('logged_in'):
            if request.is_json:
                return jsonify({'error': 'Not authenticated'}), 401
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        if request.form.get('password') == LOGIN_PASSWORD:
            session.permanent = True
            session['logged_in'] = True
            return redirect(url_for('index'))
        return render_template('login.html', error='Invalid password')
    return render_template('login.html', error=None)


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ===============================
# Main Routes
# ===============================

@app.route('/')
@login_required
def index():
    return render_template('index.html')


@app.route('/oauth/callback')
def oauth_callback():
    """Handle Google OAuth callback"""
    code = request.args.get('code')
    error = request.args.get('error')

    if error:
        return f"<h2>Authorization Failed</h2><p>{error}</p>", 400

    if not code:
        return "<h2>No authorization code received</h2>", 400

    try:
        import urllib.parse

        data = urllib.parse.urlencode({
            'client_id': '335948805724-rd5jp630pj5h74o4ecoh2204cdr9elbb.apps.googleusercontent.com',
            'client_secret': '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',
            'code': code,
            'grant_type': 'authorization_code',
            'redirect_uri': 'http://localhost:8080/oauth/callback'
        }).encode()

        req = urllib.request.Request(
            'https://oauth2.googleapis.com/token',
            data=data,
            headers={'Content-Type': 'application/x-www-form-urlencoded'}
        )

        with urllib.request.urlopen(req) as resp:
            tokens = json.loads(resp.read().decode())

        token_data = {
            'token': tokens['access_token'],
            'refresh_token': tokens.get('refresh_token'),
            'token_uri': 'https://oauth2.googleapis.com/token',
            'client_id': '335948805724-rd5jp630pj5h74o4ecoh2204cdr9elbb.apps.googleusercontent.com',
            'client_secret': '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',
            'scopes': ['https://www.googleapis.com/auth/calendar.readonly']
        }

        token_path = '/home/pi/lifetrack/token.json'
        with open(token_path, 'w') as f:
            json.dump(token_data, f, indent=2)
        os.chmod(token_path, 0o600)

        return """
        <html>
        <head><title>Calendar Connected!</title></head>
        <body style="font-family: system-ui; max-width: 500px; margin: 100px auto; text-align: center;">
            <h1>Calendar Connected!</h1>
            <p>Google Calendar is now linked to LifeTrack.</p>
            <p>Your events will appear in the morning briefing.</p>
            <a href="/" style="display: inline-block; margin-top: 20px; padding: 12px 24px; background: #8b5cf6; color: white; text-decoration: none; border-radius: 8px;">Back to Dashboard</a>
        </body>
        </html>
        """
    except Exception as e:
        return f"<h2>Error exchanging code</h2><pre>{str(e)}</pre>", 500


# ===============================
# Database Helper
# ===============================

def get_lifetrack_db():
    conn = sqlite3.connect(LIFETRACK_DB)
    conn.row_factory = sqlite3.Row
    return conn


# ===============================
# LifeTrack API Endpoints
# ===============================

@app.route("/api/lifetrack/status")
@login_required
def api_lifetrack_status():
    """Get current LifeTrack status"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT l.timestamp, p.name as place_name, l.latitude, l.longitude
            FROM locations l
            LEFT JOIN places p ON (
                abs(l.latitude - p.latitude) < 0.001 AND
                abs(l.longitude - p.longitude) < 0.001
            )
            ORDER BY l.timestamp DESC LIMIT 1
        """)
        row = cursor.fetchone()

        current_place = "Unknown"
        last_ping = "--"
        duration = "--"

        if row:
            current_place = row['place_name'] or "Unknown"
            try:
                ping_time = datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00'))
                now = datetime.now(ping_time.tzinfo) if ping_time.tzinfo else datetime.now()
                diff = now - ping_time
                if diff.total_seconds() < 60:
                    last_ping = "Just now"
                elif diff.total_seconds() < 3600:
                    last_ping = f"{int(diff.total_seconds() // 60)}m ago"
                else:
                    last_ping = f"{int(diff.total_seconds() // 3600)}h ago"
            except:
                last_ping = row['timestamp'][:16] if row['timestamp'] else "--"

        cursor.execute("""
            SELECT v.arrived_at, v.duration_minutes, p.name
            FROM visits_v2 v
            LEFT JOIN places p ON v.place_id = p.id
            WHERE v.departed_at IS NULL
            ORDER BY v.arrived_at DESC LIMIT 1
        """)
        visit = cursor.fetchone()
        if visit:
            current_place = visit['name'] or current_place
            if visit['duration_minutes']:
                hours = visit['duration_minutes'] // 60
                mins = visit['duration_minutes'] % 60
                duration = f"{hours}h {mins}m" if hours else f"{mins}m"

        cursor.execute("SELECT state FROM motion_states ORDER BY start_time DESC LIMIT 1")
        motion_row = cursor.fetchone()
        motion = motion_row['state'] if motion_row else "unknown"

        conn.close()

        return jsonify({
            "current_place": current_place,
            "last_ping": last_ping,
            "duration": duration,
            "motion_state": motion
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/timeline")
@login_required
def api_lifetrack_timeline():
    """Get today's timeline"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT v.id, v.arrived_at, v.departed_at, v.duration_minutes,
                   p.name as place_name,
                   pp.is_workplace
            FROM visits_v2 v
            LEFT JOIN places p ON v.place_id = p.id
            LEFT JOIN place_profiles pp ON v.place_id = pp.place_id
            WHERE date(v.arrived_at) = date('now')
            ORDER BY v.arrived_at ASC
        """)

        timeline = []
        for row in cursor.fetchall():
            arrived = row['arrived_at'][11:16] if row['arrived_at'] else "?"
            departed = row['departed_at'][11:16] if row['departed_at'] else "now"
            dur = f"{row['duration_minutes']}m" if row['duration_minutes'] else "ongoing"

            timeline.append({
                "place_name": row['place_name'] or "Unknown",
                "time_range": f"{arrived} - {departed}",
                "duration": dur,
                "is_work": bool(row['is_workplace'])
            })

        conn.close()
        return jsonify({"timeline": timeline})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/weekly")
@login_required
def api_lifetrack_weekly():
    """Get weekly stats"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT COUNT(DISTINCT date(timestamp)) as days
            FROM locations
            WHERE timestamp > datetime('now', '-7 days')
        """)
        days = cursor.fetchone()['days'] or 0

        cursor.execute("""
            SELECT COUNT(*) as pings FROM locations
            WHERE timestamp > datetime('now', '-7 days')
        """)
        pings = cursor.fetchone()['pings'] or 0

        cursor.execute("""
            SELECT SUM(duration_minutes) as mins
            FROM visits_v2 v
            JOIN places p ON v.place_id = p.id
            WHERE p.name = 'Home' AND v.arrived_at > datetime('now', '-7 days')
        """)
        home_mins = cursor.fetchone()['mins'] or 0
        home_hours = home_mins // 60

        cursor.execute("""
            SELECT SUM(v.duration_minutes) as mins
            FROM visits_v2 v
            JOIN place_profiles pp ON v.place_id = pp.place_id
            WHERE pp.is_workplace = 1 AND v.arrived_at > datetime('now', '-7 days')
        """)
        work_mins = cursor.fetchone()['mins'] or 0
        work_hours = work_mins // 60

        conn.close()

        return jsonify({
            "days_tracked": days,
            "total_pings": pings,
            "home_time": f"{home_hours}h",
            "work_time": f"{work_hours}h"
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/breakdown")
@login_required
def api_lifetrack_breakdown():
    """Get time breakdown by activity type for this week"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT COALESCE(SUM(duration_minutes), 0) as sleep_mins
            FROM oura_sleep_cache
            WHERE date >= date('now', '-7 days')
        """)
        sleep_mins = cursor.fetchone()['sleep_mins'] or 0

        cursor.execute("""
            SELECT COALESCE(ac.corrected_activity_type, ac.activity_type) as activity,
                   SUM(v.duration_minutes) as mins
            FROM visits_v2 v
            JOIN activity_classifications ac ON v.id = ac.visit_id
            WHERE v.arrived_at > datetime('now', '-7 days')
            GROUP BY activity
            ORDER BY mins DESC
        """)

        breakdown = {'sleep': sleep_mins}
        total = sleep_mins
        for row in cursor.fetchall():
            activity = row['activity'] or 'other'
            mins = row['mins'] or 0
            if activity in ('work_shift', 'job_site', 'work'):
                breakdown['work'] = breakdown.get('work', 0) + mins
            elif activity == 'home':
                breakdown['home'] = breakdown.get('home', 0) + mins
            elif activity in ('commute', 'driving'):
                breakdown['commute'] = breakdown.get('commute', 0) + mins
            elif activity in ('errand', 'shopping', 'grocery'):
                breakdown['errands'] = breakdown.get('errands', 0) + mins
            else:
                breakdown['other'] = breakdown.get('other', 0) + mins
            total += mins

        conn.close()

        result = []
        colors = {'sleep': '#6366f1', 'work': '#f59e0b', 'home': '#22c55e', 'commute': '#8b5cf6', 'errands': '#ec4899', 'other': '#64748b'}
        for activity in ['sleep', 'work', 'home', 'commute', 'errands', 'other']:
            mins = breakdown.get(activity, 0)
            pct = round(mins / total * 100) if total > 0 else 0
            hours = mins // 60
            result.append({
                'activity': activity,
                'minutes': mins,
                'hours': hours,
                'percent': pct,
                'color': colors.get(activity, '#64748b')
            })

        return jsonify({"breakdown": result, "total_minutes": total})
    except Exception as e:
        return jsonify({"error": str(e), "breakdown": [], "total_minutes": 0})


@app.route("/api/lifetrack/efficiency")
@login_required
def api_lifetrack_efficiency():
    """Get efficiency metrics with week-over-week comparison"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        def get_week_stats(days_ago_start, days_ago_end):
            cursor.execute(f"""
                SELECT AVG(v.duration_minutes) as avg_commute
                FROM visits_v2 v
                JOIN activity_classifications ac ON v.id = ac.visit_id
                WHERE COALESCE(ac.corrected_activity_type, ac.activity_type) IN ('commute', 'driving')
                  AND v.arrived_at > datetime('now', '{days_ago_start} days')
                  AND v.arrived_at <= datetime('now', '{days_ago_end} days')
            """)
            avg_commute = cursor.fetchone()['avg_commute'] or 0

            cursor.execute(f"""
                SELECT SUM(v.duration_minutes) as work_mins
                FROM visits_v2 v
                JOIN activity_classifications ac ON v.id = ac.visit_id
                WHERE COALESCE(ac.corrected_activity_type, ac.activity_type) IN ('work_shift', 'job_site', 'work')
                  AND v.arrived_at > datetime('now', '{days_ago_start} days')
                  AND v.arrived_at <= datetime('now', '{days_ago_end} days')
            """)
            work_mins = cursor.fetchone()['work_mins'] or 0

            cursor.execute(f"""
                SELECT SUM(v.duration_minutes) as total_mins
                FROM visits_v2 v
                JOIN activity_classifications ac ON v.id = ac.visit_id
                WHERE COALESCE(ac.corrected_activity_type, ac.activity_type) != 'home'
                  AND v.arrived_at > datetime('now', '{days_ago_start} days')
                  AND v.arrived_at <= datetime('now', '{days_ago_end} days')
            """)
            total_active = cursor.fetchone()['total_mins'] or 0

            return {
                'avg_commute': round(avg_commute),
                'work_hours': work_mins // 60,
                'productive_pct': round(work_mins / total_active * 100) if total_active > 0 else 0
            }

        this_week = get_week_stats('-7', '0')
        last_week = get_week_stats('-14', '-7')
        conn.close()

        def trend(current, previous):
            if current > previous: return 'up'
            if current < previous: return 'down'
            return 'same'

        return jsonify({
            "avg_commute": this_week['avg_commute'],
            "commute_trend": trend(last_week['avg_commute'], this_week['avg_commute']),
            "work_hours": this_week['work_hours'],
            "work_trend": trend(this_week['work_hours'], last_week['work_hours']),
            "productive_pct": this_week['productive_pct'],
            "productive_trend": trend(this_week['productive_pct'], last_week['productive_pct']),
            "last_week": last_week
        })
    except Exception as e:
        return jsonify({"error": str(e), "avg_commute": 0, "work_hours": 0, "productive_pct": 0})


@app.route("/api/lifetrack/places")
@login_required
def api_lifetrack_places():
    """Get saved places"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT p.id, p.name, p.category,
                   (SELECT COUNT(*) FROM visits_v2 WHERE place_id = p.id) as visit_count
            FROM places p
            ORDER BY visit_count DESC
        """)

        places = []
        for row in cursor.fetchall():
            places.append({
                "id": row['id'],
                "name": row['name'],
                "category": row['category'],
                "visit_count": row['visit_count']
            })

        conn.close()
        return jsonify({"places": places})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/summary")
@login_required
def api_lifetrack_summary():
    """Generate quick personal summary"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        parts = []

        cursor.execute("""
            SELECT v.duration_minutes, p.name,
                   COALESCE(ac.corrected_activity_type, ac.activity_type) as activity,
                   datetime(v.departed_at, '-6 hours') as departed_local
            FROM visits_v2 v
            LEFT JOIN places p ON v.place_id = p.id
            LEFT JOIN activity_classifications ac ON v.id = ac.visit_id
            WHERE v.departed_at IS NOT NULL
            ORDER BY v.departed_at DESC LIMIT 1
        """)
        last_visit = cursor.fetchone()
        if last_visit and last_visit['activity'] in ('work_shift', 'job_site', 'work'):
            hours = last_visit['duration_minutes'] // 60
            place = last_visit['name'] or 'work'
            parts.append(f"Worked a {hours}h shift at {place}")

        cursor.execute("""
            SELECT p.name, datetime(v.arrived_at, '-6 hours') as arrived_local
            FROM visits_v2 v
            LEFT JOIN places p ON v.place_id = p.id
            WHERE v.departed_at IS NULL
            ORDER BY v.arrived_at DESC LIMIT 1
        """)
        current = cursor.fetchone()
        if current and current['name']:
            try:
                arr = datetime.strptime(current['arrived_local'], '%Y-%m-%d %H:%M:%S')
                hours_here = int((datetime.now() - arr).total_seconds() / 3600)
                if parts:
                    parts.append(f"has been {current['name'].lower()} for {hours_here}h")
                else:
                    parts.append(f"Has been {current['name'].lower()} for {hours_here}h")
            except:
                if parts:
                    parts.append(f"is currently at {current['name']}")
                else:
                    parts.append(f"Currently at {current['name']}")

        cursor.execute("""
            SELECT duration_minutes, sleep_score FROM oura_sleep_cache
            ORDER BY date DESC LIMIT 1
        """)
        sleep = cursor.fetchone()
        if sleep and sleep['duration_minutes']:
            sleep_hours = round(sleep['duration_minutes'] / 60, 1)
            parts.append(f"and got {sleep_hours}h of sleep last night")

        conn.close()

        if parts:
            summary = ", ".join(parts) + "."
            summary = summary[0].upper() + summary[1:]
        else:
            summary = "No recent activity data."

        return jsonify({"summary": summary})
    except Exception as e:
        return jsonify({"summary": "Unable to generate summary.", "error": str(e)})


@app.route("/api/lifetrack/ai-insight")
@login_required
def api_lifetrack_ai_insight():
    """Get AI insight"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT ai_insights, date FROM daily_summaries
            WHERE ai_insights IS NOT NULL AND ai_insights != ''
            ORDER BY date DESC LIMIT 1
        """)
        row = cursor.fetchone()
        conn.close()

        if row:
            return jsonify({
                "insight": row['ai_insights'],
                "timestamp": row['date']
            })
        return jsonify({"insight": None, "timestamp": None})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/ai-insight/refresh", methods=["POST"])
@login_required
def api_lifetrack_ai_insight_refresh():
    """Trigger AI insight refresh"""
    try:
        env = os.environ.copy()
        env["HOME"] = "/home/pi"
        result = subprocess.run(
            ["python3", "/home/pi/lifetrack/ai_analyzer.py"],
            capture_output=True, text=True, timeout=120, env=env
        )
        if result.returncode == 0:
            return jsonify({"success": True})
        return jsonify({"success": False, "error": result.stderr[:200]})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/lifetrack/classifications")
@login_required
def api_lifetrack_classifications():
    """Get recent activity classifications"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT ac.id, ac.activity_type, ac.corrected_activity_type, ac.confidence,
                   ac.reasoning, ac.user_corrected, ac.model_used,
                   v.duration_minutes, v.arrived_at,
                   p.name as place_name
            FROM activity_classifications ac
            JOIN visits_v2 v ON ac.visit_id = v.id
            LEFT JOIN places p ON v.place_id = p.id
            ORDER BY v.arrived_at DESC
            LIMIT 20
        """)

        classifications = []
        for row in cursor.fetchall():
            classifications.append({
                "id": row['id'],
                "activity_type": row['activity_type'],
                "corrected_type": row['corrected_activity_type'],
                "confidence": row['confidence'],
                "user_corrected": bool(row['user_corrected']),
                "model_used": row['model_used'],
                "duration": row['duration_minutes'],
                "date": row['arrived_at'][:10] if row['arrived_at'] else "",
                "place_name": row['place_name']
            })

        conn.close()
        return jsonify({"classifications": classifications})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/classifications/<int:classification_id>/correct", methods=["POST"])
@login_required
def api_lifetrack_correct_classification(classification_id):
    """Correct an activity classification"""
    data = request.get_json() or {}
    new_type = data.get("activity_type")

    if not new_type:
        return jsonify({"error": "activity_type is required"}), 400

    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            UPDATE activity_classifications
            SET user_corrected = 1,
                corrected_activity_type = ?,
                updated_at = datetime('now')
            WHERE id = ?
        """, (new_type, classification_id))

        if cursor.rowcount == 0:
            conn.close()
            return jsonify({"error": "Classification not found"}), 404

        conn.commit()
        conn.close()
        return jsonify({"success": True, "message": f"Classification updated to '{new_type}'"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/accuracy")
@login_required
def api_lifetrack_accuracy():
    """Get classification accuracy stats"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN user_corrected = 1 THEN 1 ELSE 0 END) as corrections
            FROM activity_classifications
        """)
        row = cursor.fetchone()
        total = row['total'] or 0
        corrections = row['corrections'] or 0
        accuracy = ((total - corrections) / total * 100) if total > 0 else 100

        cursor.execute("SELECT COUNT(*) as cnt FROM learned_rules")
        rules_count = cursor.fetchone()['cnt'] or 0

        cursor.execute("""
            SELECT model_used, COUNT(*) as count
            FROM activity_classifications
            WHERE model_used IS NOT NULL
            GROUP BY model_used
        """)
        model_usage = {}
        for r in cursor.fetchall():
            model_usage[r['model_used'] or 'haiku'] = r['count']

        conn.close()

        return jsonify({
            "total_classifications": total,
            "corrections": corrections,
            "accuracy_rate": round(accuracy, 1),
            "learned_rules": rules_count,
            "model_usage": model_usage
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/process", methods=["POST"])
@login_required
def api_lifetrack_process():
    """Run daily processing"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from intelligence.processor import LifeTrackProcessor
        processor = LifeTrackProcessor()
        processor.process_recent_data()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)})


@app.route("/api/lifetrack/suggestions")
@login_required
def api_lifetrack_suggestions():
    """Get discovered location clusters that could become places"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, center_lat, center_lon, visit_count, suggested_name, category_guess
            FROM discovered_clusters
            WHERE is_dismissed = 0 AND promoted_to_place_id IS NULL
            ORDER BY visit_count DESC
            LIMIT 10
        """)

        suggestions = []
        for row in cursor.fetchall():
            suggestions.append({
                "id": row['id'],
                "lat": row['center_lat'],
                "lon": row['center_lon'],
                "visit_count": row['visit_count'],
                "suggested_name": row['suggested_name'] or f"Location ({row['center_lat']:.3f}, {row['center_lon']:.3f})",
                "category": row['category_guess']
            })

        conn.close()
        return jsonify({"suggestions": suggestions})
    except Exception as e:
        return jsonify({"suggestions": [], "error": str(e)})


@app.route("/api/lifetrack/suggestions/<int:suggestion_id>/promote", methods=["POST"])
@login_required
def api_lifetrack_promote_suggestion(suggestion_id):
    """Promote a cluster to a named place"""
    data = request.get_json() or {}
    name = data.get("name", "").strip()

    if not name:
        return jsonify({"error": "Name is required"}), 400

    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("SELECT center_lat, center_lon, category_guess FROM discovered_clusters WHERE id = ?", (suggestion_id,))
        cluster = cursor.fetchone()
        if not cluster:
            conn.close()
            return jsonify({"error": "Cluster not found"}), 404

        cursor.execute("""
            INSERT INTO places (name, latitude, longitude, category, radius_meters)
            VALUES (?, ?, ?, ?, 100)
        """, (name, cluster['center_lat'], cluster['center_lon'], cluster['category_guess']))
        place_id = cursor.lastrowid

        cursor.execute("UPDATE discovered_clusters SET promoted_to_place_id = ? WHERE id = ?", (place_id, suggestion_id))

        conn.commit()
        conn.close()
        return jsonify({"success": True, "place_id": place_id})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/suggestions/<int:suggestion_id>/dismiss", methods=["POST"])
@login_required
def api_lifetrack_dismiss_suggestion(suggestion_id):
    """Dismiss a cluster suggestion"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()
        cursor.execute("UPDATE discovered_clusters SET is_dismissed = 1 WHERE id = ?", (suggestion_id,))
        conn.commit()
        conn.close()
        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/lifetrack/mapdata")
@login_required
def api_lifetrack_mapdata():
    """Get map data: current location and all places"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, name, latitude, longitude, category
            FROM places
            WHERE latitude IS NOT NULL AND longitude IS NOT NULL
        """)
        places = []
        for row in cursor.fetchall():
            places.append({
                "id": row['id'],
                "name": row['name'],
                "lat": row['latitude'],
                "lon": row['longitude'],
                "category": row['category']
            })

        cursor.execute("""
            SELECT l.latitude, l.longitude, p.name as place_name
            FROM locations l
            LEFT JOIN places p ON (
                abs(l.latitude - p.latitude) < 0.001 AND
                abs(l.longitude - p.longitude) < 0.001
            )
            ORDER BY l.timestamp DESC LIMIT 1
        """)
        current = None
        row = cursor.fetchone()
        if row:
            current = {
                "lat": row['latitude'],
                "lon": row['longitude'],
                "place": row['place_name']
            }

        conn.close()
        return jsonify({"places": places, "current": current})
    except Exception as e:
        return jsonify({"places": [], "current": None, "error": str(e)})


@app.route("/api/lifetrack/daily-view/<date_str>")
@login_required
def api_lifetrack_daily_view(date_str):
    """Get complete 24-hour breakdown for a single day with gap detection"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()
        blocks = []

        TZ_OFFSET_HOURS = -6

        def utc_to_local(utc_str):
            if not utc_str:
                return None
            try:
                if '+' in utc_str or utc_str.endswith('Z'):
                    utc_str = utc_str.split('+')[0].replace('Z', '')
                if 'T' in utc_str:
                    dt = datetime.fromisoformat(utc_str[:19])
                else:
                    dt = datetime.strptime(utc_str[:19], '%Y-%m-%d %H:%M:%S')
                local_dt = dt + timedelta(hours=TZ_OFFSET_HOURS)
                return local_dt.strftime('%Y-%m-%d %H:%M:%S')
            except:
                return utc_str

        cursor.execute("""
            SELECT bedtime_start, bedtime_end, duration_minutes, sleep_score
            FROM oura_sleep_cache
            WHERE date(bedtime_end) = ? OR date(bedtime_start) = ?
        """, (date_str, date_str))

        for row in cursor.fetchall():
            if row['bedtime_start'] and row['bedtime_end']:
                start = row['bedtime_start']
                end = row['bedtime_end']
                day_start = f"{date_str}T00:00:00"
                day_end = f"{date_str}T23:59:59"

                if start < day_start:
                    start = day_start
                if end > day_end:
                    end = day_end

                try:
                    s = datetime.fromisoformat(start.replace('Z', '+00:00').split('+')[0])
                    e = datetime.fromisoformat(end.replace('Z', '+00:00').split('+')[0])
                    dur = int((e - s).total_seconds() / 60)
                    if dur > 0:
                        blocks.append({
                            'type': 'sleep',
                            'category': 'sleep',
                            'start': start,
                            'end': end,
                            'duration_minutes': dur,
                            'label': 'Sleep',
                            'metadata': {'score': row['sleep_score']}
                        })
                except:
                    pass

        cursor.execute("""
            SELECT v.id, v.arrived_at, v.departed_at, v.duration_minutes,
                   p.name as place_name,
                   COALESCE(ac.corrected_activity_type, ac.activity_type) as activity
            FROM visits_v2 v
            LEFT JOIN places p ON v.place_id = p.id
            LEFT JOIN activity_classifications ac ON v.id = ac.visit_id
            WHERE date(datetime(v.arrived_at, '-6 hours')) = ?
            ORDER BY v.arrived_at
        """, (date_str,))

        category_map = {
            'work_shift': 'work', 'job_site': 'work', 'work': 'work',
            'home': 'home', 'morning_routine': 'home', 'evening_routine': 'home',
            'commute': 'commute', 'driving': 'commute',
            'errand': 'errands', 'shopping': 'errands', 'grocery': 'errands'
        }

        now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        for row in cursor.fetchall():
            activity = row['activity']
            place_name = row['place_name'] or ''

            if activity:
                category = category_map.get(activity, 'other')
            elif place_name.lower() == 'home':
                category = 'home'
                activity = 'home'
            elif 'work' in place_name.lower() or 'whataburger' in place_name.lower():
                category = 'work'
                activity = 'work'
            else:
                category = 'other'
                activity = 'other'

            end_time_utc = row['departed_at']
            is_ongoing = False
            if not end_time_utc:
                end_time_utc = (datetime.now() - timedelta(hours=TZ_OFFSET_HOURS)).strftime('%Y-%m-%d %H:%M:%S')
                is_ongoing = True

            dur = row['duration_minutes']
            if is_ongoing and row['arrived_at']:
                try:
                    arr = datetime.strptime(row['arrived_at'][:19], '%Y-%m-%d %H:%M:%S')
                    end = datetime.strptime(end_time_utc[:19], '%Y-%m-%d %H:%M:%S')
                    dur = int((end - arr).total_seconds() / 60)
                except:
                    dur = 0

            start_local = utc_to_local(row['arrived_at'])
            end_local = utc_to_local(end_time_utc)

            blocks.append({
                'type': 'visit',
                'category': category,
                'start': start_local,
                'end': end_local,
                'duration_minutes': dur or 0,
                'label': (row['place_name'] or activity) + (' (now)' if is_ongoing else ''),
                'visit_id': row['id'],
                'ongoing': is_ongoing,
                'activity': activity
            })

        conn.close()

        blocks.sort(key=lambda x: x['start'])

        day_start = f"{date_str}T00:00:00"
        day_end = f"{date_str}T23:59:59"
        blocks_with_gaps = []
        prev_end = day_start

        def parse_time(t):
            try:
                return datetime.fromisoformat(t.replace('Z', '+00:00').split('+')[0])
            except:
                return datetime.fromisoformat(t[:19])

        def classify_gap(start_time, duration):
            hour = start_time.hour
            if hour >= 22 or hour < 6:
                return "Likely rest"
            elif 11 <= hour <= 14 and 20 <= duration <= 90:
                return "Possible lunch"
            elif duration < 20:
                return "Transit"
            else:
                return "Untracked"

        for block in blocks:
            block_start = block['start']
            try:
                prev_end_dt = parse_time(prev_end)
                block_start_dt = parse_time(block_start)

                gap_minutes = int((block_start_dt - prev_end_dt).total_seconds() / 60)
                if gap_minutes >= 5:
                    blocks_with_gaps.append({
                        'type': 'gap',
                        'category': 'gap',
                        'start': prev_end,
                        'end': block_start,
                        'duration_minutes': gap_minutes,
                        'label': classify_gap(prev_end_dt, gap_minutes)
                    })
            except:
                pass

            blocks_with_gaps.append(block)
            prev_end = block.get('end') or block['start']

        try:
            prev_end_dt = parse_time(prev_end)
            day_end_dt = parse_time(day_end)
            gap_minutes = int((day_end_dt - prev_end_dt).total_seconds() / 60)
            if gap_minutes >= 5:
                blocks_with_gaps.append({
                    'type': 'gap',
                    'category': 'gap',
                    'start': prev_end,
                    'end': day_end,
                    'duration_minutes': gap_minutes,
                    'label': 'End of day'
                })
        except:
            pass

        summary = {'sleep': 0, 'work': 0, 'home': 0, 'commute': 0, 'errands': 0, 'gap': 0, 'other': 0}
        for block in blocks_with_gaps:
            cat = block['category']
            if cat in summary:
                summary[cat] += block['duration_minutes']
            else:
                summary['other'] += block['duration_minutes']

        total = sum(summary.values())

        return jsonify({
            "date": date_str,
            "blocks": blocks_with_gaps,
            "summary": summary,
            "total_minutes": total,
            "coverage_pct": round(total / 1440 * 100, 1)
        })
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/goals")
@login_required
def api_lifetrack_goals():
    """Get goals with current progress"""
    try:
        conn = get_lifetrack_db()
        cursor = conn.cursor()

        cursor.execute("SELECT goal_type, target_minutes_weekly, comparison FROM daily_goals WHERE enabled = 1")
        goals = []
        for row in cursor.fetchall():
            goal_type = row['goal_type']
            target = row['target_minutes_weekly']
            comparison = row['comparison']

            week_start = (datetime.now() - timedelta(days=datetime.now().weekday())).strftime("%Y-%m-%d")

            if goal_type == 'sleep':
                cursor.execute("""
                    SELECT COALESCE(SUM(duration_minutes), 0) as total
                    FROM oura_sleep_cache WHERE date >= ?
                """, (week_start,))
                current = cursor.fetchone()['total']
            elif goal_type == 'work':
                cursor.execute("""
                    SELECT COALESCE(SUM(v.duration_minutes), 0) as total
                    FROM visits_v2 v
                    JOIN activity_classifications ac ON v.id = ac.visit_id
                    WHERE v.arrived_at >= ?
                    AND COALESCE(ac.corrected_activity_type, ac.activity_type) IN ('work_shift', 'job_site', 'work')
                """, (week_start,))
                current = cursor.fetchone()['total']
            elif goal_type == 'commute':
                cursor.execute("""
                    SELECT COALESCE(SUM(v.duration_minutes), 0) as total
                    FROM visits_v2 v
                    JOIN activity_classifications ac ON v.id = ac.visit_id
                    WHERE v.arrived_at >= ?
                    AND COALESCE(ac.corrected_activity_type, ac.activity_type) IN ('commute', 'driving')
                """, (week_start,))
                current = cursor.fetchone()['total']
            else:
                current = 0

            goals.append({
                "type": goal_type,
                "target": target,
                "current": current,
                "comparison": comparison,
                "label": goal_type.title()
            })

        conn.close()
        return jsonify({"goals": goals})
    except Exception as e:
        return jsonify({"error": str(e)})


# ============================================================================
# Calendar Integration & Insights Endpoints
# ============================================================================

@app.route("/api/lifetrack/life-goals")
@login_required
def api_lifetrack_life_goals():
    """Get life goals with current progress"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from insights_engine import get_all_goals, update_goal_progress

        update_goal_progress()
        goals = get_all_goals()
        return jsonify({"goals": goals, "success": True})
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/life-goals", methods=["POST"])
@login_required
def api_lifetrack_update_goal():
    """Update a life goal's target value"""
    try:
        data = request.get_json()
        goal_name = data.get('name')
        target_value = data.get('target_value')

        if not goal_name or target_value is None:
            return jsonify({"error": "Missing name or target_value"})

        conn = get_lifetrack_db()
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE life_goals SET target_value = ?, updated_at = datetime('now')
            WHERE name = ?
        """, (target_value, goal_name))
        conn.commit()
        conn.close()

        return jsonify({"success": True})
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/lifetrack/calendar/today")
@login_required
def api_lifetrack_calendar_today():
    """Get today's calendar events"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from calendar_sync import get_todays_schedule

        events = get_todays_schedule()
        return jsonify({"events": events, "success": True})
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/calendar/sync", methods=["POST"])
@login_required
def api_lifetrack_calendar_sync():
    """Trigger a calendar sync"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from calendar_sync import sync_calendar

        result = sync_calendar()
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc(), "success": False})


@app.route("/api/lifetrack/insights/daily")
@login_required
def api_lifetrack_insights_daily():
    """Get today's insight report"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from insights_engine import generate_daily_insight

        date_str = request.args.get('date')
        if date_str:
            target_date = date.fromisoformat(date_str)
        else:
            target_date = date.today()

        insight = generate_daily_insight(target_date)
        return jsonify(insight)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/insights/weekly")
@login_required
def api_lifetrack_insights_weekly():
    """Get weekly insight and projections"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from insights_engine import generate_weekly_insight

        insight = generate_weekly_insight()
        return jsonify(insight)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


# ============================================================================
# Life Intelligence Endpoints
# ============================================================================

@app.route("/api/lifetrack/life-score")
@login_required
def api_lifetrack_life_score():
    """Get current life score and breakdown"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import calculate_life_score

        score = calculate_life_score()
        return jsonify(score)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/streaks")
@login_required
def api_lifetrack_streaks():
    """Get current streaks"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import get_streaks

        streaks = get_streaks()
        return jsonify(streaks)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/morning-briefing")
@login_required
def api_lifetrack_morning_briefing():
    """Get morning briefing"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import generate_morning_briefing

        briefing = generate_morning_briefing()
        return jsonify(briefing)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/recommendations")
@login_required
def api_lifetrack_recommendations():
    """Get smart recommendations"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import generate_smart_recommendations

        recs = generate_smart_recommendations()
        return jsonify({"recommendations": recs})
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/anomalies")
@login_required
def api_lifetrack_anomalies():
    """Get detected anomalies"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import detect_anomalies

        anomalies = detect_anomalies()
        return jsonify({"anomalies": anomalies})
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/weekly-review")
@login_required
def api_lifetrack_weekly_review():
    """Get comprehensive AI weekly review"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import generate_weekly_review

        review = generate_weekly_review()
        return jsonify(review)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/time-blocks")
@login_required
def api_lifetrack_time_blocks():
    """Get time block analysis"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import analyze_time_blocks

        analysis = analyze_time_blocks()
        return jsonify(analysis)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/work-schedule")
@login_required
def api_lifetrack_work_schedule():
    """Get detected work schedule patterns"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import detect_work_schedule

        schedule = detect_work_schedule()
        return jsonify(schedule)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/habits")
@login_required
def api_lifetrack_habits():
    """Get habit insights"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import get_habit_insights

        habits = get_habit_insights()
        return jsonify(habits)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/productivity")
@login_required
def api_lifetrack_productivity():
    """Get productivity metrics"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import get_productivity_metrics

        metrics = get_productivity_metrics()
        return jsonify(metrics)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/notification-digest")
@login_required
def api_lifetrack_notification_digest():
    """Get notification digest for alerts"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import get_notification_digest

        digest = get_notification_digest()
        return jsonify(digest)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/notifications")
@login_required
def api_lifetrack_notifications():
    """Get recent notifications"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from notification_sender import get_recent_notifications

        notifications = get_recent_notifications(limit=10)
        return jsonify({"notifications": notifications})
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/notifications/config", methods=["GET", "POST"])
@login_required
def api_lifetrack_notifications_config():
    """Get or update notification configuration"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from notification_sender import load_config, save_config

        if request.method == "POST":
            data = request.get_json()
            config = load_config()
            config.update(data)
            save_config(config)
            return jsonify({"success": True, "config": config})
        else:
            config = load_config()
            return jsonify(config)
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/notifications/test", methods=["POST"])
@login_required
def api_lifetrack_notifications_test():
    """Send a test notification"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from notification_sender import send_pushover

        success = send_pushover(
            "LifeTrack Test",
            "This is a test notification from LifeTrack.",
            priority=-1
        )
        return jsonify({"success": success})
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/lifetrack/comprehensive")
@login_required
def api_lifetrack_comprehensive():
    """Get comprehensive life intelligence data in one call"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import (
            calculate_life_score, get_streaks, generate_smart_recommendations,
            detect_anomalies, detect_work_schedule, get_productivity_metrics
        )

        return jsonify({
            "life_score": calculate_life_score(),
            "streaks": get_streaks(),
            "recommendations": generate_smart_recommendations(),
            "anomalies": detect_anomalies(),
            "work_schedule": detect_work_schedule(),
            "productivity": get_productivity_metrics()
        })
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


# ============================================================================
# iOS Shortcuts API (No login required, uses API key)
# ============================================================================

def verify_shortcuts_key():
    """Verify iOS Shortcuts API key"""
    sys.path.insert(0, '/home/pi/lifetrack')
    from shortcuts_api import verify_api_key
    key = request.args.get('key', '')
    return verify_api_key(key)


@app.route("/api/shortcuts/briefing")
def api_shortcuts_briefing():
    """Get morning briefing for iOS Shortcuts"""
    if not verify_shortcuts_key():
        return jsonify({"error": "Invalid API key"}), 401
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import generate_morning_briefing
        from shortcuts_api import format_briefing_for_siri
        briefing = generate_morning_briefing()
        siri_text = format_briefing_for_siri(briefing)
        return jsonify({"text": siri_text, "data": briefing})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/shortcuts/status")
def api_shortcuts_status():
    """Get current status for iOS Shortcuts"""
    if not verify_shortcuts_key():
        return jsonify({"error": "Invalid API key"}), 401
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from shortcuts_api import format_status_for_siri
        conn = get_lifetrack_db()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT l.lat, l.lon, p.name as place_name,
                   ROUND((julianday('now') - julianday(v.arrived_at)) * 24, 1) as hours_here
            FROM location_pings l
            LEFT JOIN visits_v2 v ON v.id = (SELECT MAX(id) FROM visits_v2 WHERE departed_at IS NULL)
            LEFT JOIN places p ON v.place_id = p.id
            ORDER BY l.id DESC LIMIT 1
        """)
        row = cursor.fetchone()
        conn.close()
        if row:
            status = {"current_place": row['place_name'] or 'Unknown',
                     "duration": f"{row['hours_here'] or 0:.1f} hours", "motion_state": "stationary"}
        else:
            status = {"current_place": "Unknown", "duration": "Unknown", "motion_state": "Unknown"}
        siri_text = format_status_for_siri(status)
        return jsonify({"text": siri_text, "data": status})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/shortcuts/score")
def api_shortcuts_score():
    """Get life score for iOS Shortcuts"""
    if not verify_shortcuts_key():
        return jsonify({"error": "Invalid API key"}), 401
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import calculate_life_score
        score = calculate_life_score()
        siri_text = f"Your life score is {int(score['total_score'])} out of 100, grade {score['grade']}."
        return jsonify({"text": siri_text, "data": score})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/shortcuts/goals")
def api_shortcuts_goals():
    """Get goals progress for iOS Shortcuts"""
    if not verify_shortcuts_key():
        return jsonify({"error": "Invalid API key"}), 401
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from life_intelligence import get_weekly_goals_progress
        from shortcuts_api import format_goals_for_siri
        goals = get_weekly_goals_progress()
        siri_text = format_goals_for_siri(goals)
        return jsonify({"text": siri_text, "data": goals})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/shortcuts/sleep")
def api_shortcuts_sleep():
    """Get sleep/recovery status for iOS Shortcuts"""
    if not verify_shortcuts_key():
        return jsonify({"error": "Invalid API key"}), 401
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import get_readiness_recommendations, calculate_sleep_debt

        readiness = get_readiness_recommendations()
        debt = calculate_sleep_debt(days=7)

        lines = []
        lines.append(f"Readiness score is {readiness.get('readiness_score', 0)}, rated {readiness.get('tier', 'unknown')}.")

        if debt.get('current_debt_hours', 0) > 2:
            lines.append(f"You have {debt['current_debt_hours']:.1f} hours of sleep debt.")
        elif debt.get('current_debt_hours', 0) < 0:
            lines.append("You're ahead on sleep.")
        else:
            lines.append("Sleep is balanced.")

        if readiness.get('recommendations', {}).get('activity'):
            lines.append(readiness['recommendations']['activity'])

        siri_text = ' '.join(lines)
        return jsonify({"text": siri_text, "readiness": readiness, "debt": debt})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/shortcuts/key")
@login_required
def api_shortcuts_get_key():
    """Get API key for iOS Shortcuts (requires login)"""
    sys.path.insert(0, '/home/pi/lifetrack')
    from shortcuts_api import get_api_key
    key = get_api_key()
    base_url = request.host_url.rstrip('/')
    return jsonify({
        "api_key": key,
        "endpoints": {
            "briefing": f"{base_url}/api/shortcuts/briefing?key={key}",
            "status": f"{base_url}/api/shortcuts/status?key={key}",
            "goals": f"{base_url}/api/shortcuts/goals?key={key}",
            "score": f"{base_url}/api/shortcuts/score?key={key}",
            "sleep": f"{base_url}/api/shortcuts/sleep?key={key}"
        },
        "instructions": "Use these URLs in iOS Shortcuts with 'Get Contents of URL' action. The 'text' field contains Siri-friendly speech."
    })


# ============================================================================
# Sleep Intelligence API
# ============================================================================

@app.route("/api/sleep/report")
@login_required
def api_sleep_report():
    """Get comprehensive sleep intelligence report"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import generate_sleep_report
        return jsonify(generate_sleep_report())
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


@app.route("/api/sleep/debt")
@login_required
def api_sleep_debt():
    """Get sleep debt analysis"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import calculate_sleep_debt
        return jsonify(calculate_sleep_debt())
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/sleep/hrv")
@login_required
def api_sleep_hrv():
    """Get HRV trend analysis"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import analyze_hrv_trends
        return jsonify(analyze_hrv_trends())
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/sleep/stages")
@login_required
def api_sleep_stages():
    """Get sleep stage analysis"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import analyze_sleep_stages
        return jsonify(analyze_sleep_stages())
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/sleep/circadian")
@login_required
def api_sleep_circadian():
    """Get circadian rhythm analysis"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import analyze_circadian_rhythm
        return jsonify(analyze_circadian_rhythm())
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/sleep/readiness")
@login_required
def api_sleep_readiness():
    """Get readiness-adjusted recommendations"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import get_readiness_recommendations
        return jsonify(get_readiness_recommendations())
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/sleep/sync", methods=["POST"])
@login_required
def api_sleep_sync():
    """Trigger Oura sync"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import sync_oura_data
        return jsonify(sync_oura_data())
    except Exception as e:
        return jsonify({"error": str(e)})


# ============================================================================
# Calendar API
# ============================================================================

@app.route("/api/calendar/today")
@login_required
def api_calendar_today():
    """Get today's calendar events"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from calendar_sync import get_todays_schedule
        events = get_todays_schedule()
        for e in events:
            if e.get('start_time'):
                try:
                    dt = datetime.fromisoformat(e['start_time'].replace('Z', '+00:00'))
                    e['start'] = dt.strftime('%-I:%M %p').lstrip('0')
                except:
                    e['start'] = e.get('start_time', '')[:5]
        return jsonify({"events": events})
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/calendar/sync", methods=["POST"])
@login_required
def api_calendar_sync():
    """Sync Google Calendar"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from calendar_sync import sync_calendar
        return jsonify(sync_calendar())
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/sleep/narrative")
@login_required
def api_sleep_narrative():
    """Get AI-generated sleep narrative - what the data MEANS"""
    try:
        sys.path.insert(0, '/home/pi/lifetrack')
        from sleep_intelligence import generate_sleep_report, get_readiness_recommendations

        report = generate_sleep_report()
        readiness = get_readiness_recommendations()

        narrative = []

        status = report['summary']['overall_status']
        if status == 'excellent':
            narrative.append("Your sleep is firing on all cylinders.")
        elif status == 'good':
            narrative.append("Sleep is solid overall.")
        elif status == 'needs_attention':
            narrative.append("Your sleep needs some attention.")
        else:
            narrative.append("Your sleep is struggling right now.")

        debt = report['sleep_debt']
        if debt['current_debt_hours'] > 5:
            narrative.append(f"You're carrying {debt['current_debt_hours']:.1f} hours of sleep debt - that's like missing almost a full night. Your body is running on fumes. {debt['recovery_recommendation']['message']}")
        elif debt['current_debt_hours'] > 2:
            narrative.append(f"You've got {debt['current_debt_hours']:.1f} hours of sleep debt building up. Not critical, but worth addressing before it compounds.")
        elif debt['current_debt_hours'] < 0:
            narrative.append("You're actually ahead on sleep - nice work banking some extra rest.")

        hrv = report.get('hrv_analysis', {})
        if hrv.get('trend') == 'declining':
            narrative.append(f"Your HRV has been declining ({hrv.get('trend_pct', 0):.0f}% down). This often signals your body is fighting something off, or you're accumulating stress. Watch for early illness signs.")
        elif hrv.get('trend') == 'rising':
            narrative.append(f"HRV trending up - your nervous system is recovering well.")
        if hrv.get('alert'):
            narrative.append(hrv['alert'])

        if readiness.get('readiness_score', 50) < 55:
            narrative.append(f"Today's readiness is only {readiness['readiness_score']} - {readiness['recommendations']['work']}")
        elif readiness.get('readiness_score', 50) >= 85:
            narrative.append(f"Readiness is {readiness['readiness_score']} - you're primed for a big day.")

        if readiness.get('limiting_factors'):
            factors = [f"{f['factor']} ({f['score']})" for f in readiness['limiting_factors']]
            narrative.append(f"What's holding you back: {', '.join(factors)}")

        stages = report.get('stages', {})
        if stages.get('deep_sleep', {}).get('status') == 'low':
            narrative.append(f"Deep sleep is low ({stages['deep_sleep']['avg_hours']:.1f}hrs vs {stages['deep_sleep']['target_hours']}hr target). This affects physical recovery and immune function.")
        if stages.get('rem_sleep', {}).get('status') == 'low':
            narrative.append(f"REM is below target - this impacts memory consolidation and emotional regulation.")

        circadian = report.get('circadian', {})
        if circadian.get('consistency_score', 100) < 60:
            narrative.append(f"Your sleep timing is inconsistent (bedtime varies by ~{circadian.get('bedtime_variance_mins', 0):.0f} mins). Consistent timing dramatically improves sleep quality.")

        narrative.append(f"Priority: {report['summary']['top_recommendation']}")

        return jsonify({
            "narrative": " ".join(narrative),
            "paragraphs": narrative,
            "status": status,
            "score": report['summary']['status_score'],
            "raw_report": report
        })
    except Exception as e:
        return jsonify({"error": str(e), "trace": traceback.format_exc()})


# ============================================================================
# Oura API
# ============================================================================

@app.route("/api/oura/status")
@login_required
def api_oura_status():
    """Get Oura ring sleep and readiness data"""
    try:
        token_path = "/home/pi/.oura_token"
        try:
            with open(token_path, 'r') as f:
                token = f.read().strip()
        except:
            return jsonify({"error": "No Oura token configured"})

        today = datetime.now().strftime("%Y-%m-%d")
        week_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

        headers = {"Authorization": f"Bearer {token}"}

        sleep_url = f"https://api.ouraring.com/v2/usercollection/daily_sleep?start_date={week_ago}&end_date={today}"
        req = urllib.request.Request(sleep_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            sleep_data = json.loads(resp.read().decode())

        readiness_url = f"https://api.ouraring.com/v2/usercollection/daily_readiness?start_date={week_ago}&end_date={today}"
        req = urllib.request.Request(readiness_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            readiness_data = json.loads(resp.read().decode())

        latest_sleep = sleep_data.get("data", [])[-1] if sleep_data.get("data") else None
        latest_readiness = readiness_data.get("data", [])[-1] if readiness_data.get("data") else None

        sleep_scores = [s.get("score", 0) for s in sleep_data.get("data", [])]
        readiness_scores = [r.get("score", 0) for r in readiness_data.get("data", [])]
        avg_sleep = round(sum(sleep_scores) / len(sleep_scores)) if sleep_scores else 0
        avg_readiness = round(sum(readiness_scores) / len(readiness_scores)) if readiness_scores else 0

        # Format duration for display
        duration = None
        if latest_sleep:
            # Get from oura_sleep_cache for accurate duration
            try:
                conn = get_lifetrack_db()
                cursor = conn.cursor()
                cursor.execute("SELECT duration_minutes FROM oura_sleep_cache ORDER BY date DESC LIMIT 1")
                row = cursor.fetchone()
                conn.close()
                if row and row['duration_minutes']:
                    hours = row['duration_minutes'] // 60
                    mins = row['duration_minutes'] % 60
                    duration = f"{hours}h {mins}m"
            except:
                pass

        return jsonify({
            "sleep_score": latest_sleep.get("score") if latest_sleep else None,
            "sleep_day": latest_sleep.get("day") if latest_sleep else None,
            "sleep_contributors": latest_sleep.get("contributors") if latest_sleep else {},
            "readiness_score": latest_readiness.get("score") if latest_readiness else None,
            "readiness_day": latest_readiness.get("day") if latest_readiness else None,
            "readiness_contributors": latest_readiness.get("contributors") if latest_readiness else {},
            "avg_sleep_7d": avg_sleep,
            "avg_readiness_7d": avg_readiness,
            "days_tracked": len(sleep_scores),
            "duration": duration
        })
    except Exception as e:
        return jsonify({"error": str(e)})


@app.route("/api/oura/sync", methods=["POST"])
@login_required
def api_oura_sync():
    """Sync detailed Oura sleep data to local cache"""
    try:
        token_path = "/home/pi/.oura_token"
        try:
            with open(token_path, 'r') as f:
                token = f.read().strip()
        except:
            return jsonify({"error": "No Oura token configured"})

        today = datetime.now().strftime("%Y-%m-%d")
        week_ago = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")

        headers = {"Authorization": f"Bearer {token}"}

        sleep_url = f"https://api.ouraring.com/v2/usercollection/sleep?start_date={week_ago}&end_date={today}"
        req = urllib.request.Request(sleep_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            sleep_data = json.loads(resp.read().decode())

        scores_url = f"https://api.ouraring.com/v2/usercollection/daily_sleep?start_date={week_ago}&end_date={today}"
        req = urllib.request.Request(scores_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            scores_data = json.loads(resp.read().decode())

        scores_by_day = {s.get("day"): s.get("score") for s in scores_data.get("data", [])}

        readiness_url = f"https://api.ouraring.com/v2/usercollection/daily_readiness?start_date={week_ago}&end_date={today}"
        req = urllib.request.Request(readiness_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            readiness_data = json.loads(resp.read().decode())
        readiness_by_day = {r.get("day"): r.get("score") for r in readiness_data.get("data", [])}

        conn = get_lifetrack_db()
        cursor = conn.cursor()
        synced = 0

        for period in sleep_data.get("data", []):
            day = period.get("day")
            bedtime_start = period.get("bedtime_start")
            bedtime_end = period.get("bedtime_end")
            duration_sec = period.get("total_sleep_duration", 0)
            duration_min = duration_sec // 60 if duration_sec else 0

            cursor.execute("""
                INSERT OR REPLACE INTO oura_sleep_cache
                (date, bedtime_start, bedtime_end, duration_minutes, sleep_score, readiness_score, raw_json, synced_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """, (
                day,
                bedtime_start,
                bedtime_end,
                duration_min,
                scores_by_day.get(day),
                readiness_by_day.get(day),
                json.dumps(period)
            ))
            synced += 1

        conn.commit()
        conn.close()

        return jsonify({"success": True, "synced": synced})
    except Exception as e:
        return jsonify({"error": str(e)})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
