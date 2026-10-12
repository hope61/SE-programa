"""Tiny privacy-friendly visit counter.

Stores no raw IP addresses and no raw User-Agent. Each visit is: time, page,
coarse device/browser class, a salted hash of a random id the browser generates
for itself (unique browsers), and a salted hash of the IP (unique IPs).
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo

TZ = ZoneInfo(os.environ.get("STATS_TZ", "Europe/Sofia"))
DB_PATH = os.environ.get("STATS_DB", "/data/stats.db")
PAGES = {"/": "/", "/index.html": "/", "/resources.html": "/resources.html"}
BOT_RE = re.compile(r"bot|crawl|spider|slurp|curl|wget|python|httpclient|headless|preview", re.I)
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")

COOLDOWN = 5          # seconds: same visitor can't add a hit more often than this
HOURLY_CAP = 5000     # total rows accepted per hour, whatever the source
IP_HOURLY_CAP = 600   # rows accepted per hour per hashed IP (campus NATs share IPs)
STATS_TTL = 5         # seconds the /api/stats result is cached

lock = threading.Lock()
last_seen = {}        # (visitor hash, page) -> last accepted time
ip_counts = {}        # ip hash -> rows accepted this hour
cache_lock = threading.Lock()
window = {"hour": 0, "n": 0}
cache = {"t": 0, "v": None}
db = sqlite3.connect(DB_PATH, check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT)")
db.execute(
    "CREATE TABLE IF NOT EXISTS hits (ts INTEGER, day TEXT, hour INTEGER, page TEXT,"
    " vid TEXT, device TEXT, browser TEXT)"
)
if "ip" not in [r[1] for r in db.execute("PRAGMA table_info(hits)")]:
    db.execute("ALTER TABLE hits ADD COLUMN ip TEXT")
db.execute("CREATE INDEX IF NOT EXISTS hits_day ON hits(day)")
row = db.execute("SELECT v FROM meta WHERE k='salt'").fetchone()
if row:
    SALT = row[0]
else:
    SALT = secrets.token_hex(16)
    db.execute("INSERT INTO meta VALUES ('salt', ?)", (SALT,))
db.commit()
# Key for IP hashing: from the environment when set, so a copy of the DB alone
# does not allow brute-forcing the small IPv4 space.
IP_KEY = (os.environ.get("STATS_SECRET") or SALT).encode()


def device_of(ua):
    if re.search(r"iPad|Tablet", ua):
        return "tablet"
    if re.search(r"Mobi|Android|iPhone", ua):
        return "mobile"
    return "desktop"


def browser_of(ua):
    for name, pat in (("Edge", "Edg"), ("Firefox", "Firefox|FxiOS"), ("Chrome", "Chrome|CriOS"), ("Safari", "Safari")):
        if re.search(pat, ua):
            return name
    return "Other"


def record(vid, path, ua, ip=""):
    page = PAGES.get(path)
    if not page or not ID_RE.match(vid or "") or BOT_RE.search(ua):
        return
    now = datetime.now(TZ)
    h = hashlib.sha256((SALT + vid).encode()).hexdigest()[:16]
    iph = hashlib.pbkdf2_hmac("sha256", ip.encode(), IP_KEY, 100_000).hex()[:16] if ip else None
    with lock:
        t = time.time()
        hour = int(t // 3600)
        if window["hour"] != hour:
            window.update(hour=hour, n=0)
            ip_counts.clear()
            for k in [k for k, v in last_seen.items() if t - v > 3600]:
                del last_seen[k]
        key = (h, page)
        if t - last_seen.get(key, 0) < COOLDOWN:
            return
        if window["n"] >= HOURLY_CAP or (iph and ip_counts.get(iph, 0) >= IP_HOURLY_CAP):
            return
        window["n"] += 1
        if iph:
            ip_counts[iph] = ip_counts.get(iph, 0) + 1
        last_seen[key] = t
        db.execute(
            "INSERT INTO hits VALUES (?,?,?,?,?,?,?,?)",
            (int(now.timestamp()), now.strftime("%Y-%m-%d"), now.hour, page, h, device_of(ua), browser_of(ua), iph),
        )
        db.commit()


def counts(q, args=()):
    return {k: v for k, v in db.execute(q, args)}


def stats():
    with cache_lock:
        if time.time() - cache["t"] < STATS_TTL and cache["v"]:
            return cache["v"]
        cache["v"] = _stats()
        cache["t"] = time.time()
        return cache["v"]


def _stats():
    now = datetime.now(TZ)
    today = now.strftime("%Y-%m-%d")
    d7 = (now - timedelta(days=6)).strftime("%Y-%m-%d")
    d30 = (now - timedelta(days=29)).strftime("%Y-%m-%d")
    one = lambda q, a=(): db.execute(q, a).fetchone()[0]
    with lock:
        daily = {d: (v, u) for d, v, u in db.execute(
            "SELECT day, COUNT(*), COUNT(DISTINCT vid) FROM hits WHERE day>=? GROUP BY day", (d30,))}
        days = []
        for i in range(29, -1, -1):
            d = (now - timedelta(days=i)).strftime("%Y-%m-%d")
            v, u = daily.get(d, (0, 0))
            days.append({"day": d, "views": v, "unique": u})
        hours = counts("SELECT hour, COUNT(*) FROM hits WHERE day>=? GROUP BY hour", (d30,))
        return {
            "total_views": one("SELECT COUNT(*) FROM hits"),
            "unique_total": one("SELECT COUNT(DISTINCT vid) FROM hits"),
            "ip_total": one("SELECT COUNT(DISTINCT ip) FROM hits"),
            "today_ip": one("SELECT COUNT(DISTINCT ip) FROM hits WHERE day=?", (today,)),
            "week_ip": one("SELECT COUNT(DISTINCT ip) FROM hits WHERE day>=?", (d7,)),
            "today_views": one("SELECT COUNT(*) FROM hits WHERE day=?", (today,)),
            "today_unique": one("SELECT COUNT(DISTINCT vid) FROM hits WHERE day=?", (today,)),
            "week_views": one("SELECT COUNT(*) FROM hits WHERE day>=?", (d7,)),
            "week_unique": one("SELECT COUNT(DISTINCT vid) FROM hits WHERE day>=?", (d7,)),
            "returning": one("SELECT COUNT(*) FROM (SELECT vid FROM hits GROUP BY vid HAVING COUNT(DISTINCT day)>1)"),
            "tracking_since": one("SELECT MIN(day) FROM hits"),
            "days": days,
            "hours": [hours.get(h, 0) for h in range(24)],
            "pages": counts("SELECT page, COUNT(*) FROM hits GROUP BY page"),
            "devices": counts("SELECT device, COUNT(*) FROM hits GROUP BY device"),
            "browsers": counts("SELECT browser, COUNT(*) FROM hits GROUP BY browser"),
            "tz": str(TZ),
            "now_hour": now.hour,
        }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/stats":
            self._send(200, json.dumps(stats()).encode())
        else:
            self._send(404)

    def do_POST(self):
        if self.path != "/api/hit":
            return self._send(404)
        try:
            n = min(int(self.headers.get("Content-Length", 0)), 1024)
            data = json.loads(self.rfile.read(n) or b"{}")
            record(str(data.get("id", "")), str(data.get("path", "")), self.headers.get("User-Agent", ""), self.headers.get("X-Real-IP", ""))
        except Exception:
            pass
        self._send(204)

    def log_message(self, *a):  # no request logging: nothing identifying hits the logs
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
