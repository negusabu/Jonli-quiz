import hashlib
import hmac
import json
import os
import sqlite3
import time
import urllib.parse
import urllib.request

DB_PATH = os.getenv("MONITOR_DB_PATH", "monitoring.db")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_SECRET = os.getenv("ADMIN_MONITOR_KEY", "").strip()
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()
ACTIVE_WINDOW_SEC = 180


def _conn():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with _conn() as con:
        con.executescript("""
        PRAGMA journal_mode=WAL;

        CREATE TABLE IF NOT EXISTS tg_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            update_id INTEGER UNIQUE,
            direction TEXT NOT NULL,
            chat_id INTEGER NOT NULL,
            sender_id INTEGER,
            username TEXT DEFAULT '',
            full_name TEXT DEFAULT '',
            text TEXT DEFAULT '',
            media_type TEXT DEFAULT '',
            file_id TEXT DEFAULT '',
            file_name TEXT DEFAULT '',
            created_at INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_tg_chat_time ON tg_messages(chat_id, created_at DESC);

        CREATE TABLE IF NOT EXISTS page_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            visitor_id TEXT NOT NULL,
            user_name TEXT DEFAULT '',
            room_id TEXT DEFAULT '',
            path TEXT NOT NULL,
            event_type TEXT NOT NULL,
            device TEXT DEFAULT 'desktop',
            browser TEXT DEFAULT 'other',
            created_at INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_ev_time ON page_events(created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_ev_visitor ON page_events(visitor_id, created_at DESC);
        """)


def require_admin(headers) -> bool:
    if not ADMIN_SECRET:
        return False
    token = (headers.get("X-Admin-Key") or "").strip()
    if not token:
        auth = (headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            token = auth[7:].strip()
    return hmac.compare_digest(token, ADMIN_SECRET)


def verify_webhook(headers) -> bool:
    if not WEBHOOK_SECRET:
        return True
    got = (headers.get("X-Telegram-Bot-Api-Secret-Token") or "").strip()
    return hmac.compare_digest(got, WEBHOOK_SECRET)


def parse_ua(ua: str) -> tuple[str, str]:
    s = (ua or "").lower()
    if any(k in s for k in ("ipad", "tablet")):
        device = "tablet"
    elif any(k in s for k in ("mobi", "android", "iphone")):
        device = "mobile"
    else:
        device = "desktop"

    if "edg/" in s:
        browser = "Edge"
    elif "opr/" in s or "opera" in s:
        browser = "Opera"
    elif "chrome/" in s and "chromium" not in s:
        browser = "Chrome"
    elif "firefox/" in s:
        browser = "Firefox"
    elif "safari/" in s and "chrome/" not in s:
        browser = "Safari"
    else:
        browser = "Other"
    return device, browser


def _extract_media(msg: dict) -> tuple[str, str, str]:
    if msg.get("photo"):
        return "photo", msg["photo"][-1].get("file_id", ""), "photo.jpg"
    for kind in ("video", "document", "voice", "audio"):
        item = msg.get(kind)
        if isinstance(item, dict) and item.get("file_id"):
            return kind, item["file_id"], item.get("file_name") or f"{kind}.bin"
    return "", "", ""


def record_telegram_update(update: dict) -> dict | None:
    msg = update.get("message") or update.get("edited_message")
    if not isinstance(msg, dict):
        return None
    chat = msg.get("chat") or {}
    sender = msg.get("from") or {}
    chat_id = chat.get("id")
    if chat_id is None:
        return None

    full_name = " ".join(
        p for p in (sender.get("first_name", ""), sender.get("last_name", "")) if p
    ).strip()
    media_type, file_id, file_name = _extract_media(msg)
    text = msg.get("text") or msg.get("caption") or ""
    ts = int(msg.get("date") or time.time())

    with _conn() as con:
        con.execute("""
            INSERT OR IGNORE INTO tg_messages
            (update_id, direction, chat_id, sender_id, username, full_name, text, media_type, file_id, file_name, created_at)
            VALUES (?, 'in', ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            update.get("update_id"),
            int(chat_id),
            sender.get("id"),
            sender.get("username") or "",
            full_name,
            text,
            media_type,
            file_id,
            file_name,
            ts,
        ))
    return {"chat_id": int(chat_id), "text": text, "media_type": media_type, "created_at": ts}


def tg_api(method: str, payload: dict) -> dict:
    if not BOT_TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN sozlanmagan")
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_admin_reply(chat_id: int, text: str) -> dict:
    clean = (text or "").strip()
    if not clean:
        raise ValueError("Javob matni bo'sh")
    res = tg_api("sendMessage", {"chat_id": int(chat_id), "text": clean})
    ts = int(time.time())
    with _conn() as con:
        con.execute("""
            INSERT INTO tg_messages
            (update_id, direction, chat_id, sender_id, username, full_name, text, media_type, file_id, file_name, created_at)
            VALUES (NULL, 'out', ?, 0, 'admin', 'Admin', ?, '', '', '', ?)
        """, (int(chat_id), clean, ts))
    return res


def fetch_tg_media(file_id: str) -> tuple[bytes, str]:
    meta = tg_api("getFile", {"file_id": file_id})
    file_path = (meta.get("result") or {}).get("file_path")
    if not file_path:
        raise FileNotFoundError("Telegram file_path topilmadi")
    url = f"https://api.telegram.org/file/bot{BOT_TOKEN}/{urllib.parse.quote(file_path)}"
    with urllib.request.urlopen(url, timeout=20) as resp:
        ctype = resp.headers.get("Content-Type") or "application/octet-stream"
        return resp.read(), ctype


def record_visit(body: dict, user_agent: str):
    if not body.get("consent"):
        return
    vid = (body.get("visitor_id") or "").strip()[:64]
    if not vid:
        return
    vid_hash = hashlib.sha256(f"{ADMIN_SECRET}:{vid}".encode("utf-8")).hexdigest()[:24]
    path = (body.get("path") or "/").strip()[:120]
    ev = body.get("event_type") if body.get("event_type") in ("view", "ping", "action") else "view"
    user_name = (body.get("user_name") or "").strip()[:60]
    if user_name.lower() in ("kirish / ismingiz", "mehmon"):
        user_name = ""
    room_id = (body.get("room_id") or "").strip()[:24]
    device, browser = parse_ua(user_agent)

    with _conn() as con:
        con.execute("""
            INSERT INTO page_events (visitor_id, user_name, room_id, path, event_type, device, browser, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (vid_hash, user_name, room_id, path, ev, device, browser, int(time.time())))


def get_dashboard(query: str = "", media_only: bool = False, days: int = 7) -> dict:
    now = int(time.time())
    d1, d7, d30 = now - 86400, now - 7 * 86400, now - 30 * 86400
    since = now - max(1, min(30, int(days or 7))) * 86400

    with _conn() as con:
        active_now = con.execute(
            "SELECT COUNT(DISTINCT visitor_id) FROM page_events WHERE created_at >= ?",
            (now - ACTIVE_WINDOW_SEC,),
        ).fetchone()[0]

        def _window_stats(start_ts: int) -> dict:
            row = con.execute("""
                SELECT
                    COUNT(CASE WHEN event_type = 'view' THEN 1 END) AS views,
                    COUNT(DISTINCT visitor_id) AS uniques
                FROM page_events WHERE created_at >= ?
            """, (start_ts,)).fetchone()
            return {"views": row["views"] or 0, "uniques": row["uniques"] or 0}

        returning = con.execute("""
            SELECT COUNT(*) FROM (
                SELECT visitor_id
                FROM page_events
                WHERE created_at >= ?
                GROUP BY visitor_id
                HAVING COUNT(DISTINCT date(created_at, 'unixepoch')) > 1
            )
        """, (d30,)).fetchone()[0]

        top_pages = [
            dict(r) for r in con.execute("""
                SELECT path, COUNT(*) AS views, COUNT(DISTINCT visitor_id) AS uniques
                FROM page_events
                WHERE created_at >= ? AND event_type = 'view'
                GROUP BY path ORDER BY views DESC LIMIT 10
            """, (since,)).fetchall()
        ]

        devices = [
            dict(r) for r in con.execute("""
                SELECT device, COUNT(DISTINCT visitor_id) AS count
                FROM page_events WHERE created_at >= ?
                GROUP BY device ORDER BY count DESC
            """, (since,)).fetchall()
        ]

        browsers = [
            dict(r) for r in con.execute("""
                SELECT browser, COUNT(DISTINCT visitor_id) AS count
                FROM page_events WHERE created_at >= ?
                GROUP BY browser ORDER BY count DESC
            """, (since,)).fetchall()
        ]

        daily_series = [
            dict(r) for r in con.execute("""
                SELECT
                    date(created_at, 'unixepoch') AS day,
                    COUNT(CASE WHEN event_type = 'view' THEN 1 END) AS views,
                    COUNT(DISTINCT visitor_id) AS uniques
                FROM page_events
                WHERE created_at >= ?
                GROUP BY day ORDER BY day ASC
            """, (since,)).fetchall()
        ]

        signed_users = [
            dict(r) for r in con.execute("""
                SELECT user_name, MAX(room_id) AS room_id, COUNT(*) AS events, MAX(created_at) AS last_seen
                FROM page_events
                WHERE created_at >= ? AND user_name != ''
                GROUP BY user_name ORDER BY last_seen DESC LIMIT 25
            """, (since,)).fetchall()
        ]

        sql = "SELECT * FROM tg_messages WHERE 1=1"
        params = []
        if media_only:
            sql += " AND media_type != ''"
        if query.strip():
            like = f"%{query.strip()}%"
            sql += " AND (text LIKE ? OR username LIKE ? OR full_name LIKE ? OR CAST(chat_id AS TEXT) LIKE ?)"
            params.extend([like, like, like, like])
        sql += " ORDER BY created_at DESC, id DESC LIMIT 100"
        messages = [dict(r) for r in con.execute(sql, params).fetchall()]

    return {
        "ok": True,
        "server_time": now,
        "active_now": active_now,
        "day": _window_stats(d1),
        "week": _window_stats(d7),
        "month": _window_stats(d30),
        "returning_30d": returning,
        "top_pages": top_pages,
        "devices": devices,
        "browsers": browsers,
        "daily_series": daily_series,
        "signed_users": signed_users,
        "messages": messages,
    }
