import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

DB_PATH = os.path.join(DATA_DIR, "app.db")
LIBRARY_FILE = os.path.join(DATA_DIR, "library.json")
RESULTS_FILE = os.path.join(DATA_DIR, "results.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

SESSION_TTL_SEC = 30 * 86400
_DB_LOCK = threading.Lock()


def _conn():
    con = sqlite3.connect(DB_PATH, timeout=15, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with _DB_LOCK:
        with _conn() as con:
            con.executescript(
                """
                PRAGMA journal_mode=WAL;
                PRAGMA foreign_keys=ON;

                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    display_name TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'O‘qituvchi',
                    password_hash TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );

                CREATE TABLE IF NOT EXISTS sessions (
                    token TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                    created_at INTEGER NOT NULL,
                    expires_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_sessions_exp ON sessions(expires_at);

                CREATE TABLE IF NOT EXISTS library_items (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    item_type TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'classic_test',
                    title TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    difficulty TEXT NOT NULL DEFAULT 'orta',
                    language TEXT NOT NULL DEFAULT 'uz',
                    template_id TEXT NOT NULL DEFAULT '',
                    template_name TEXT NOT NULL DEFAULT '',
                    content_hash TEXT NOT NULL DEFAULT '',
                    payload_json TEXT NOT NULL,
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_lib_user_time ON library_items(user_id, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_lib_hash ON library_items(user_id, content_hash);

                CREATE TABLE IF NOT EXISTS results (
                    id TEXT PRIMARY KEY,
                    user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
                    player_name TEXT NOT NULL,
                    game_type TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    difficulty TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    total INTEGER NOT NULL,
                    percentage REAL NOT NULL,
                    mistakes_json TEXT NOT NULL,
                    played_at INTEGER NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_res_user_time ON results(user_id, played_at DESC);
                """
            )


init_db()


def _read_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path: str, data):
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def _normalize_gemini_setting(model: str) -> str:
    m = (model or "").strip()
    low = m.lower()
    if (
        not low
        or low.startswith(("gemini-1.", "gemini-2.0", "gemini-pro", "gemini-flash", "gemini-exp"))
        or "lite" in low
    ):
        return "gemini-2.5-flash"
    return m


def get_settings() -> dict:
    default_settings = {
        "user_name": "",
        "role": "Ishtirokchi",
        "theme": "light",
        "default_lang": "uz",
        "primary_ai": "auto",
        "openrouter_model": "openai/gpt-4o-mini",
        "gemini_model": "gemini-2.5-flash",
        "groq_model": "llama-3.3-70b-versatile",
        "tg_chat_id": "",
    }
    with _DB_LOCK:
        saved = _read_json(SETTINGS_FILE, {})
        if isinstance(saved, dict):
            for k in ("theme", "default_lang", "primary_ai", "openrouter_model", "gemini_model", "groq_model", "tg_chat_id"):
                if saved.get(k):
                    default_settings[k] = saved[k]
        default_settings["gemini_model"] = _normalize_gemini_setting(default_settings.get("gemini_model", ""))
        return default_settings


def update_settings(updates: dict) -> dict:
    with _DB_LOCK:
        current = _read_json(SETTINGS_FILE, {})
        if not isinstance(current, dict):
            current = {}
        allowed = {
            "user_name", "role", "theme", "default_lang",
            "primary_ai", "openrouter_model", "gemini_model",
            "groq_model", "tg_chat_id"
        }
        for k, v in (updates or {}).items():
            if k in allowed and v is not None:
                val = str(v).strip()
                if k == "gemini_model":
                    val = _normalize_gemini_setting(val)
                current[k] = val
        _write_json(SETTINGS_FILE, current)
    return get_settings()


# === AUTH & USER MANAGEMENT (SQLite) ===

def _hash_password(password: str) -> str:
    salt = os.urandom(16)
    iters = 120_000
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return f"pbkdf2_sha256${iters}${salt.hex()}${dk.hex()}"


def _verify_password(password: str, stored: str) -> bool:
    try:
        alg, iters_s, salt_hex, dk_hex = stored.split("$", 3)
        if alg != "pbkdf2_sha256":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(dk_hex)
        got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(iters_s))
        return hmac.compare_digest(got, expected)
    except Exception:
        return False


def _user_dict(row, token: str = "") -> dict:
    d = {
        "id": int(row["id"]),
        "username": row["username"],
        "display_name": row["display_name"],
        "role": row["role"],
        "created_at": int(row["created_at"]),
    }
    if token:
        d["token"] = token
    return d


def _starter_quiz_payload() -> dict:
    return {
        "questions": [
            {
                "q": "O'zbekiston Respublikasining poytaxti qaysi shahar?",
                "options": ["Samarqand", "Toshkent", "Buxoro", "Andijon"],
                "answer": 1,
                "explanation": "Toshkent 1930-yildan beri O'zbekiston poytaxti."
            },
            {
                "q": "2 ning 10-darajasi nechaga teng?",
                "options": ["512", "1000", "1024", "2048"],
                "answer": 2,
                "explanation": "2^10 = 1024 (1 Kilobaytning ikkilik asosi)."
            },
            {
                "q": "Al-Xorazmiy qaysi fan asoschisi hisoblanadi?",
                "options": ["Algebra", "Kimyo", "Botanika", "Geologiya"],
                "answer": 0,
                "explanation": "«Al-Jabr val-Muqobala» asari algebra faniga asos solgan."
            },
        ]
    }


def _seed_starter_for_user(con: sqlite3.Connection, user_id: int):
    now = int(time.time())
    payload = _starter_quiz_payload()
    pjson = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    chash = hashlib.sha256(f"quiz|classic_test|namuna|{pjson}".encode("utf-8")).hexdigest()[:24]
    con.execute(
        """
        INSERT INTO library_items (
            id, user_id, item_type, mode, title, topic, difficulty, language,
            template_id, template_name, content_hash, payload_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            f"lib_{uuid.uuid4().hex[:8]}",
            user_id,
            "quiz",
            "classic_test",
            "Umumiy bilimlar va mantiq (Namuna)",
            "Umumiy bilimlar",
            "orta",
            "uz",
            "",
            "",
            chash,
            pjson,
            now,
            now,
        ),
    )


def register_user(username: str, password: str, display_name: str = "", role: str = "O‘qituvchi") -> tuple:
    raw_u = (username or "").strip().lower()
    clean_u = re.sub(r"[^a-z0-9_.-]", "", raw_u)
    if len(clean_u) < 3 or clean_u != raw_u:
        return None, "Login kamida 3 ta belgi (faqat lotin harf, raqam, _, ., -) bo'lishi kerak."
    if len(clean_u) > 32:
        return None, "Login 32 ta belgidan oshmasligi kerak."
    pwd = str(password or "")
    if len(pwd) < 4:
        return None, "Parol kamida 4 ta belgidan iborat bo'lishi kerak."

    dname = (display_name or "").strip()[:60] or clean_u
    urole = (role or "").strip()[:40] or "O‘qituvchi"
    now = int(time.time())
    pw_hash = _hash_password(pwd)
    token = secrets.token_urlsafe(32)

    with _DB_LOCK:
        with _conn() as con:
            exists = con.execute("SELECT id FROM users WHERE username = ?", (clean_u,)).fetchone()
            if exists:
                return None, "Bu login allaqachon ro'yxatdan o'tgan. Boshqa login tanlang."
            cur = con.execute(
                "INSERT INTO users (username, display_name, role, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                (clean_u, dname, urole, pw_hash, now),
            )
            uid = cur.lastrowid
            con.execute(
                "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token, uid, now, now + SESSION_TTL_SEC),
            )
            _seed_starter_for_user(con, uid)
            row = con.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            return _user_dict(row, token=token), ""


def login_user(username: str, password: str) -> tuple:
    clean_u = (username or "").strip().lower()
    pwd = str(password or "")
    if not clean_u or not pwd:
        return None, "Login va parolni kiriting."

    now = int(time.time())
    with _DB_LOCK:
        with _conn() as con:
            row = con.execute("SELECT * FROM users WHERE username = ?", (clean_u,)).fetchone()
            if not row or not _verify_password(pwd, row["password_hash"]):
                return None, "Login yoki parol noto'g'ri."
            token = secrets.token_urlsafe(32)
            con.execute("DELETE FROM sessions WHERE expires_at < ?", (now,))
            con.execute(
                "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
                (token, int(row["id"]), now, now + SESSION_TTL_SEC),
            )
            return _user_dict(row, token=token), ""


def get_user_by_token(token: str):
    tok = (token or "").strip()
    if not tok:
        return None
    now = int(time.time())
    with _DB_LOCK:
        with _conn() as con:
            row = con.execute(
                """
                SELECT u.* FROM sessions s
                JOIN users u ON u.id = s.user_id
                WHERE s.token = ? AND s.expires_at > ?
                """,
                (tok, now),
            ).fetchone()
            return _user_dict(row) if row else None


def logout_token(token: str):
    tok = (token or "").strip()
    if not tok:
        return
    with _DB_LOCK:
        with _conn() as con:
            con.execute("DELETE FROM sessions WHERE token = ?", (tok,))


# === LIBRARY (USER-SCOPED SQLITE) ===

def _row_to_library_dict(row) -> dict:
    try:
        payload = json.loads(row["payload_json"]) if row["payload_json"] else {}
    except Exception:
        payload = {}
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "item_type": row["item_type"],
        "mode": row["mode"],
        "title": row["title"],
        "topic": row["topic"],
        "difficulty": row["difficulty"],
        "language": row["language"],
        "template_id": row["template_id"] or "",
        "template_name": row["template_name"] or "",
        "payload": payload,
        "created_at": int(row["created_at"]),
        "updated_at": int(row["updated_at"]),
    }


def list_library(item_type: str = "", user_id: int = None) -> list:
    if user_id is None:
        return []
    with _DB_LOCK:
        with _conn() as con:
            if item_type:
                rows = con.execute(
                    "SELECT * FROM library_items WHERE user_id = ? AND item_type = ? ORDER BY updated_at DESC LIMIT 200",
                    (int(user_id), item_type),
                ).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM library_items WHERE user_id = ? ORDER BY updated_at DESC LIMIT 200",
                    (int(user_id),),
                ).fetchall()
            return [_row_to_library_dict(r) for r in rows]


def get_library_item(item_id: str, user_id: int = None):
    if not item_id or user_id is None:
        return None
    with _DB_LOCK:
        with _conn() as con:
            row = con.execute(
                "SELECT * FROM library_items WHERE id = ? AND user_id = ?",
                (str(item_id), int(user_id)),
            ).fetchone()
            return _row_to_library_dict(row) if row else None


def save_library_item(entry: dict, user_id: int = None, deduplicate: bool = False) -> dict:
    now = int(time.time())
    item_type = str(entry.get("item_type") or "quiz")
    mode = str(entry.get("mode") or "classic_test")
    title = str(entry.get("title") or entry.get("topic") or "Nomsiz material")[:120]
    topic = str(entry.get("topic") or "Umumiy")[:120]
    difficulty = str(entry.get("difficulty") or "orta")
    language = str(entry.get("language") or "uz")
    template_id = str(entry.get("template_id") or "").strip()[:32]
    template_name = str(entry.get("template_name") or "").strip()[:80]
    payload = entry.get("payload") or {}
    payload_json = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    chash = hashlib.sha256(
        f"{item_type}|{mode}|{title.lower()}|{payload_json}".encode("utf-8")
    ).hexdigest()[:24]

    explicit_id = str(entry.get("id") or "").strip()

    with _DB_LOCK:
        with _conn() as con:
            existing = None
            if explicit_id:
                if user_id is not None:
                    existing = con.execute(
                        "SELECT * FROM library_items WHERE id = ? AND user_id = ?",
                        (explicit_id, int(user_id)),
                    ).fetchone()
                else:
                    existing = con.execute(
                        "SELECT * FROM library_items WHERE id = ? AND user_id IS NULL",
                        (explicit_id,),
                    ).fetchone()
            elif deduplicate:
                if user_id is not None:
                    existing = con.execute(
                        "SELECT * FROM library_items WHERE user_id = ? AND content_hash = ? ORDER BY updated_at DESC LIMIT 1",
                        (int(user_id), chash),
                    ).fetchone()
                else:
                    existing = con.execute(
                        "SELECT * FROM library_items WHERE user_id IS NULL AND content_hash = ? ORDER BY updated_at DESC LIMIT 1",
                        (chash,),
                    ).fetchone()

            if existing:
                item_id = existing["id"]
                created_at = int(existing["created_at"])
                con.execute(
                    """
                    UPDATE library_items
                    SET item_type = ?, mode = ?, title = ?, topic = ?, difficulty = ?,
                        language = ?, template_id = ?, template_name = ?, content_hash = ?,
                        payload_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        item_type, mode, title, topic, difficulty, language,
                        template_id, template_name, chash, payload_json, now, item_id,
                    ),
                )
            else:
                item_id = explicit_id or f"lib_{uuid.uuid4().hex[:8]}"
                created_at = int(entry.get("created_at") or now)
                con.execute(
                    """
                    INSERT INTO library_items (
                        id, user_id, item_type, mode, title, topic, difficulty, language,
                        template_id, template_name, content_hash, payload_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item_id,
                        int(user_id) if user_id is not None else None,
                        item_type, mode, title, topic, difficulty, language,
                        template_id, template_name, chash, payload_json, created_at, now,
                    ),
                )

            row = con.execute("SELECT * FROM library_items WHERE id = ?", (item_id,)).fetchone()
            return _row_to_library_dict(row)


def delete_library_item(item_id: str, user_id: int = None) -> bool:
    if not item_id or user_id is None:
        return False
    with _DB_LOCK:
        with _conn() as con:
            cur = con.execute(
                "DELETE FROM library_items WHERE id = ? AND user_id = ?",
                (str(item_id), int(user_id)),
            )
            return cur.rowcount > 0


# === RESULTS (USER-SCOPED + GUEST SAFE) ===

def _row_to_result_dict(row) -> dict:
    try:
        mistakes = json.loads(row["mistakes_json"]) if row["mistakes_json"] else []
    except Exception:
        mistakes = []
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "player_name": row["player_name"],
        "game_type": row["game_type"],
        "mode": row["mode"],
        "topic": row["topic"],
        "difficulty": row["difficulty"],
        "score": int(row["score"]),
        "total": int(row["total"]),
        "percentage": float(row["percentage"]),
        "mistakes": mistakes,
        "played_at": int(row["played_at"]),
    }


def list_results(limit: int = 50, user_id: int = None) -> list:
    if user_id is None:
        return []
    with _DB_LOCK:
        with _conn() as con:
            rows = con.execute(
                "SELECT * FROM results WHERE user_id = ? ORDER BY played_at DESC LIMIT ?",
                (int(user_id), max(1, int(limit or 50))),
            ).fetchall()
            return [_row_to_result_dict(r) for r in rows]


def save_result(record: dict, user_id: int = None) -> dict:
    total = max(1, int(record.get("total", 1)))
    score = max(0, int(record.get("score", 0)))
    pct = min(100.0, round((score / total) * 100, 1) if total else 0.0)
    rid = f"res_{uuid.uuid4().hex[:8]}"
    now = int(time.time())
    player_name = str(record.get("player_name") or "Foydalanuvchi")[:40]
    game_type = str(record.get("game_type") or "solo")
    mode = str(record.get("mode") or "classic_test")
    topic = str(record.get("topic") or "Umumiy")[:100]
    difficulty = str(record.get("difficulty") or "orta")
    mistakes = (record.get("mistakes") or [])[:25]
    mistakes_json = json.dumps(mistakes, ensure_ascii=False)

    with _DB_LOCK:
        with _conn() as con:
            con.execute(
                """
                INSERT INTO results (
                    id, user_id, player_name, game_type, mode, topic, difficulty,
                    score, total, percentage, mistakes_json, played_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    int(user_id) if user_id is not None else None,
                    player_name, game_type, mode, topic, difficulty,
                    score, total, pct, mistakes_json, now,
                ),
            )
            row = con.execute("SELECT * FROM results WHERE id = ?", (rid,)).fetchone()
            return _row_to_result_dict(row)


def get_dashboard_summary(user_id: int = None) -> dict:
    if user_id is None:
        return {
            "total_games": 0,
            "avg_percentage": 0.0,
            "saved_quizzes": 0,
            "saved_slides": 0,
            "recent_results": [],
            "recent_library": [],
        }

    with _DB_LOCK:
        with _conn() as con:
            uid = int(user_id)
            lib_rows = con.execute(
                "SELECT * FROM library_items WHERE user_id = ? ORDER BY updated_at DESC LIMIT 200",
                (uid,),
            ).fetchall()
            res_rows = con.execute(
                "SELECT * FROM results WHERE user_id = ? ORDER BY played_at DESC LIMIT 100",
                (uid,),
            ).fetchall()

    lib = [_row_to_library_dict(r) for r in lib_rows]
    results = [_row_to_result_dict(r) for r in res_rows]
    quiz_count = sum(1 for x in lib if x.get("item_type") == "quiz")
    slide_count = sum(1 for x in lib if x.get("item_type") == "slides")
    games_count = len(results)
    avg_pct = (
        round(sum(float(r.get("percentage", 0)) for r in results) / games_count, 1)
        if games_count
        else 0.0
    )
    return {
        "total_games": games_count,
        "avg_percentage": avg_pct,
        "saved_quizzes": quiz_count,
        "saved_slides": slide_count,
        "recent_results": results[:6],
        "recent_library": lib[:5],
    }
