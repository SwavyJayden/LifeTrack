// LifeTrack - Main Application JavaScript

function toast(m) {
    var t = document.getElementById('toast');
    t.textContent = m;
    t.classList.add('show');
    setTimeout(function() { t.classList.remove('show'); }, 3000);
}

function api(u, o) {
    o = o || {};
    o.credentials = 'include';
    return fetch(u, o);
}

function formatDuration(mins) {
    if (!mins || mins < 1) return '< 1m';
    if (mins < 60) return mins + 'm';
    var h = Math.floor(mins / 60);
    var m = mins % 60;
    return m > 0 ? h + 'h ' + m + 'm' : h + 'h';
}

var map = null;
var currentMarker = null;
var currentDate = new Date();
var placeMarkers = [];
var currentViewDate = new Date();

window.onload = function() {
    initMap();
    loadAll();
    setInterval(loadAll, 60000);
};

async function loadAll() {
    loadLifeTrack();
    loadDailyView();
    loadGoals();
    loadInsight();
    loadMapData();
    updateStats();
}

// Load current status and next event
async function loadLifeTrack() {
    try {
        var r = await api('/api/lifetrack/status');
        var d = await r.json();
        if (d.error) return;

        document.getElementById('lt-location').textContent = d.current_place || 'Unknown';
        document.getElementById('lt-duration').textContent = d.duration || '--';
        document.getElementById('lt-motion').textContent = d.motion_state || '--';

        // Try to get next event
        var calRes = await api('/api/calendar/today');
        var calData = await calRes.json();
        var nextEl = document.getElementById('lt-next-event');
        var nextText = document.getElementById('lt-next-event-text');

        if (calData.events && calData.events.length > 0) {
            var now = new Date();
            var upcoming = calData.events.find(function(e) {
                if (e.all_day) return false;
                var parts = e.start.split(':');
                var eventTime = new Date();
                eventTime.setHours(parseInt(parts[0]), parseInt(parts[1]), 0);
                return eventTime > now;
            });
            if (upcoming) {
                nextEl.style.display = 'block';
                nextText.textContent = upcoming.start + ' ' + upcoming.title;
            } else {
                nextEl.style.display = 'none';
            }
        } else {
            nextEl.style.display = 'none';
        }
    } catch (e) { console.log('Status error', e); }
}

// Load insight/recommendation
async function loadInsight() {
    try {
        var r = await api('/api/lifetrack/recommendations');
        var d = await r.json();

        if (d.recommendations && d.recommendations.length > 0) {
            document.getElementById('insight-title').textContent = 'Recommendation';
            document.getElementById('insight-text').textContent = d.recommendations[0];
        } else {
            document.getElementById('insight-title').textContent = 'All good!';
            document.getElementById('insight-text').textContent = 'No recommendations right now.';
        }
    } catch (e) {
        document.getElementById('insight-title').textContent = 'Tip';
        document.getElementById('insight-text').textContent = 'Check back later for personalized insights.';
    }
}

// Sync all data
async function syncAll() {
    toast('Syncing...');
    try {
        await api('/api/oura/sync', { method: 'POST' });
        await api('/api/calendar/sync', { method: 'POST' });
        toast('Synced!');
        loadAll();
    } catch (e) { toast('Sync error'); }
}

function initMap() {
    map = L.map('map', {
        zoomControl: true,
        attributionControl: false
    }).setView([32.7767, -96.7970], 11); // Dallas default

    L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png', {
        maxZoom: 19
    }).addTo(map);
}

async function loadMapData() {
    try {
        var r = await api('/api/lifetrack/mapdata');
        var d = await r.json();

        // Clear old markers
        if (currentMarker) map.removeLayer(currentMarker);
        placeMarkers.forEach(function(m) { map.removeLayer(m); });
        placeMarkers = [];

        // Add place markers
        if (d.places) {
            d.places.forEach(function(p) {
                var icon = L.divIcon({
                    className: p.name === 'Home' ? 'home-marker' : 'place-marker',
                    iconSize: p.name === 'Home' ? [12, 12] : [10, 10]
                });
                var m = L.marker([p.lat, p.lon], {icon: icon}).addTo(map);
                m.bindPopup('<b>' + p.name + '</b><br>' + (p.category || ''));
                placeMarkers.push(m);
            });
        }

        // Add current location marker
        if (d.current && d.current.lat) {
            var curIcon = L.divIcon({
                className: 'current-marker',
                iconSize: [16, 16]
            });
            currentMarker = L.marker([d.current.lat, d.current.lon], {icon: curIcon}).addTo(map);
            currentMarker.bindPopup('<b>Current Location</b><br>' + (d.current.place || 'Unknown'));
            map.setView([d.current.lat, d.current.lon], 13);
        }
    } catch (e) { console.log('Map error', e); }
}

function getDateStr(date) {
    return date.toISOString().split('T')[0];
}

function formatDateLabel(date) {
    var today = new Date();
    var todayStr = getDateStr(today);
    var dateStr = getDateStr(date);
    if (dateStr === todayStr) return 'Today';
    var yesterday = new Date(today);
    yesterday.setDate(yesterday.getDate() - 1);
    if (dateStr === getDateStr(yesterday)) return 'Yesterday';
    return date.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

function changeDate(delta) {
    currentViewDate.setDate(currentViewDate.getDate() + delta);
    document.getElementById('current-date').textContent = formatDateLabel(currentViewDate);
    loadDailyView();
}

async function loadDailyView() {
    try {
        var dateStr = getDateStr(currentViewDate);
        var r = await api('/api/lifetrack/daily-view/' + dateStr);
        var d = await r.json();
        var bar = document.getElementById('timeline-bar');
        var summary = document.getElementById('timeline-summary');

        if (d.error || !d.blocks || d.blocks.length === 0) {
            bar.innerHTML = '<div style="padding:16px;color:var(--text-muted);font-size:0.85rem">No data for this day</div>';
            summary.innerHTML = '';
            return;
        }

        // Render timeline bar
        var totalMinutes = 1440;
        var barHtml = '';
        d.blocks.forEach(function(block) {
            var widthPct = Math.max(0.5, (block.duration_minutes / totalMinutes * 100));
            var label = block.duration_minutes >= 60 ? formatDuration(block.duration_minutes) : '';
            barHtml += '<div class="block ' + block.category + '" style="flex:' + widthPct.toFixed(2) + '" title="' + (block.label || block.category) + ' (' + formatDuration(block.duration_minutes) + ')">' + label + '</div>';
        });
        bar.innerHTML = barHtml;

        // Render summary
        var colors = {sleep:'#6366f1', work:'#f59e0b', home:'#22c55e', commute:'#8b5cf6', errands:'#ec4899', gap:'#334155', other:'#64748b'};
        var summaryHtml = '';
        ['sleep', 'work', 'home', 'commute', 'gap'].forEach(function(cat) {
            var mins = d.summary[cat] || 0;
            if (mins > 0) {
                summaryHtml += '<div class="timeline-summary-item"><div class="timeline-summary-dot" style="background:' + colors[cat] + '"></div>' + cat + ': ' + formatDuration(mins) + '</div>';
            }
        });
        summaryHtml += '<div class="timeline-summary-item" style="margin-left:auto;color:var(--text-muted)">' + d.coverage_pct + '% tracked</div>';
        summary.innerHTML = summaryHtml;
    } catch (e) { console.log('Daily view error', e); }
}

async function loadGoals() {
    try {
        var r = await api('/api/lifetrack/goals');
        var d = await r.json();
        var el = document.getElementById('goals-list');

        if (d.error || !d.goals) {
            el.innerHTML = '<div style="color:var(--text-muted);font-size:0.85rem">' + (d.error || 'No goals') + '</div>';
            return;
        }

        var html = '';
        d.goals.forEach(function(g) {
            var pct = Math.min(100, Math.round(g.current / g.target * 100));
            var status = g.comparison === 'lte' ? (pct > 100 ? 'exceeded' : 'on-track') : (pct >= 70 ? 'on-track' : 'behind');
            var currentH = Math.round(g.current / 60);
            var targetH = Math.round(g.target / 60);
            var icon = status === 'on-track' ? '&#10003;' : (status === 'exceeded' ? '&#9888;' : '');
            html += '<div class="goal-item"><span class="goal-label">' + g.label + '</span>';
            html += '<div class="goal-bar"><div class="goal-fill ' + status + '" style="width:' + pct + '%"></div></div>';
            html += '<span class="goal-value">' + currentH + 'h / ' + targetH + 'h ' + icon + '</span></div>';
        });
        el.innerHTML = html;
    } catch (e) { console.log('Goals error', e); }
}

// Update daily stats from daily view data
async function updateStats() {
    try {
        // Get life score
        var r = await api('/api/lifetrack/comprehensive');
        var d = await r.json();
        if (d.life_score) {
            document.getElementById('stat-score').textContent = Math.round(d.life_score.total_score);
        }

        // Get sleep from Oura
        var sleepRes = await api('/api/oura/status');
        var sleepData = await sleepRes.json();
        if (sleepData.duration) {
            document.getElementById('stat-sleep').textContent = sleepData.duration;
        }

        // Update work/home from daily summary
        var dateStr = getDateStr(new Date());
        var dayRes = await api('/api/lifetrack/daily-view/' + dateStr);
        var dayData = await dayRes.json();
        if (dayData.summary) {
            var workMins = dayData.summary.work || 0;
            var homeMins = dayData.summary.home || 0;
            document.getElementById('stat-work').textContent = formatDuration(workMins);
            document.getElementById('stat-home').textContent = formatDuration(homeMins);
        }
    } catch (e) { console.log('Stats error', e); }
}

// Modal functions (for future use)
var Modal = {
    open: function(title, value, callback) {
        document.getElementById('modal-title').textContent = title;
        document.getElementById('modal-input').value = value || '';
        document.getElementById('modal-overlay').classList.add('active');
        this.callback = callback;
    },
    close: function() {
        document.getElementById('modal-overlay').classList.remove('active');
    },
    save: function() {
        var value = document.getElementById('modal-input').value;
        if (this.callback) this.callback(value);
        this.close();
    }
};
