import os
import json
import time
import uuid
import threading

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

LIBRARY_FILE = os.path.join(DATA_DIR, "library.json")
RESULTS_FILE = os.path.join(DATA_DIR, "results.json")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")

_DB_LOCK = threading.Lock()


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


def get_settings() -> dict:
    default_settings = {
        "user_name": "",
        "role": "Ishtirokchi",
        "theme": "light",
        "default_lang": "uz",
        "primary_ai": "auto",
        "openrouter_model": "google/gemini-2.0-flash-001",
        "gemini_model": "gemini-2.5-flash",
        "groq_model": "llama-3.3-70b-versatile",
        "tg_chat_id": "",
    }
    with _DB_LOCK:
        saved = _read_json(SETTINGS_FILE, {})
        if isinstance(saved, dict):
            for k in ("theme", "default_lang", "primary_ai", "openrouter_model", "gemini_model", "groq_model"):
                if saved.get(k):
                    default_settings[k] = saved[k]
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
                current[k] = str(v).strip()
        _write_json(SETTINGS_FILE, current)
    return get_settings()


def _seed_library_if_empty() -> list:
    items = _read_json(LIBRARY_FILE, None)
    if isinstance(items, list) and len(items) > 0:
        return items
    starter = [
        {
            "id": "lib_starter_01",
            "item_type": "quiz",
            "mode": "classic_test",
            "title": "Umumiy bilimlar va mantiq (Namuna)",
            "topic": "Umumiy bilimlar",
            "difficulty": "orta",
            "language": "uz",
            "payload": {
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
                    }
                ]
            },
            "created_at": int(time.time()),
            "updated_at": int(time.time()),
        }
    ]
    _write_json(LIBRARY_FILE, starter)
    return starter


def list_library(item_type: str = "") -> list:
    with _DB_LOCK:
        items = _seed_library_if_empty()
        if item_type:
            return [x for x in items if x.get("item_type") == item_type]
        return items


def get_library_item(item_id: str):
    with _DB_LOCK:
        items = _seed_library_if_empty()
        for it in items:
            if it.get("id") == item_id:
                return it
    return None


def save_library_item(entry: dict) -> dict:
    with _DB_LOCK:
        items = _seed_library_if_empty()
        now = int(time.time())
        item_id = entry.get("id") or f"lib_{uuid.uuid4().hex[:8]}"
        new_obj = {
            "id": item_id,
            "item_type": entry.get("item_type", "quiz"),
            "mode": entry.get("mode", "classic_test"),
            "title": str(entry.get("title") or entry.get("topic") or "Nomsiz material")[:120],
            "topic": str(entry.get("topic") or "Umumiy")[:120],
            "difficulty": entry.get("difficulty", "orta"),
            "language": entry.get("language", "uz"),
            "payload": entry.get("payload") or {},
            "created_at": entry.get("created_at") or now,
            "updated_at": now,
        }
        replaced = False
        for idx, existing in enumerate(items):
            if existing.get("id") == item_id:
                new_obj["created_at"] = existing.get("created_at", now)
                items[idx] = new_obj
                replaced = True
                break
        if not replaced:
            items.insert(0, new_obj)
        _write_json(LIBRARY_FILE, items[:200])
        return new_obj


def delete_library_item(item_id: str) -> bool:
    with _DB_LOCK:
        items = _seed_library_if_empty()
        filtered = [x for x in items if x.get("id") != item_id]
        if len(filtered) == len(items):
            return False
        _write_json(LIBRARY_FILE, filtered)
        return True


def list_results(limit: int = 50) -> list:
    with _DB_LOCK:
        res = _read_json(RESULTS_FILE, [])
        if not isinstance(res, list):
            return []
        return res[:limit]


def save_result(record: dict) -> dict:
    with _DB_LOCK:
        results = _read_json(RESULTS_FILE, [])
        if not isinstance(results, list):
            results = []
        total = max(1, int(record.get("total", 1)))
        score = max(0, int(record.get("score", 0)))
        pct = round((score / total) * 100, 1) if total else 0.0
        item = {
            "id": f"res_{uuid.uuid4().hex[:8]}",
            "player_name": str(record.get("player_name") or "Foydalanuvchi")[:40],
            "game_type": record.get("game_type", "solo"),
            "mode": record.get("mode", "classic_test"),
            "topic": str(record.get("topic") or "Umumiy")[:100],
            "difficulty": record.get("difficulty", "orta"),
            "score": score,
            "total": total,
            "percentage": min(100.0, pct),
            "mistakes": (record.get("mistakes") or [])[:25],
            "played_at": int(time.time()),
        }
        results.insert(0, item)
        _write_json(RESULTS_FILE, results[:300])
        return item


def get_dashboard_summary() -> dict:
    with _DB_LOCK:
        lib = _seed_library_if_empty()
        results = _read_json(RESULTS_FILE, [])
        if not isinstance(results, list):
            results = []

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
