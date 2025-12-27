#!/usr/bin/env python3
"""
Sleep Intelligence Module for LifeTrack
Provides sleep analysis, debt calculations, and Oura ring integration
"""
import sqlite3
import json
import urllib.request
from datetime import datetime, timedelta

LIFETRACK_DB = "/home/pi/lifetrack/lifetrack.db"
OURA_TOKEN_PATH = "/home/pi/.oura_token"

def get_db():
    conn = sqlite3.connect(LIFETRACK_DB)
    conn.row_factory = sqlite3.Row
    return conn


def get_oura_token():
    try:
        with open(OURA_TOKEN_PATH, 'r') as f:
            return f.read().strip()
    except:
        return None


def sync_oura_data():
    """Sync Oura data to local cache"""
    token = get_oura_token()
    if not token:
        return {"error": "No Oura token configured"}

    try:
        today = datetime.now().strftime("%Y-%m-%d")
        two_weeks_ago = (datetime.now() - timedelta(days=14)).strftime("%Y-%m-%d")

        headers = {"Authorization": f"Bearer {token}"}

        # Get detailed sleep data
        sleep_url = f"https://api.ouraring.com/v2/usercollection/sleep?start_date={two_weeks_ago}&end_date={today}"
        req = urllib.request.Request(sleep_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            sleep_data = json.loads(resp.read().decode())

        # Get daily sleep scores
        scores_url = f"https://api.ouraring.com/v2/usercollection/daily_sleep?start_date={two_weeks_ago}&end_date={today}"
        req = urllib.request.Request(scores_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            scores_data = json.loads(resp.read().decode())
        scores_by_day = {s.get("day"): s.get("score") for s in scores_data.get("data", [])}

        # Get readiness scores
        readiness_url = f"https://api.ouraring.com/v2/usercollection/daily_readiness?start_date={two_weeks_ago}&end_date={today}"
        req = urllib.request.Request(readiness_url, headers=headers)
        with urllib.request.urlopen(req, timeout=15) as resp:
            readiness_data = json.loads(resp.read().decode())
        readiness_by_day = {r.get("day"): r.get("score") for r in readiness_data.get("data", [])}

        conn = get_db()
        cursor = conn.cursor()
        synced = 0

        for period in sleep_data.get("data", []):
            if period.get("type") != "long_sleep":
                continue

            day = period.get("day")
            cursor.execute("""
                INSERT OR REPLACE INTO oura_sleep_cache
                (date, bedtime_start, bedtime_end, duration_minutes, sleep_score, readiness_score,
                 deep_sleep_minutes, rem_sleep_minutes, light_sleep_minutes, awake_minutes,
                 hr_average, hr_lowest, hrv_average, raw_json, synced_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
            """, (
                day,
                period.get("bedtime_start"),
                period.get("bedtime_end"),
                (period.get("total_sleep_duration", 0) or 0) // 60,
                scores_by_day.get(day),
                readiness_by_day.get(day),
                (period.get("deep_sleep_duration", 0) or 0) // 60,
                (period.get("rem_sleep_duration", 0) or 0) // 60,
                (period.get("light_sleep_duration", 0) or 0) // 60,
                (period.get("awake_time", 0) or 0) // 60,
                period.get("average_heart_rate"),
                period.get("lowest_heart_rate"),
                period.get("average_hrv"),
                json.dumps(period)
            ))
            synced += 1

        conn.commit()
        conn.close()

        return {"success": True, "synced": synced}
    except Exception as e:
        return {"error": str(e)}


def calculate_sleep_debt(days=7):
    """Calculate sleep debt over the specified period"""
    conn = get_db()
    cursor = conn.cursor()

    target_hours = 8.0  # Recommended sleep target

    cursor.execute("""
        SELECT date, duration_minutes
        FROM oura_sleep_cache
        WHERE date >= date('now', ?)
        ORDER BY date DESC
    """, (f"-{days} days",))

    rows = cursor.fetchall()
    conn.close()

    if not rows:
        return {
            "current_debt_hours": 0,
            "avg_sleep_hours": 0,
            "days_analyzed": 0,
            "target_hours": target_hours,
            "recovery_recommendation": {"message": "No sleep data available"}
        }

    total_sleep_mins = sum(r['duration_minutes'] or 0 for r in rows)
    days_tracked = len(rows)
    avg_sleep_hours = (total_sleep_mins / days_tracked) / 60 if days_tracked > 0 else 0

    target_mins = target_hours * 60 * days_tracked
    debt_mins = target_mins - total_sleep_mins
    debt_hours = max(0, debt_mins / 60)

    if debt_hours > 5:
        recommendation = "Consider prioritizing sleep this week. Aim for 9+ hours for a few nights."
    elif debt_hours > 2:
        recommendation = "Try getting an extra 30-60 mins of sleep tonight."
    elif debt_hours > 0:
        recommendation = "Minor debt - an earlier bedtime tonight should help."
    else:
        recommendation = "You're well-rested. Maintain your current schedule."

    return {
        "current_debt_hours": round(debt_hours, 1),
        "avg_sleep_hours": round(avg_sleep_hours, 1),
        "days_analyzed": days_tracked,
        "target_hours": target_hours,
        "recovery_recommendation": {"message": recommendation}
    }


def generate_sleep_report():
    """Generate comprehensive sleep report"""
    debt = calculate_sleep_debt(days=7)
    stages = analyze_sleep_stages()
    hrv = analyze_hrv_trends()
    circadian = analyze_circadian_rhythm()

    # Calculate overall score
    overall = 70
    if debt['current_debt_hours'] < 2:
        overall += 10
    elif debt['current_debt_hours'] > 5:
        overall -= 15

    if stages.get('deep_sleep', {}).get('status') == 'good':
        overall += 10
    elif stages.get('deep_sleep', {}).get('status') == 'low':
        overall -= 10

    if hrv.get('trend') == 'improving':
        overall += 5
    elif hrv.get('trend') == 'declining':
        overall -= 5

    overall = max(0, min(100, overall))

    return {
        "overall_score": overall,
        "sleep_debt": debt,
        "sleep_stages": stages,
        "hrv_analysis": hrv,
        "circadian": circadian
    }


def analyze_sleep_stages():
    """Analyze sleep stage distribution"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT AVG(deep_sleep_minutes) as avg_deep,
               AVG(rem_sleep_minutes) as avg_rem,
               AVG(light_sleep_minutes) as avg_light,
               AVG(duration_minutes) as avg_total
        FROM oura_sleep_cache
        WHERE date >= date('now', '-7 days')
    """)

    row = cursor.fetchone()
    conn.close()

    if not row or not row['avg_total']:
        return {}

    avg_deep = (row['avg_deep'] or 0) / 60
    avg_rem = (row['avg_rem'] or 0) / 60
    avg_light = (row['avg_light'] or 0) / 60

    deep_target = 1.5
    rem_target = 1.75

    return {
        'deep_sleep': {
            'avg_hours': round(avg_deep, 1),
            'target_hours': deep_target,
            'status': 'good' if avg_deep >= deep_target else 'low'
        },
        'rem_sleep': {
            'avg_hours': round(avg_rem, 1),
            'target_hours': rem_target,
            'status': 'good' if avg_rem >= rem_target else 'low'
        },
        'light_sleep': {
            'avg_hours': round(avg_light, 1)
        }
    }


def analyze_hrv_trends():
    """Analyze HRV trends over time"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT date, hrv_average
        FROM oura_sleep_cache
        WHERE hrv_average IS NOT NULL AND date >= date('now', '-14 days')
        ORDER BY date DESC
    """)

    rows = cursor.fetchall()
    conn.close()

    if len(rows) < 2:
        return {"trend": "unknown", "data": []}

    recent = [r['hrv_average'] for r in rows[:3] if r['hrv_average']]
    older = [r['hrv_average'] for r in rows[4:7] if r['hrv_average']]

    avg_recent = sum(recent) / len(recent) if recent else 0
    avg_older = sum(older) / len(older) if older else 0

    if avg_recent > avg_older * 1.05:
        trend = 'improving'
    elif avg_recent < avg_older * 0.95:
        trend = 'declining'
    else:
        trend = 'stable'

    return {
        "trend": trend,
        "avg_hrv": round(avg_recent, 1) if recent else 0,
        "baseline": round(avg_older, 1) if older else 0
    }


def analyze_circadian_rhythm():
    """Analyze bedtime consistency"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT bedtime_start
        FROM oura_sleep_cache
        WHERE bedtime_start IS NOT NULL AND date >= date('now', '-7 days')
        ORDER BY date DESC
    """)

    rows = cursor.fetchall()
    conn.close()

    if len(rows) < 3:
        return {"consistency": "unknown"}

    bedtimes = []
    for r in rows:
        try:
            bt = datetime.fromisoformat(r['bedtime_start'].replace('Z', '+00:00'))
            mins_from_midnight = bt.hour * 60 + bt.minute
            if bt.hour < 12:
                mins_from_midnight += 24 * 60
            bedtimes.append(mins_from_midnight)
        except:
            pass

    if not bedtimes:
        return {"consistency": "unknown"}

    avg_bedtime = sum(bedtimes) / len(bedtimes)
    variance = sum((b - avg_bedtime) ** 2 for b in bedtimes) / len(bedtimes)
    std_dev = variance ** 0.5

    if std_dev < 30:
        consistency = "excellent"
    elif std_dev < 60:
        consistency = "good"
    else:
        consistency = "inconsistent"

    avg_hour = int(avg_bedtime // 60) % 24
    avg_min = int(avg_bedtime % 60)

    return {
        "consistency": consistency,
        "avg_bedtime": f"{avg_hour:02d}:{avg_min:02d}",
        "bedtime_variance_mins": round(std_dev, 1)
    }


def get_readiness_recommendations():
    """Get readiness-based recommendations"""
    conn = get_db()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT readiness_score, sleep_score, hrv_average
        FROM oura_sleep_cache
        ORDER BY date DESC LIMIT 1
    """)

    row = cursor.fetchone()
    conn.close()

    if not row:
        return {"status": "unknown", "recommendations": []}

    readiness = row['readiness_score'] or 70
    sleep_score = row['sleep_score'] or 70
    hrv = row['hrv_average'] or 0

    recommendations = []

    if readiness < 60:
        recommendations.append("Take it easy today - your body is recovering.")
    elif readiness >= 85:
        recommendations.append("Great readiness! Good day for challenging activities.")

    if sleep_score < 70:
        recommendations.append("Sleep quality was low - prioritize rest tonight.")

    if hrv and hrv < 30:
        recommendations.append("HRV is below baseline - avoid high stress if possible.")

    if not recommendations:
        recommendations.append("Balanced readiness - normal activities are fine.")

    return {
        "readiness_score": readiness,
        "sleep_score": sleep_score,
        "hrv": round(hrv, 1) if hrv else None,
        "status": "low" if readiness < 60 else "high" if readiness >= 85 else "moderate",
        "recommendations": recommendations
    }
