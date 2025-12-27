#!/usr/bin/env python3
"""
LifeTrack - Standalone Flask Application
Personal life tracking and intelligence system
"""
from flask import Flask, render_template, render_template_string, jsonify, request, session, redirect, url_for
from functools import wraps
import subprocess
import json
import re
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

# Track running AI processes for cancellation
ai_processes = {}

# Debug directories
DEBUG_LOG_DIR = "/var/log/kernel_debug"
CRASH_DUMP_DIR = "/var/log/crash_dumps"

# KDNET Log buffer
_kdnet_log = []

# MAC vendor database cache
_mac_db_cache = None

LIFETRACK_DB = "/home/pi/lifetrack/lifetrack.db"


# ===============================
# Router HTML Templates
# ===============================
ROUTER_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Router Dashboard</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-base: #05060a;
            --bg-surface: #0a0c12;
            --bg-elevated: #10131a;
            --bg-hover: #181c26;
            --accent-primary: #6366f1;
            --accent-secondary: #8b5cf6;
            --accent-success: #22c55e;
            --accent-warning: #f59e0b;
            --accent-danger: #ef4444;
            --accent-info: #3b82f6;
            --text-primary: #f1f5f9;
            --text-secondary: #94a3b8;
            --text-tertiary: #64748b;
            --text-muted: #475569;
            --border-subtle: rgba(255,255,255,0.04);
            --border-default: rgba(255,255,255,0.08);
            --glow-primary: rgba(99,102,241,0.4);
            --glow-success: rgba(34,197,94,0.4);
            --radius-sm: 8px;
            --radius-md: 12px;
            --radius-lg: 16px;
        }
        *{margin:0;padding:0;box-sizing:border-box}
        body{font-family:'Inter',system-ui,-apple-system,sans-serif;background:var(--bg-base);color:var(--text-primary);min-height:100vh;line-height:1.5}
        .container{max-width:900px;margin:0 auto;padding:24px 20px}
        header{display:flex;justify-content:space-between;align-items:center;margin-bottom:32px}
        .logo{display:flex;align-items:center;gap:12px}
        .logo-icon{width:42px;height:42px;background:linear-gradient(135deg,var(--accent-info),var(--accent-primary));border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:20px}
        .logo h1{font-size:1.35rem;font-weight:700;background:linear-gradient(135deg,var(--text-primary),var(--text-secondary));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
        .header-actions{display:flex;gap:10px}
        .nav-btn{padding:8px 16px;background:var(--bg-surface);border:1px solid var(--border-default);border-radius:var(--radius-sm);color:var(--text-secondary);font-size:0.85rem;cursor:pointer;transition:all 0.15s;text-decoration:none}
        .nav-btn:hover{background:var(--bg-hover);color:var(--text-primary);border-color:var(--accent-primary)}
        .logout-btn{padding:8px 16px;background:var(--bg-surface);border:1px solid var(--border-default);border-radius:var(--radius-sm);color:var(--text-secondary);font-size:0.85rem;cursor:pointer;transition:all 0.15s}
        .logout-btn:hover{background:var(--bg-hover);color:var(--text-primary)}

        .stats-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:24px}
        .stat-card{background:var(--bg-surface);border:1px solid var(--border-subtle);border-radius:var(--radius-md);padding:20px;text-align:center}
        .stat-value{font-size:1.8rem;font-weight:700;color:var(--text-primary)}
        .stat-label{font-size:0.8rem;color:var(--text-tertiary);margin-top:4px}
        .stat-value.good{color:var(--accent-success)}
        .stat-value.warn{color:var(--accent-warning)}
        .stat-value.bad{color:var(--accent-danger)}

        .card{background:var(--bg-surface);border:1px solid var(--border-subtle);border-radius:var(--radius-lg);margin-bottom:20px;overflow:hidden}
        .card-header{display:flex;justify-content:space-between;align-items:center;padding:16px 20px;border-bottom:1px solid var(--border-subtle)}
        .card-title{font-size:0.95rem;font-weight:600;display:flex;align-items:center;gap:10px}
        .card-icon{font-size:1.1rem}
        .card-body{padding:20px}

        .btn{padding:8px 16px;background:var(--accent-primary);color:#fff;border:none;border-radius:var(--radius-sm);font-size:0.85rem;font-weight:500;cursor:pointer;transition:all 0.15s}
        .btn:hover{filter:brightness(1.1)}
        .btn.sm{padding:6px 12px;font-size:0.8rem}
        .btn.danger{background:var(--accent-danger)}
        .btn.success{background:var(--accent-success)}
        .btn.secondary{background:var(--bg-elevated);border:1px solid var(--border-default)}

        .vpn-status{display:flex;align-items:center;gap:16px;padding:16px;background:var(--bg-base);border-radius:var(--radius-md);margin-bottom:16px}
        .vpn-indicator{width:12px;height:12px;border-radius:50%;background:var(--accent-danger)}
        .vpn-indicator.connected{background:var(--accent-success);box-shadow:0 0 12px var(--glow-success)}
        .vpn-info{flex:1}
        .vpn-label{font-size:0.8rem;color:var(--text-tertiary)}
        .vpn-value{font-size:1rem;font-weight:600}
        .vpn-actions{display:flex;gap:8px}

        .pihole-stats{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}
        .pihole-stat{text-align:center;padding:16px;background:var(--bg-base);border-radius:var(--radius-md)}
        .pihole-value{font-size:1.5rem;font-weight:700}
        .pihole-label{font-size:0.75rem;color:var(--text-tertiary);margin-top:4px}

        .device-list{max-height:400px;overflow-y:auto}
        .device-item{display:flex;align-items:center;gap:14px;padding:14px 16px;border-bottom:1px solid var(--border-subtle);transition:background 0.15s}
        .device-item:last-child{border-bottom:none}
        .device-item:hover{background:var(--bg-hover)}
        .device-icon{width:40px;height:40px;background:var(--bg-base);border-radius:10px;display:flex;align-items:center;justify-content:center;font-size:18px}
        .device-info{flex:1;min-width:0}
        .device-name{font-size:0.9rem;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .device-meta{font-size:0.75rem;color:var(--text-tertiary)}
        .device-ip{font-size:0.85rem;color:var(--text-secondary);font-family:monospace}
        .device-status{width:8px;height:8px;border-radius:50%;background:var(--accent-success)}

        .toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:var(--bg-elevated);border:1px solid var(--border-default);padding:12px 24px;border-radius:var(--radius-md);display:none;z-index:1000;font-size:0.9rem}
        .toast.show{display:block;animation:toast-in 0.25s ease}
        @keyframes toast-in{from{opacity:0;transform:translateX(-50%) translateY(16px)}to{opacity:1;transform:translateX(-50%) translateY(0)}}

        @media(max-width:700px){
            .stats-grid{grid-template-columns:repeat(2,1fr)}
            .pihole-stats{grid-template-columns:1fr}
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="logo">
                <div class="logo-icon">🌐</div>
                <h1>Router</h1>
            </div>
            <div class="header-actions">
                <a href="/" class="nav-btn">📍 LifeTrack</a>
                <a href="/kdnet" class="nav-btn">🐛 KDNET</a>
                <button class="logout-btn" onclick="location.href='/logout'">Sign out</button>
            </div>
        </header>

        <!-- System Stats -->
        <div class="stats-grid" id="system-stats">
            <div class="stat-card">
                <div class="stat-value" id="cpu-val">--</div>
                <div class="stat-label">CPU Usage</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="mem-val">--</div>
                <div class="stat-label">Memory</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="temp-val">--</div>
                <div class="stat-label">Temperature</div>
            </div>
            <div class="stat-card">
                <div class="stat-value" id="uptime-val">--</div>
                <div class="stat-label">Uptime</div>
            </div>
        </div>

        <!-- VPN Status -->
        <div class="card">
            <div class="card-header">
                <span class="card-title"><span class="card-icon">🔐</span> VPN Status</span>
            </div>
            <div class="card-body">
                <div class="vpn-status" id="vpn-container">
                    <div class="vpn-indicator" id="vpn-indicator"></div>
                    <div class="vpn-info">
                        <div class="vpn-label">NordVPN WireGuard</div>
                        <div class="vpn-value" id="vpn-status">Checking...</div>
                    </div>
                    <div class="vpn-actions">
                        <button class="btn success sm" onclick="vpnAction('up')">Connect</button>
                        <button class="btn danger sm" onclick="vpnAction('down')">Disconnect</button>
                    </div>
                </div>
                <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-top:12px">
                    <div style="text-align:center;padding:12px;background:var(--bg-base);border-radius:8px">
                        <div style="font-size:0.75rem;color:var(--text-tertiary)">Endpoint</div>
                        <div style="font-size:0.85rem;font-family:monospace" id="vpn-endpoint">--</div>
                    </div>
                    <div style="text-align:center;padding:12px;background:var(--bg-base);border-radius:8px">
                        <div style="font-size:0.75rem;color:var(--text-tertiary)">Transfer ↑</div>
                        <div style="font-size:0.85rem" id="vpn-tx">--</div>
                    </div>
                    <div style="text-align:center;padding:12px;background:var(--bg-base);border-radius:8px">
                        <div style="font-size:0.75rem;color:var(--text-tertiary)">Transfer ↓</div>
                        <div style="font-size:0.85rem" id="vpn-rx">--</div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Pi-hole Stats -->
        <div class="card">
            <div class="card-header">
                <span class="card-title"><span class="card-icon">🛡️</span> Pi-hole</span>
                <button class="btn sm secondary" onclick="loadStats()">Refresh</button>
            </div>
            <div class="card-body">
                <div class="pihole-stats">
                    <div class="pihole-stat">
                        <div class="pihole-value" id="ph-queries">--</div>
                        <div class="pihole-label">Queries Today</div>
                    </div>
                    <div class="pihole-stat">
                        <div class="pihole-value" id="ph-blocked">--</div>
                        <div class="pihole-label">Blocked</div>
                    </div>
                    <div class="pihole-stat">
                        <div class="pihole-value" id="ph-percent">--</div>
                        <div class="pihole-label">Block Rate</div>
                    </div>
                </div>
            </div>
        </div>

        <!-- Connected Devices -->
        <div class="card">
            <div class="card-header">
                <span class="card-title"><span class="card-icon">📱</span> Connected Devices</span>
                <span style="font-size:0.8rem;color:var(--text-tertiary)" id="device-count">--</span>
            </div>
            <div class="device-list" id="device-list">
                <div style="padding:20px;text-align:center;color:var(--text-muted)">Loading devices...</div>
            </div>
        </div>

        <!-- Network Info -->
        <div class="card">
            <div class="card-header">
                <span class="card-title"><span class="card-icon">📡</span> Network</span>
            </div>
            <div class="card-body" style="display:grid;grid-template-columns:repeat(2,1fr);gap:16px" id="network-info">
                <div style="padding:12px;background:var(--bg-base);border-radius:8px">
                    <div style="font-size:0.75rem;color:var(--text-tertiary)">WAN IP</div>
                    <div style="font-family:monospace" id="wan-ip">--</div>
                </div>
                <div style="padding:12px;background:var(--bg-base);border-radius:8px">
                    <div style="font-size:0.75rem;color:var(--text-tertiary)">LAN IP</div>
                    <div style="font-family:monospace" id="lan-ip">--</div>
                </div>
            </div>
        </div>
    </div>

    <div class="toast" id="toast"></div>

    <script>
function toast(msg) {
    var t = document.getElementById('toast');
    t.textContent = msg;
    t.classList.add('show');
    setTimeout(function() { t.classList.remove('show'); }, 2500);
}

async function api(url, opts) {
    var r = await fetch(url, opts || {});
    if (r.status === 401) { location.href = '/login'; }
    return r;
}

async function loadStats() {
    try {
        var r = await api('/api/stats');
        var d = await r.json();

        // System stats - parse the string formats
        var tempStr = d.system.temp || '0';
        var temp = parseFloat(tempStr.replace('C', ''));
        document.getElementById('temp-val').textContent = temp.toFixed(0) + '°';
        document.getElementById('temp-val').className = 'stat-value ' + (temp > 70 ? 'bad' : temp > 55 ? 'warn' : 'good');

        // Memory: "1.1 / 7.6 GB" -> calculate percentage
        var memStr = d.system.memory || '0 / 1';
        var memParts = memStr.split('/');
        var memUsed = parseFloat(memParts[0]) || 0;
        var memTotal = parseFloat(memParts[1]) || 1;
        var memPct = Math.round((memUsed / memTotal) * 100);
        document.getElementById('mem-val').textContent = memPct + '%';
        document.getElementById('mem-val').className = 'stat-value ' + (memPct > 80 ? 'bad' : memPct > 60 ? 'warn' : 'good');

        // Disk usage as "CPU" placeholder (or we can show disk)
        var diskStr = d.system.disk || '0 / 1';
        var diskParts = diskStr.split('/');
        var diskUsed = parseFloat(diskParts[0]) || 0;
        var diskTotal = parseFloat(diskParts[1]) || 1;
        var diskPct = Math.round((diskUsed / diskTotal) * 100);
        document.getElementById('cpu-val').textContent = diskPct + '%';
        document.getElementById('cpu-val').className = 'stat-value ' + (diskPct > 80 ? 'bad' : diskPct > 60 ? 'warn' : 'good');
        document.querySelector('#cpu-val + .stat-label').textContent = 'Disk Usage';

        document.getElementById('uptime-val').textContent = d.system.uptime || '--';

        // VPN - status is "connected" or "disconnected" string
        var vpn = d.vpn || {};
        var connected = (vpn.status === 'connected');
        document.getElementById('vpn-indicator').className = 'vpn-indicator' + (connected ? ' connected' : '');
        document.getElementById('vpn-status').textContent = connected ? 'Connected' : 'Disconnected';
        document.getElementById('vpn-endpoint').textContent = vpn.endpoint || '--';
        // Parse transfer if available
        var transfer = vpn.transfer || '';
        if (transfer && transfer.includes('/')) {
            var txrx = transfer.split('/');
            document.getElementById('vpn-rx').textContent = txrx[0].trim();
            document.getElementById('vpn-tx').textContent = txrx[1].trim();
        } else {
            document.getElementById('vpn-tx').textContent = '--';
            document.getElementById('vpn-rx').textContent = '--';
        }

        // Pi-hole - already formatted strings
        var ph = d.pihole || {};
        document.getElementById('ph-queries').textContent = ph.queries || '--';
        document.getElementById('ph-blocked').textContent = ph.blocked || '--';
        document.getElementById('ph-percent').textContent = ph.percent || '--';

        // Devices
        var devices = d.dhcp || [];
        document.getElementById('device-count').textContent = devices.length + ' devices';
        var html = '';
        devices.forEach(function(dev) {
            var icon = getDeviceIcon(dev.name || dev.hostname || '');
            html += '<div class="device-item">' +
                '<div class="device-icon">' + icon + '</div>' +
                '<div class="device-info">' +
                    '<div class="device-name">' + (dev.name || dev.hostname || 'Unknown') + '</div>' +
                    '<div class="device-meta">' + (dev.mac || '') + '</div>' +
                '</div>' +
                '<div class="device-ip">' + (dev.ip || '') + '</div>' +
                '<div class="device-status"></div>' +
            '</div>';
        });
        document.getElementById('device-list').innerHTML = html || '<div style="padding:20px;text-align:center;color:var(--text-muted)">No devices found</div>';

        // Network - keys are wan/lan not wan_ip/lan_ip
        var net = d.network || {};
        document.getElementById('wan-ip').textContent = net.wan || '--';
        document.getElementById('lan-ip').textContent = net.lan || '--';

    } catch (e) { console.log('Stats error', e); }
}

function getDeviceIcon(name) {
    name = name.toLowerCase();
    if (name.includes('iphone') || name.includes('phone')) return '📱';
    if (name.includes('ipad') || name.includes('tablet')) return '📱';
    if (name.includes('macbook') || name.includes('laptop')) return '💻';
    if (name.includes('pc') || name.includes('desktop') || name.includes('windows')) return '🖥️';
    if (name.includes('tv') || name.includes('roku') || name.includes('firestick')) return '📺';
    if (name.includes('echo') || name.includes('alexa') || name.includes('google')) return '🔊';
    if (name.includes('printer')) return '🖨️';
    if (name.includes('camera') || name.includes('ring')) return '📷';
    if (name.includes('pi') || name.includes('raspberry')) return '🍓';
    return '📶';
}

async function vpnAction(action) {
    toast(action === 'up' ? 'Connecting VPN...' : 'Disconnecting VPN...');
    try {
        var r = await api('/api/vpn/' + action, { method: 'POST' });
        var d = await r.json();
        toast(d.message || (d.success ? 'Done' : 'Error'));
        setTimeout(loadStats, 1500);
    } catch (e) { toast('VPN action failed'); }
}

window.onload = function() {
    loadStats();
    setInterval(loadStats, 30000);
};
    </script>
</body>
</html>"""


KDNET_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>KDNET Debug</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
    <style>
        :root {
            --bg-base: #05060a;
            --bg-surface: #0a0c12;
            --bg-elevated: #10131a;
            --bg-hover: #181c26;
            --accent-primary: #6366f1;
            --accent-secondary: #8b5cf6;
            --accent-success: #22c55e;
            --accent-warning: #f59e0b;
            --accent-danger: #ef4444;
            --accent-info: #3b82f6;
            --text-primary: #f1f5f9;
            --text-secondary: #94a3b8;
            --text-tertiary: #64748b;
            --text-muted: #475569;
            --border-subtle: rgba(255,255,255,0.04);
            --border-default: rgba(255,255,255,0.08);
            --glow-primary: rgba(99,102,241,0.4);
            --glow-success: rgba(34,197,94,0.4);
            --radius-sm: 8px;
            --radius-md: 12px;
            --radius-lg: 16px;
        }
        *{margin:0;padding:0;box-sizing:border-box}
        body{font-family:'Inter',system-ui,-apple-system,sans-serif;background:var(--bg-base);color:var(--text-primary);min-height:100vh;line-height:1.5}
        .container{max-width:1100px;margin:0 auto;padding:24px 20px}
        header{display:flex;justify-content:space-between;align-items:center;margin-bottom:32px}
        .logo{display:flex;align-items:center;gap:12px}
        .logo-icon{width:42px;height:42px;background:linear-gradient(135deg,#f59e0b,#ef4444);border-radius:12px;display:flex;align-items:center;justify-content:center;font-size:20px}
        .logo h1{font-size:1.35rem;font-weight:700;background:linear-gradient(135deg,var(--text-primary),var(--text-secondary));-webkit-background-clip:text;-webkit-text-fill-color:transparent}
        .header-actions{display:flex;gap:10px}
        .nav-btn{padding:8px 16px;background:var(--bg-surface);border:1px solid var(--border-default);border-radius:var(--radius-sm);color:var(--text-secondary);font-size:0.85rem;cursor:pointer;transition:all 0.15s;text-decoration:none}
        .nav-btn:hover{background:var(--bg-hover);color:var(--text-primary);border-color:var(--accent-primary)}
        .logout-btn{padding:8px 16px;background:var(--bg-surface);border:1px solid var(--border-default);border-radius:var(--radius-sm);color:var(--text-secondary);font-size:0.85rem;cursor:pointer;transition:all 0.15s}
        .logout-btn:hover{background:var(--bg-hover);color:var(--text-primary)}

        .status-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:24px}
        .status-card{background:var(--bg-surface);border:1px solid var(--border-subtle);border-radius:var(--radius-md);padding:20px;text-align:center}
        .status-indicator{width:12px;height:12px;border-radius:50%;margin:0 auto 10px;background:var(--accent-danger)}
        .status-indicator.active{background:var(--accent-success);box-shadow:0 0 12px var(--glow-success)}
        .status-label{font-size:0.8rem;color:var(--text-tertiary)}
        .status-value{font-size:1.1rem;font-weight:600;margin-top:4px;font-family:'JetBrains Mono',monospace}

        .card{background:var(--bg-surface);border:1px solid var(--border-subtle);border-radius:var(--radius-lg);margin-bottom:20px;overflow:hidden}
        .card-header{display:flex;justify-content:space-between;align-items:center;padding:16px 20px;border-bottom:1px solid var(--border-subtle)}
        .card-title{font-size:0.95rem;font-weight:600;display:flex;align-items:center;gap:10px}
        .card-icon{font-size:1.1rem}
        .card-body{padding:20px}

        .btn{padding:8px 16px;background:var(--accent-primary);color:#fff;border:none;border-radius:var(--radius-sm);font-size:0.85rem;font-weight:500;cursor:pointer;transition:all 0.15s}
        .btn:hover{filter:brightness(1.1)}
        .btn.sm{padding:6px 12px;font-size:0.8rem}
        .btn.danger{background:var(--accent-danger)}
        .btn.success{background:var(--accent-success)}
        .btn.warning{background:var(--accent-warning)}
        .btn.secondary{background:var(--bg-elevated);border:1px solid var(--border-default)}
        .btn-group{display:flex;gap:8px}

        .log-container{background:var(--bg-base);border:1px solid var(--border-subtle);border-radius:var(--radius-md);height:500px;overflow:hidden;display:flex;flex-direction:column}
        .log-toolbar{display:flex;justify-content:space-between;align-items:center;padding:12px 16px;border-bottom:1px solid var(--border-subtle);background:var(--bg-elevated)}
        .log-toolbar-left{display:flex;align-items:center;gap:12px}
        .log-status{display:flex;align-items:center;gap:8px;font-size:0.8rem;color:var(--text-tertiary)}
        .log-status-dot{width:8px;height:8px;border-radius:50%;background:var(--text-muted)}
        .log-status-dot.live{background:var(--accent-success);animation:pulse 2s infinite}
        @keyframes pulse{0%,100%{opacity:1}50%{opacity:0.5}}
        .log-content{flex:1;overflow-y:auto;padding:16px;font-family:'JetBrains Mono',monospace;font-size:0.8rem;line-height:1.6}
        .log-line{color:var(--text-secondary);white-space:pre-wrap;word-break:break-all}
        .log-line.error{color:var(--accent-danger)}
        .log-line.warning{color:var(--accent-warning)}
        .log-line.info{color:var(--accent-info)}
        .log-line.success{color:var(--accent-success)}
        .log-empty{color:var(--text-muted);text-align:center;padding:40px}

        .info-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:16px}
        .info-item{padding:16px;background:var(--bg-base);border-radius:var(--radius-md)}
        .info-label{font-size:0.75rem;color:var(--text-tertiary);margin-bottom:4px}
        .info-value{font-family:'JetBrains Mono',monospace;font-size:0.9rem}

        .toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:var(--bg-elevated);border:1px solid var(--border-default);padding:12px 24px;border-radius:var(--radius-md);display:none;z-index:1000;font-size:0.9rem}
        .toast.show{display:block;animation:toast-in 0.25s ease}
        @keyframes toast-in{from{opacity:0;transform:translateX(-50%) translateY(16px)}to{opacity:1;transform:translateX(-50%) translateY(0)}}

        @media(max-width:700px){
            .status-grid{grid-template-columns:repeat(2,1fr)}
            .info-grid{grid-template-columns:1fr}
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div class="logo">
                <div class="logo-icon">🐛</div>
                <h1>KDNET Debug</h1>
            </div>
            <div class="header-actions">
                <a href="/" class="nav-btn">📍 LifeTrack</a>
                <a href="/router" class="nav-btn">🌐 Router</a>
                <button class="logout-btn" onclick="location.href='/logout'">Sign out</button>
            </div>
        </header>

        <!-- Status Cards -->
        <div class="status-grid">
            <div class="status-card">
                <div class="status-indicator" id="service-indicator"></div>
                <div class="status-label">Relay Service</div>
                <div class="status-value" id="service-status">--</div>
            </div>
            <div class="status-card">
                <div class="status-indicator" id="port-indicator"></div>
                <div class="status-label">Port 50000</div>
                <div class="status-value" id="port-status">--</div>
            </div>
            <div class="status-card">
                <div class="status-label">Debugger IP</div>
                <div class="status-value" id="debugger-ip" style="margin-top:14px">--</div>
            </div>
            <div class="status-card">
                <div class="status-label">Log Lines</div>
                <div class="status-value" id="log-count" style="margin-top:14px">0</div>
            </div>
        </div>

        <!-- Service Controls -->
        <div class="card">
            <div class="card-header">
                <span class="card-title"><span class="card-icon">⚙️</span> Service Control</span>
            </div>
            <div class="card-body">
                <div class="info-grid" style="margin-bottom:20px">
                    <div class="info-item">
                        <div class="info-label">Service Name</div>
                        <div class="info-value">kdnet-relay.service</div>
                    </div>
                    <div class="info-item">
                        <div class="info-label">Listen Address</div>
                        <div class="info-value">0.0.0.0:50000 (UDP)</div>
                    </div>
                </div>
                <div class="btn-group">
                    <button class="btn success" onclick="serviceAction('start')">Start</button>
                    <button class="btn danger" onclick="serviceAction('stop')">Stop</button>
                    <button class="btn warning" onclick="serviceAction('restart')">Restart</button>
                </div>
            </div>
        </div>

        <!-- Debug Log -->
        <div class="card">
            <div class="card-header">
                <span class="card-title"><span class="card-icon">📜</span> Debug Output</span>
                <div class="btn-group">
                    <button class="btn sm secondary" onclick="clearLog()">Clear</button>
                    <button class="btn sm" onclick="refreshLog()">Refresh</button>
                </div>
            </div>
            <div class="log-container">
                <div class="log-toolbar">
                    <div class="log-toolbar-left">
                        <div class="log-status">
                            <div class="log-status-dot" id="live-dot"></div>
                            <span id="live-status">Waiting for data...</span>
                        </div>
                    </div>
                    <label style="font-size:0.8rem;color:var(--text-tertiary);display:flex;align-items:center;gap:8px">
                        <input type="checkbox" id="auto-scroll" checked> Auto-scroll
                    </label>
                </div>
                <div class="log-content" id="log-content">
                    <div class="log-empty">No debug output yet. Start a kernel debug session to see output here.</div>
                </div>
            </div>
        </div>
    </div>

    <div class="toast" id="toast"></div>

    <script>
var autoRefresh = null;

function toast(msg) {
    var t = document.getElementById('toast');
    t.textContent = msg;
    t.classList.add('show');
    setTimeout(function() { t.classList.remove('show'); }, 2500);
}

async function api(url, opts) {
    var r = await fetch(url, opts || {});
    if (r.status === 401) { location.href = '/login'; }
    return r;
}

async function loadStatus() {
    try {
        var r = await api('/api/kdnet/status');
        var d = await r.json();

        var serviceEl = document.getElementById('service-indicator');
        var portEl = document.getElementById('port-indicator');

        serviceEl.className = 'status-indicator' + (d.service_active ? ' active' : '');
        document.getElementById('service-status').textContent = d.service_active ? 'Running' : 'Stopped';

        portEl.className = 'status-indicator' + (d.port_listening ? ' active' : '');
        document.getElementById('port-status').textContent = d.port_listening ? 'Listening' : 'Closed';

        document.getElementById('debugger-ip').textContent = d.debugger_ip || '--';
        document.getElementById('log-count').textContent = d.log_lines || 0;

    } catch (e) { console.log('Status error', e); }
}

async function refreshLog() {
    try {
        var r = await api('/api/kdnet/log');
        var d = await r.json();
        var container = document.getElementById('log-content');
        var liveDot = document.getElementById('live-dot');
        var liveStatus = document.getElementById('live-status');
        var autoScroll = document.getElementById('auto-scroll').checked;

        // Save scroll position before update
        var scrollPos = container.scrollTop;
        var wasAtBottom = (container.scrollHeight - container.scrollTop - container.clientHeight) < 50;

        if (d.lines && d.lines.length > 0) {
            var html = '';
            d.lines.forEach(function(line) {
                var cls = 'log-line';
                if (line.toLowerCase().includes('error')) cls += ' error';
                else if (line.toLowerCase().includes('warning')) cls += ' warning';
                else if (line.toLowerCase().includes('connected') || line.toLowerCase().includes('success')) cls += ' success';
                else if (line.toLowerCase().includes('info') || line.toLowerCase().includes('target')) cls += ' info';
                html += '<div class="' + cls + '">' + escapeHtml(line) + '</div>';
            });
            container.innerHTML = html;
            liveDot.className = 'log-status-dot live';
            liveStatus.textContent = d.lines.length + ' lines';

            // Only scroll to bottom if auto-scroll is on AND user was already at bottom
            if (autoScroll && wasAtBottom) {
                container.scrollTop = container.scrollHeight;
            } else if (!autoScroll) {
                // Restore scroll position when auto-scroll is off
                container.scrollTop = scrollPos;
            }
        } else {
            container.innerHTML = '<div class="log-empty">No debug output yet. Start a kernel debug session to see output here.</div>';
            liveDot.className = 'log-status-dot';
            liveStatus.textContent = 'Waiting for data...';
        }

        document.getElementById('log-count').textContent = d.lines ? d.lines.length : 0;

    } catch (e) { console.log('Log error', e); }
}

function escapeHtml(text) {
    var div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

async function serviceAction(action) {
    toast(action.charAt(0).toUpperCase() + action.slice(1) + 'ing service...');
    try {
        var r = await api('/api/kdnet/service/' + action, { method: 'POST' });
        var d = await r.json();
        toast(d.message || (d.success ? 'Done' : 'Error'));
        setTimeout(loadStatus, 1000);
    } catch (e) { toast('Service action failed'); }
}

function clearLog() {
    document.getElementById('log-content').innerHTML = '<div class="log-empty">Log cleared. Waiting for new data...</div>';
    document.getElementById('log-count').textContent = '0';
}

window.onload = function() {
    loadStatus();
    refreshLog();
    setInterval(loadStatus, 10000);
    setInterval(refreshLog, 3000);

    // Auto-pause auto-scroll when user scrolls up
    var container = document.getElementById('log-content');
    container.addEventListener('scroll', function() {
        var atBottom = (container.scrollHeight - container.scrollTop - container.clientHeight) < 50;
        var checkbox = document.getElementById('auto-scroll');
        // If user scrolled away from bottom, uncheck auto-scroll
        if (!atBottom && checkbox.checked) {
            checkbox.checked = false;
        }
    });
};
    </script>
</body>
</html>"""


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



# ===============================
# Router API Routes
# ===============================
@app.route('/router')
@login_required
def router():
    return render_template_string(ROUTER_HTML)

@app.route('/kdnet')
@login_required
def kdnet():
    return render_template_string(KDNET_HTML)

@app.route('/api/stats')
@login_required
def api_stats():
    return jsonify({
        'system': get_system_stats(),
        'vpn': get_vpn_status(),
        'qos': get_qos_status(),
        'pihole': get_pihole_stats(),
        'network': get_network_info(),
        'dhcp': get_dhcp_clients()
    })

@app.route('/api/vpn/<action>', methods=['POST'])
@login_required
def api_vpn(action):
    try:
        if action == 'up':
            subprocess.run(['wg-quick', 'up', 'nordvpn'], capture_output=True, timeout=30)
            # Restore VPN routing rule
            subprocess.run(['ip', 'rule', 'add', 'not', 'fwmark', '0xca6c', 'table', '51820', 'priority', '94'], capture_output=True)
            return jsonify({'success': True, 'message': 'VPN connected'})
        elif action == 'down':
            subprocess.run(['wg-quick', 'down', 'nordvpn'], capture_output=True, timeout=30)
            # Remove VPN routing rule so traffic falls back to main table
            subprocess.run(['ip', 'rule', 'del', 'priority', '94'], capture_output=True)
            return jsonify({'success': True, 'message': 'VPN disconnected'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/vpn/servers')
@login_required
def api_vpn_servers():
    try:
        current = None
        try:
            result = subprocess.run(['wg', 'show', 'nordvpn', 'endpoints'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                current = result.stdout.strip().split(':')[0].split('\t')[-1]
        except: pass
        url = 'https://api.nordvpn.com/v1/servers/recommendations?filters[country_id]=228&filters[servers_technologies][identifier]=wireguard_udp&limit=10'
        req = urllib.request.Request(url)
        req.add_header('User-Agent', 'Mozilla/5.0')
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        servers = [{'name': s.get('name', 'Unknown'), 'ip': s.get('station', ''), 'load': s.get('load', 0)} for s in data[:10]]
        return jsonify({'servers': servers, 'current': current})
    except Exception as e:
        return jsonify({'servers': [], 'current': None, 'error': str(e)})

@app.route('/api/vpn/switch', methods=['POST'])
@login_required
def api_vpn_switch():
    try:
        data = request.get_json()
        new_ip = data.get('ip', '')
        if not re.match(r'^\d+\.\d+\.\d+\.\d+$', new_ip):
            return jsonify({'success': False, 'message': 'Invalid IP'})
        subprocess.run(['wg-quick', 'down', 'nordvpn'], capture_output=True, timeout=30)
        with open('/etc/wireguard/nordvpn.conf', 'r') as f:
            content = f.read()
        content = re.sub(r'Endpoint = [\d.]+:\d+', f'Endpoint = {new_ip}:51820', content)
        with open('/etc/wireguard/nordvpn.conf', 'w') as f:
            f.write(content)
        subprocess.run(['wg-quick', 'up', 'nordvpn'], capture_output=True, timeout=30)
        return jsonify({'success': True, 'message': f'Switched to {new_ip}'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/qos', methods=['POST'])
@login_required
def api_qos():
    try:
        data = request.get_json()
        new_ip = data.get('ip', '')
        if not re.match(r'^10\.0\.0\.\d{1,3}$', new_ip):
            return jsonify({'success': False, 'message': 'Invalid IP'})
        with open('/usr/local/bin/qos-priority.sh', 'r') as f:
            content = f.read()
        content = re.sub(r'PC_IP="[^"]+"', f'PC_IP="{new_ip}"', content)
        with open('/usr/local/bin/qos-priority.sh', 'w') as f:
            f.write(content)
        subprocess.run(['/usr/local/bin/qos-priority.sh'], capture_output=True, timeout=30)
        return jsonify({'success': True, 'message': f'QoS set to {new_ip}'})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/speedtest', methods=['POST'])
@login_required
def api_speedtest():
    try:
        result = subprocess.run(['speedtest-cli', '--simple'], capture_output=True, text=True, timeout=120)
        lines = result.stdout.strip().split('\n')
        ping = download = upload = 'N/A'
        for line in lines:
            if line.startswith('Ping:'): ping = line.split(':')[1].strip()
            elif line.startswith('Download:'): download = line.split(':')[1].strip()
            elif line.startswith('Upload:'): upload = line.split(':')[1].strip()
        return jsonify({'success': True, 'ping': ping, 'download': download, 'upload': upload})
    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/wol', methods=['POST'])
@login_required
def api_wol():
    """Send Wake-on-LAN magic packet"""
    try:
        data = request.get_json() or {}
        mac = data.get('mac', '').upper().replace('-', ':')

        # Validate MAC address format
        if not re.match(r'^([0-9A-F]{2}:){5}[0-9A-F]{2}$', mac):
            return jsonify({'success': False, 'error': 'Invalid MAC address format'})

        # Try using wakeonlan command first (if installed)
        result = subprocess.run(['which', 'wakeonlan'], capture_output=True)
        if result.returncode == 0:
            result = subprocess.run(['wakeonlan', mac], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return jsonify({'success': True, 'message': f'Wake packet sent to {mac}'})

        # Fall back to etherwake if available
        result = subprocess.run(['which', 'etherwake'], capture_output=True)
        if result.returncode == 0:
            result = subprocess.run(['etherwake', '-i', 'eth1', mac], capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                return jsonify({'success': True, 'message': f'Wake packet sent to {mac}'})

        # Fall back to Python implementation
        import socket
        mac_bytes = bytes.fromhex(mac.replace(':', ''))
        magic_packet = b'\xff' * 6 + mac_bytes * 16

        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(magic_packet, ('255.255.255.255', 9))
        sock.sendto(magic_packet, ('10.0.0.255', 9))  # LAN broadcast
        sock.close()

        return jsonify({'success': True, 'message': f'Wake packet sent to {mac}'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

# Debug API endpoints
DEBUG_LOG_DIR = '/var/log/kernel_debug'
CRASH_DUMP_DIR = '/var/log/crash_dumps'

@app.route('/api/debug/status')
@login_required
def api_debug_status():
    """Get serial debug capture status"""
    try:
        result = subprocess.run(['systemctl', 'is-active', 'serial-debug'], capture_output=True, text=True, timeout=5)
        active = result.stdout.strip() == 'active'
        return jsonify({
            'active': active,
            'port': '/dev/ttyS0',
            'baud': 115200
        })
    except:
        return jsonify({'active': False, 'port': '/dev/ttyS0', 'baud': 115200})

@app.route('/api/debug/start', methods=['POST'])
@login_required
def api_debug_start():
    """Start serial debug capture"""
    try:
        result = subprocess.run(['sudo', 'systemctl', 'start', 'serial-debug'], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return jsonify({'success': True, 'message': 'Capture started'})
        return jsonify({'success': False, 'error': result.stderr or 'Failed to start'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/debug/stop', methods=['POST'])
@login_required
def api_debug_stop():
    """Stop serial debug capture"""
    try:
        result = subprocess.run(['sudo', 'systemctl', 'stop', 'serial-debug'], capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return jsonify({'success': True, 'message': 'Capture stopped'})
        return jsonify({'success': False, 'error': result.stderr or 'Failed to stop'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/debug/log')
@login_required
def api_debug_log():
    """Get recent debug log lines"""
    try:
        lines_requested = int(request.args.get('lines', 100))
        # Get the most recent log file
        import glob
        log_files = sorted(glob.glob(f'{DEBUG_LOG_DIR}/debug_*.log'), reverse=True)
        if not log_files:
            return jsonify({'lines': [], 'file': None})

        with open(log_files[0], 'r') as f:
            all_lines = f.readlines()
            recent = all_lines[-lines_requested:] if len(all_lines) > lines_requested else all_lines
            return jsonify({'lines': [l.strip() for l in recent], 'file': log_files[0]})
    except Exception as e:
        return jsonify({'lines': [], 'error': str(e)})

@app.route('/api/debug/sessions')
@login_required
def api_debug_sessions():
    """List debug session log files"""
    try:
        import glob
        import os
        from datetime import datetime

        sessions = []
        log_files = sorted(glob.glob(f'{DEBUG_LOG_DIR}/debug_*.log'), reverse=True)
        for f in log_files[:20]:  # Limit to 20 most recent
            stat = os.stat(f)
            sessions.append({
                'name': os.path.basename(f),
                'path': f,
                'size': f'{stat.st_size / 1024:.1f} KB',
                'date': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')
            })
        return jsonify({'sessions': sessions})
    except Exception as e:
        return jsonify({'sessions': [], 'error': str(e)})

@app.route('/api/debug/crashes')
@login_required
def api_debug_crashes():
    """List crash dump files"""
    try:
        import glob
        import os
        from datetime import datetime

        dumps = []
        dump_files = sorted(glob.glob(f'{CRASH_DUMP_DIR}/*.dmp') + glob.glob(f'{CRASH_DUMP_DIR}/*.DMP'), reverse=True)
        for f in dump_files[:20]:
            stat = os.stat(f)
            dumps.append({
                'name': os.path.basename(f),
                'path': f,
                'size': f'{stat.st_size / 1024 / 1024:.1f} MB',
                'date': datetime.fromtimestamp(stat.st_mtime).strftime('%Y-%m-%d %H:%M')
            })
        return jsonify({'dumps': dumps})
    except Exception as e:
        return jsonify({'dumps': [], 'error': str(e)})

@app.route('/api/debug/crashes/clear', methods=['POST'])
@login_required
def api_debug_crashes_clear():
    """Clear all crash dumps"""
    try:
        import glob
        import os
        dump_files = glob.glob(f'{CRASH_DUMP_DIR}/*.dmp') + glob.glob(f'{CRASH_DUMP_DIR}/*.DMP')
        for f in dump_files:
            os.remove(f)
        return jsonify({'success': True, 'cleared': len(dump_files)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/terminal', methods=['POST'])
@login_required
def api_terminal():
    try:
        data = request.get_json()
        cmd = data.get('command', '')
        dangerous = ['rm -rf /', 'mkfs', 'dd if=', ':(){', 'chmod -R 777 /', '> /dev/sd']
        for d in dangerous:
            if d in cmd:
                return jsonify({'output': 'Command blocked'})
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
        output = result.stdout + result.stderr
        return jsonify({'output': output if output else '(no output)'})
    except subprocess.TimeoutExpired:
        return jsonify({'output': 'Timeout (30s)'})
    except Exception as e:
        return jsonify({'output': f'Error: {str(e)}'})

@app.route('/api/diagnose', methods=['POST'])
@login_required
def api_diagnose():
    try:
        data = request.get_json() or {}
        diag_type = data.get('type', 'full')
        request_id = data.get('id', '')

        diagnostics = []

        # Always get basic system info
        result = subprocess.run(['uptime'], capture_output=True, text=True, timeout=5)
        diagnostics.append(f"UPTIME: {result.stdout.strip()}")

        if diag_type in ['full', 'speed']:
            result = subprocess.run(['free', '-h'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"MEMORY:\n{result.stdout}")
            result = subprocess.run(['df', '-h', '/'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"DISK:\n{result.stdout}")

        if diag_type in ['full', 'vpn', 'speed']:
            result = subprocess.run(['wg', 'show', 'nordvpn'], capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                diagnostics.append(f"VPN (WireGuard):\n{result.stdout}")
            else:
                diagnostics.append("VPN: NOT CONNECTED or error")
            result = subprocess.run(['ping', '-c', '3', '8.8.8.8'], capture_output=True, text=True, timeout=15)
            diagnostics.append(f"PING TEST (8.8.8.8):\n{result.stdout}")

        if diag_type in ['full', 'dns', 'pihole']:
            result = subprocess.run(['dig', '+short', 'google.com', '@127.0.0.1'], capture_output=True, text=True, timeout=10)
            diagnostics.append(f"DNS TEST (google.com via localhost): {result.stdout.strip() or 'FAILED'}")
            result = subprocess.run(['dig', '+short', 'google.com', '@1.1.1.1'], capture_output=True, text=True, timeout=10)
            diagnostics.append(f"DNS TEST (google.com via 1.1.1.1): {result.stdout.strip() or 'FAILED'}")
            result = subprocess.run(['systemctl', 'is-active', 'pihole-FTL'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"PI-HOLE STATUS: {result.stdout.strip()}")
            result = subprocess.run(['cat', '/etc/resolv.conf'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"RESOLV.CONF:\n{result.stdout}")

        if diag_type in ['full', 'pihole']:
            # Pi-hole specific diagnostics
            result = subprocess.run(['pihole', 'status'], capture_output=True, text=True, timeout=10)
            diagnostics.append(f"PI-HOLE BLOCKING STATUS:\n{result.stdout}")
            result = subprocess.run(['sudo', 'sqlite3', '/etc/pihole/pihole-FTL.db',
                'SELECT COUNT(*), SUM(CASE WHEN status IN (1,4,5,6,7,8,9,10,11) THEN 1 ELSE 0 END) FROM query_storage WHERE timestamp > strftime("%s", "now", "-24 hours");'],
                capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                diagnostics.append(f"PI-HOLE STATS (24h): Total queries|Blocked = {result.stdout.strip()}")
            result = subprocess.run(['sudo', 'sqlite3', '/etc/pihole/pihole-FTL.db',
                'SELECT domain, COUNT(*) as cnt FROM query_storage WHERE status IN (1,4,5,6,7,8,9,10,11) AND timestamp > strftime("%s", "now", "-24 hours") GROUP BY domain ORDER BY cnt DESC LIMIT 10;'],
                capture_output=True, text=True, timeout=5)
            if result.returncode == 0:
                diagnostics.append(f"TOP BLOCKED DOMAINS:\n{result.stdout}")
            result = subprocess.run(['cat', '/etc/pihole/pihole-FTL.conf'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"PI-HOLE FTL CONFIG:\n{result.stdout}")

        if diag_type in ['full']:
            result = subprocess.run(['ip', 'addr'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"NETWORK INTERFACES:\n{result.stdout}")
            result = subprocess.run(['journalctl', '-p', 'err', '-n', '20', '--no-pager'], capture_output=True, text=True, timeout=10)
            diagnostics.append(f"RECENT ERRORS:\n{result.stdout}")

        if diag_type == 'speed':
            result = subprocess.run(['cat', '/proc/net/dev'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"NETWORK STATS:\n{result.stdout}")
            result = subprocess.run(['tc', 'qdisc', 'show'], capture_output=True, text=True, timeout=5)
            diagnostics.append(f"QOS CONFIG:\n{result.stdout}")

        diag_text = "\n\n".join(diagnostics)

        prompts = {
            'full': f"""Analyze this Raspberry Pi router diagnostic data. Identify issues and provide fixes. Be concise, use markdown formatting with headers and bullet points.

{diag_text}

Summarize system health, then list any issues found with severity (critical/warning/info) and how to fix them.""",
            'vpn': f"""Analyze this VPN diagnostic data for a WireGuard/NordVPN setup on a Raspberry Pi router. Focus ONLY on VPN issues.

{diag_text}

Is the VPN working? If not, what's wrong and how to fix it? Check connection status, endpoint, handshake, and transfer stats.""",
            'dns': f"""Analyze this DNS diagnostic data for a Raspberry Pi running Pi-hole. Focus ONLY on DNS issues.

{diag_text}

Is DNS working correctly? Check Pi-hole status, DNS resolution, and upstream servers. What's wrong and how to fix it?""",
            'speed': f"""Analyze this network performance data for a Raspberry Pi router. Focus on speed and bandwidth issues.

{diag_text}

Are there any bottlenecks? Check VPN overhead, QoS settings, memory/CPU constraints. What could improve speeds?""",
            'pihole': f"""Analyze this Pi-hole diagnostic data for a Raspberry Pi router. Focus on ad-blocking and DNS filtering.

{diag_text}

Check:
1. Is Pi-hole blocking working correctly?
2. Are there any DNS resolution issues?
3. What are the top blocked domains - anything suspicious?
4. Is the FTL service healthy?
5. Any configuration issues or recommendations?

Provide a brief health summary and any issues found."""
        }

        prompt = prompts.get(diag_type, prompts['full'])

        # Call Claude CLI with Popen for cancellation support
        proc = subprocess.Popen(
            ['sudo', '-u', 'pi', 'claude', '--print', '--dangerously-skip-permissions', prompt],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd='/home/pi',
            env={'HOME': '/home/pi', 'PATH': '/usr/local/bin:/usr/bin:/bin'}
        )

        if request_id:
            ai_processes[request_id] = proc

        try:
            stdout, stderr = proc.communicate(timeout=120)
            if request_id and request_id in ai_processes:
                del ai_processes[request_id]

            if proc.returncode == 0:
                return jsonify({'success': True, 'response': stdout})
            else:
                error = stderr or 'Claude CLI failed'
                if 'not logged in' in error.lower() or 'auth' in error.lower():
                    return jsonify({'success': False, 'error': 'Claude not authenticated. Run "claude" in the terminal to log in first.'})
                return jsonify({'success': False, 'error': error})
        except subprocess.TimeoutExpired:
            proc.kill()
            if request_id and request_id in ai_processes:
                del ai_processes[request_id]
            return jsonify({'success': False, 'error': 'Diagnosis timed out'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/cancel', methods=['POST'])
@login_required
def api_cancel():
    """Cancel a running AI request by killing the process"""
    try:
        data = request.get_json() or {}
        request_id = data.get('id', '')

        if request_id in ai_processes:
            proc = ai_processes[request_id]
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except:
                proc.kill()
            del ai_processes[request_id]
            return jsonify({'success': True, 'message': 'Request cancelled'})
        return jsonify({'success': True, 'message': 'No active request found'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/ask', methods=['POST'])
@login_required
def api_ask():
    try:
        data = request.get_json() or {}
        question = data.get('question', '')
        request_id = data.get('id', '')

        if not question:
            return jsonify({'success': False, 'error': 'No question provided'})

        # Gather basic system state for context
        diagnostics = []
        result = subprocess.run(['wg', 'show', 'nordvpn'], capture_output=True, text=True, timeout=5)
        diagnostics.append(f"VPN: {'Connected' if result.returncode == 0 else 'Disconnected'}")
        result = subprocess.run(['systemctl', 'is-active', 'pihole-FTL'], capture_output=True, text=True, timeout=5)
        diagnostics.append(f"Pi-hole: {result.stdout.strip()}")
        result = subprocess.run(['ping', '-c', '1', '-W', '2', '8.8.8.8'], capture_output=True, text=True, timeout=5)
        diagnostics.append(f"Internet: {'Connected' if result.returncode == 0 else 'No connection'}")

        context = ", ".join(diagnostics)

        prompt = f"""You are a friendly router assistant helping a non-technical user. Answer their question in SIMPLE, EASY TO UNDERSTAND language.

CURRENT ROUTER STATUS: {context}

USER'S QUESTION: {question}

RULES:
- You ONLY answer questions about this router, network, VPN, DNS, Pi-hole, internet connectivity, and related topics
- If the question is off-topic (celebrities, history, recipes, general knowledge, etc.), politely decline with a brief one-liner like "I'm just a router assistant - I can help with network and connectivity questions!"
- Use simple everyday language, no technical jargon
- If you must use a technical term, explain it in parentheses
- Be friendly and reassuring
- Give clear, step-by-step instructions if needed
- Keep your response concise but helpful"""

        # Use Popen for cancellation support
        proc = subprocess.Popen(
            ['sudo', '-u', 'pi', 'claude', '--print', '--dangerously-skip-permissions', prompt],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd='/home/pi',
            env={'HOME': '/home/pi', 'PATH': '/usr/local/bin:/usr/bin:/bin'}
        )

        if request_id:
            ai_processes[request_id] = proc

        try:
            stdout, stderr = proc.communicate(timeout=120)
            if request_id and request_id in ai_processes:
                del ai_processes[request_id]

            if proc.returncode == 0:
                return jsonify({'success': True, 'response': stdout})
            else:
                return jsonify({'success': False, 'error': stderr or 'Failed to get response'})
        except subprocess.TimeoutExpired:
            proc.kill()
            if request_id and request_id in ai_processes:
                del ai_processes[request_id]
            return jsonify({'success': False, 'error': 'Request timed out'})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/resolve', methods=['POST'])
@login_required
def api_resolve():
    try:
        data = request.get_json() or {}
        diagnosis = data.get('diagnosis', '')
        request_id = data.get('id', '')

        if not diagnosis:
            return jsonify({'success': False, 'error': 'No diagnosis provided'})

        # Build resolve prompt with safety constraints
        prompt = f"""You are a router repair assistant. Based on this diagnosis, attempt to FIX the identified issues.

PREVIOUS DIAGNOSIS:
{diagnosis}

RULES:
1. You CAN run: wg-quick up/down, pihole restartdns, systemctl restart pihole-FTL
2. You CAN edit config files if needed
3. NEVER restart or stop: router-ui, networking, NetworkManager, systemd-networkd, dhcpcd, eth0, eth1
4. NEVER run: reboot, shutdown, halt, init, systemctl restart networking
5. NEVER modify: /etc/network/interfaces, SSH settings, user accounts
6. If a fix requires restarting networking or the web service, SKIP IT and tell the user to manually reboot later
7. Focus on safe fixes only - VPN, DNS, Pi-hole are safe to restart

Attempt safe fixes now. Report what you did and whether each fix succeeded."""

        # Call Claude CLI with Popen for cancellation support
        proc = subprocess.Popen(
            ['sudo', '-u', 'pi', 'claude', '--print', '--dangerously-skip-permissions', prompt],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd='/home/pi',
            env={'HOME': '/home/pi', 'PATH': '/usr/local/bin:/usr/bin:/bin'}
        )

        if request_id:
            ai_processes[request_id] = proc

        try:
            stdout, stderr = proc.communicate(timeout=180)
            if request_id and request_id in ai_processes:
                del ai_processes[request_id]

            if proc.returncode == 0:
                return jsonify({'success': True, 'response': stdout})
            else:
                error = stderr or 'Resolution failed'
                return jsonify({'success': False, 'error': error})
        except subprocess.TimeoutExpired:
            proc.kill()
            if request_id and request_id in ai_processes:
                del ai_processes[request_id]
            return jsonify({'success': False, 'error': 'Resolution timed out'})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


@app.route("/api/kdnet/log", methods=["GET", "POST"])
def api_kdnet_log_receiver():
    global _kdnet_log
    if request.method == "POST":
        data = request.get_json()
        if data and "log" in data:
            _kdnet_log = data["log"].split("\n")[-500:]
        return jsonify({"success": True})
    return jsonify({"log": "\n".join(_kdnet_log), "lines": _kdnet_log})

@app.route("/api/kdnet/status")
@login_required
def api_kdnet_status():
    """Get KDNET relay status"""
    try:
        # Check service status
        result = subprocess.run(['systemctl', 'is-active', 'kdnet-relay'],
                              capture_output=True, text=True, timeout=5)
        service_active = result.stdout.strip() == 'active'

        # Get service config for debugger IP
        debugger_ip = None
        try:
            result = subprocess.run(['systemctl', 'show', 'kdnet-relay', '--property=ExecStart'],
                                  capture_output=True, text=True, timeout=5)
            # Parse out the IP from ExecStart
            import re
            match = re.search(r'(\d+\.\d+\.\d+\.\d+)', result.stdout)
            if match:
                debugger_ip = match.group(1)
        except:
            pass

        # Check if port 50000 is listening
        port_open = False
        try:
            result = subprocess.run(['ss', '-uln'], capture_output=True, text=True, timeout=5)
            port_open = ':50000' in result.stdout
        except:
            pass

        return jsonify({
            'service_active': service_active,
            'port_listening': port_open,
            'debugger_ip': debugger_ip,
            'listen_port': 50000,
            'log_lines': len(_kdnet_log)
        })
    except Exception as e:
        return jsonify({'error': str(e), 'service_active': False})

@app.route("/api/kdnet/service/<action>", methods=["POST"])
@login_required
def api_kdnet_service(action):
    """Start/stop/restart KDNET relay service"""
    try:
        if action in ['start', 'stop', 'restart']:
            subprocess.run(['sudo', 'systemctl', action, 'kdnet-relay'],
                         capture_output=True, timeout=10)
            return jsonify({'success': True, 'message': f'Service {action}ed'})
        return jsonify({'success': False, 'error': 'Invalid action'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})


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



# ===============================
# Router Helper Functions
# ===============================

def get_system_stats():
    try:
        with open('/sys/class/thermal/thermal_zone0/temp') as f:
            temp = f'{int(f.read()) / 1000:.1f}C'
        with open('/proc/meminfo') as f:
            mem = {}
            for line in f:
                parts = line.split()
                if parts[0] in ['MemTotal:', 'MemAvailable:']:
                    mem[parts[0]] = int(parts[1])
            used = (mem['MemTotal:'] - mem['MemAvailable:']) / 1024 / 1024
            total = mem['MemTotal:'] / 1024 / 1024
            memory = f'{used:.1f} / {total:.1f} GB'
        result = subprocess.run(['df', '-h', '/'], capture_output=True, text=True)
        parts = result.stdout.strip().split('\n')[1].split()
        disk = f'{parts[2]} / {parts[1]}'
        with open('/proc/uptime') as f:
            sec = float(f.read().split()[0])
            uptime = f'{int(sec // 86400)}d {int((sec % 86400) // 3600)}h'
        return {'temp': temp, 'memory': memory, 'disk': disk, 'uptime': uptime}
    except:
        return {'temp': 'N/A', 'memory': 'N/A', 'disk': 'N/A', 'uptime': 'N/A'}

def get_vpn_status():
    try:
        result = subprocess.run(['wg', 'show', 'nordvpn'], capture_output=True, text=True, timeout=5)
        if result.returncode != 0:
            return {'status': 'disconnected', 'endpoint': None, 'transfer': None}
        endpoint = transfer = None
        for line in result.stdout.split('\n'):
            if 'endpoint:' in line:
                endpoint = line.split(':', 1)[1].strip().split(':')[0]
            if 'transfer:' in line:
                transfer = line.split(':', 1)[1].strip()
        return {'status': 'connected', 'endpoint': endpoint, 'transfer': transfer}
    except:
        return {'status': 'error', 'endpoint': None, 'transfer': None}

def get_qos_status():
    try:
        with open('/usr/local/bin/qos-priority.sh') as f:
            content = f.read()
        match = re.search(r'PC_IP="([^"]+)"', content)
        ip = match.group(1) if match else 'unknown'
        result = subprocess.run(['tc', 'qdisc', 'show', 'dev', 'eth1'], capture_output=True, text=True)
        active = 'htb' in result.stdout
        return {'priority_ip': ip, 'active': active}
    except:
        return {'priority_ip': 'unknown', 'active': False}

def get_pihole_stats():
    try:
        # Query Pi-hole FTL database directly (Pi-hole v6 API requires auth)
        result = subprocess.run(
            ['sudo', 'sqlite3', '/etc/pihole/pihole-FTL.db',
             'SELECT COUNT(*), SUM(CASE WHEN status IN (1,4,5,6,7,8,9,10,11) THEN 1 ELSE 0 END) FROM query_storage WHERE timestamp > strftime("%s", "now", "-24 hours");'],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode == 0 and '|' in result.stdout:
            parts = result.stdout.strip().split('|')
            queries = int(parts[0]) if parts[0] else 0
            blocked = int(parts[1]) if parts[1] else 0
            percent = f"{(blocked/queries*100) if queries > 0 else 0:.1f}%"
            return {'queries': f'{queries:,}', 'blocked': f'{blocked:,}', 'percent': percent}
    except:
        pass
    return {'queries': 'N/A', 'blocked': 'N/A', 'percent': 'N/A'}

def get_network_info():
    try:
        result = subprocess.run(['ip', '-4', 'addr'], capture_output=True, text=True)
        ips = {}
        current_if = None
        for line in result.stdout.split('\n'):
            if ': ' in line and not line.startswith(' '):
                current_if = line.split(': ')[1].split('@')[0]
            if 'inet ' in line and current_if:
                ip = line.strip().split()[1].split('/')[0]
                ips[current_if] = ip
        return {'wan': ips.get('eth0', 'N/A'), 'lan': ips.get('eth1', 'N/A'), 'vpn': ips.get('nordvpn', 'N/A')}
    except:
        return {'wan': 'N/A', 'lan': 'N/A', 'vpn': 'N/A'}

def load_mac_db():
    """Load MAC vendor database"""
    try:
        with open('/home/pi/mac_vendors.json', 'r') as f:
            data = json.load(f)
            return {entry['macPrefix'].upper().replace(':', ''): entry['vendorName'] for entry in data}
    except:
        return {}

_mac_db_cache = None

def lookup_mac_vendor(mac_address):
    """Look up vendor from MAC address"""
    global _mac_db_cache
    if _mac_db_cache is None:
        _mac_db_cache = load_mac_db()

    mac_clean = mac_address.upper().replace(':', '').replace('-', '')

    # Try 6-char prefix (OUI)
    prefix = mac_clean[:6]
    if prefix in _mac_db_cache:
        return _mac_db_cache[prefix]

    return "Unknown"

def get_device_icon(vendor):
    """Get icon based on vendor name"""
    vendor_lower = vendor.lower()

    if any(x in vendor_lower for x in ['apple']):
        return '🍎'
    elif any(x in vendor_lower for x in ['samsung']):
        return '📱'
    elif any(x in vendor_lower for x in ['google', 'nest']):
        return '🔍'
    elif any(x in vendor_lower for x in ['amazon', 'ring', 'echo']):
        return '📦'
    elif any(x in vendor_lower for x in ['microsoft', 'xbox']):
        return '🪟'
    elif any(x in vendor_lower for x in ['sony', 'playstation']):
        return '🎮'
    elif any(x in vendor_lower for x in ['nintendo']):
        return '🎮'
    elif any(x in vendor_lower for x in ['intel', 'realtek', 'giga-byte', 'asus', 'msi', 'asrock', 'gigabyte']):
        return '💻'
    elif any(x in vendor_lower for x in ['raspberry']):
        return '🍓'
    elif any(x in vendor_lower for x in ['tp-link', 'netgear', 'ubiquiti', 'cisco', 'eero', 'arris', 'linksys']):
        return '📡'
    elif any(x in vendor_lower for x in ['roku', 'nvidia', 'chromecast']):
        return '📺'
    elif any(x in vendor_lower for x in ['espressif', 'tuya', 'shelly']):
        return '💡'
    elif 'unknown' in vendor_lower:
        return '❓'
    else:
        return '📱'

def get_dhcp_clients():
    try:
        clients = []
        result = subprocess.run(['ip', 'neigh', 'show', 'dev', 'eth1'], capture_output=True, text=True)
        for line in result.stdout.strip().split('\n'):
            if line and 'REACHABLE' in line:
                parts = line.split()
                ip = parts[0]
                mac = parts[2] if len(parts) > 2 else 'unknown'
                vendor = lookup_mac_vendor(mac) if mac != 'unknown' else 'Unknown'
                icon = get_device_icon(vendor)
                clients.append({
                    'ip': ip,
                    'mac': mac,
                    'hostname': ip,
                    'vendor': vendor,
                    'icon': icon
                })
        return clients
    except:
        return []



if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False, threaded=True)
