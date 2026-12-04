import os
import re
import json
import time
import uuid
import random
import threading
import urllib.request
import urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

from storage_manager import (
    get_settings,
    update_settings,
    list_library,
    get_library_item,
    save_library_item,
    delete_library_item,
    list_results,
    save_result,
    get_dashboard_summary,
)
from ai_engine import (
    get_ai_status,
    generate_quiz_content,
    generate_slides_content,
)
from pptx_builder import (
    build_pptx_bytes,
    build_slides_print_html,
)

PORT = int(os.environ.get("PORT", 10000))
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

VALID_MODES = [
    "jeopardy",
    "millionaire",
    "auction",
    "bomb",
    "kahoot",
    "classic_test",
    "slides",
]

ROOMS = {}
ROOMS_LOCK = threading.Lock()
LAST_TG_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()


def build_default_jeopardy() -> dict:
    return {
        "categories": [
            {
                "title": "Umumiy Bilim",
                "questions": [
                    {"points": 100, "q": "O'zbekiston Respublikasining poytaxti qaysi shahar?", "options": ["Samarqand", "Toshkent", "Buxoro", "Andijon"], "answer": "Toshkent", "explanation": "Toshkent O'zbekistonning poytaxti.", "used": False},
                    {"points": 200, "q": "Quyosh sistemasidagi eng katta sayyora qaysi?", "options": ["Mars", "Saturn", "Yupiter", "Neptun"], "answer": "Yupiter", "explanation": "Yupiter massasi barcha sayyoralar yig'indisidan katta.", "used": False},
                    {"points": 300, "q": "Inson tanasidagi eng katta organ qaysi?", "options": ["Jigar", "Teri", "O'pka", "Yurak"], "answer": "Teri", "explanation": "Teri tana yuzasini qoplaydigan eng katta organ.", "used": False},
                    {"points": 400, "q": "Dunyodagi eng uzun daryo qaysi?", "options": ["Amazonka", "Nil", "Yanszi", "Missisipi"], "answer": "Nil", "explanation": "Nil daryosi Afrikada joylashgan.", "used": False},
                    {"points": 500, "q": "Bir bayt necha bitdan iborat?", "options": ["4 bit", "8 bit", "16 bit", "32 bit"], "answer": "8 bit", "explanation": "1 bayt = 8 bit.", "used": False},
                ],
            },
            {
                "title": "Matematika va Mantiq",
                "questions": [
                    {"points": 100, "q": "15 ning kvadrati nechaga teng?", "options": ["215", "225", "235", "245"], "answer": "225", "explanation": "15 × 15 = 225.", "used": False},
                    {"points": 200, "q": "Uchburchakning ichki burchaklari yig'indisi necha gradus?", "options": ["90°", "180°", "270°", "360°"], "answer": "180°", "explanation": "Yevklid geometriyasida 180°.", "used": False},
                    {"points": 300, "q": "Eng kichik tub son qaysi?", "options": ["0", "1", "2", "3"], "answer": "2", "explanation": "2 yagona juft tub son.", "used": False},
                    {"points": 400, "q": "2 ning 10-darajasi nechaga teng?", "options": ["512", "1000", "1024", "2048"], "answer": "1024", "explanation": "2^10 = 1024.", "used": False},
                    {"points": 500, "q": "Pi (π) sonining dastlabki uchta raqami qaysi?", "options": ["3.12", "3.14", "3.16", "3.18"], "answer": "3.14", "explanation": "π ≈ 3.14159...", "used": False},
                ],
            },
            {
                "title": "Texnologiya",
                "questions": [
                    {"points": 100, "q": "Python dasturlash tilini kim yaratgan?", "options": ["Guido van Rossum", "Elon Musk", "Bill Gates", "Linus Torvalds"], "answer": "Guido van Rossum", "explanation": "1991-yilda Guido van Rossum yaratgan.", "used": False},
                    {"points": 200, "q": "HTML nima uchun ishlatiladi?", "options": ["Ma'lumotlar bazasi", "Veb-sahifa tuzilmasi", "Video montaj", "Antivirus"], "answer": "Veb-sahifa tuzilmasi", "explanation": "HyperText Markup Language.", "used": False},
                    {"points": 300, "q": "CPU nimaning qisqartmasi?", "options": ["Central Processing Unit", "Computer Personal Unit", "Control Program Utility", "Central Power Unit"], "answer": "Central Processing Unit", "explanation": "Markaziy protsessor.", "used": False},
                    {"points": 400, "q": "Git tizimida o'zgarishlarni serverga yuborish buyrug'i qaysi?", "options": ["git pull", "git push", "git clone", "git init"], "answer": "git push", "explanation": "git push masofaviy omborga yuklaydi.", "used": False},
                    {"points": 500, "q": "HTTP 404 xatosi nimani anglatadi?", "options": ["Server xatosi", "Sahifa topilmadi", "Ruxsat yo'q", "So'rov muvaffaqiyatli"], "answer": "Sahifa topilmadi", "explanation": "404 Not Found.", "used": False},
                ],
            },
            {
                "title": "Tarix va Madaniyat",
                "questions": [
                    {"points": 100, "q": "Alisher Navoiy qaysi shaharda tug'ilgan?", "options": ["Samarqand", "Hirot", "Buxoro", "Toshkent"], "answer": "Hirot", "explanation": "1441-yil Hirotda tug'ilgan.", "used": False},
                    {"points": 200, "q": "Mirzo Ulug'bek rasadxonasi qaysi shaharda joylashgan?", "options": ["Xiva", "Samarqand", "Shahrisabz", "Termiz"], "answer": "Samarqand", "explanation": "Samarqandda 1420-yillarda qurilgan.", "used": False},
                    {"points": 300, "q": "«Al-Jabr val-Muqobala» asarining muallifi kim?", "options": ["Ibn Sino", "Al-Xorazmiy", "Beruniy", "Forobiy"], "answer": "Al-Xorazmiy", "explanation": "Muhammad ibn Muso al-Xorazmiy.", "used": False},
                    {"points": 400, "q": "Buyuk Ipak yo'li qaysi hududlarni bog'lagan?", "options": ["Xitoy va Yevropa", "Amerika va Afrika", "Avstraliya va Osiyo", "Faqat Markaziy Osiyo"], "answer": "Xitoy va Yevropa", "explanation": "Sharq va G'arb savdo yo'li.", "used": False},
                    {"points": 500, "q": "Ibn Sinoning mashhur tibbiy asari qanday nomlanadi?", "options": ["Tib qonunlari", "Qutadg'u bilig", "Boburnoma", "Devonu lug'otit turk"], "answer": "Tib qonunlari", "explanation": "Al-Qonun fit-Tibb.", "used": False},
                ],
            },
        ]
    }


def create_room_state(room_id: str) -> dict:
    return {
        "room_id": room_id,
        "mode": "jeopardy",
        "topic": "Umumiy Bilimlar",
        "teams": [
            {"name": "1-jamoa", "score": 0},
            {"name": "2-jamoa", "score": 0},
            {"name": "3-jamoa", "score": 0},
            {"name": "4-jamoa", "score": 0},
        ],
        "players": {},
        "data": build_default_jeopardy(),
        "slides_deck": [],
        "slides_topic": "Yalpi talab va yalpi taklif",
        "active": {
            "cat_idx": None,
            "q_idx": None,
            "q_index": 0,
            "slide_index": 0,
            "show_answer": False,
            "test_started": False,
            "time_limit": 20,
            "total_minutes": 15,
            "timer_end": 0,
            "last_provider": "Tayyor baza",
        },
        "updated_at": time.time(),
    }


def get_room(room_id: str) -> dict:
    rid = re.sub(r"[^0-9A-Za-z]", "", str(room_id or "6578"))[:8] or "6578"
    with ROOMS_LOCK:
        if rid not in ROOMS:
            ROOMS[rid] = create_room_state(rid)
        return ROOMS[rid]


get_room("6578")


def tg_request(method: str, payload: dict) -> dict:
    if not TELEGRAM_BOT_TOKEN:
        return {"ok": False, "description": "TELEGRAM_BOT_TOKEN sozlanmagan"}
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def tg_send_file(chat_id: str, filename: str, file_bytes: bytes, caption: str = "") -> dict:
    if not TELEGRAM_BOT_TOKEN:
        return {"ok": False, "description": "TELEGRAM_BOT_TOKEN sozlanmagan"}
    boundary = f"----JeoQuizBoundary{uuid.uuid4().hex}"
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat_id}\r\n'.encode("utf-8"),
        f'--{boundary}\r\nContent-Disposition: form-data; name="caption"\r\n\r\n{caption}\r\n'.encode("utf-8"),
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="document"; filename="{filename}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8")
        + file_bytes
        + f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def resolve_tg_chat_id(provided_id: str) -> str:
    global LAST_TG_CHAT_ID
    cid = (provided_id or "").strip()
    if cid:
        LAST_TG_CHAT_ID = cid
        return cid
    saved_cid = get_settings().get("tg_chat_id", "").strip()
    if saved_cid:
        LAST_TG_CHAT_ID = saved_cid
        return saved_cid
    if LAST_TG_CHAT_ID:
        return LAST_TG_CHAT_ID
    try:
        res = tg_request("getUpdates", {"limit": 10})
        for upd in reversed(res.get("result", [])):
            msg = upd.get("message") or upd.get("channel_post") or {}
            chat = msg.get("chat") or {}
            if chat.get("id"):
                LAST_TG_CHAT_ID = str(chat["id"])
                return LAST_TG_CHAT_ID
    except Exception:
        pass
    return ""


def telegram_bot_poller():
    global LAST_TG_CHAT_ID
    if not TELEGRAM_BOT_TOKEN:
        return
    offset = 0
    while True:
        try:
            res = tg_request("getUpdates", {"offset": offset, "timeout": 20})
            for upd in res.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat_id = str(msg.get("chat", {}).get("id", ""))
                text = (msg.get("text") or "").strip()
                if not chat_id or not text:
                    continue
                LAST_TG_CHAT_ID = chat_id
                if text.startswith("/start"):
                    tg_request(
                        "sendMessage",
                        {
                            "chat_id": chat_id,
                            "text": (
                                f"⚡ Jeo Quiz EdTech Platformasi!\n"
                                f"Sizning Chat ID: {chat_id}\n\n"
                                f"Platforma: https://jeopardy-viym.onrender.com\n"
                                f"Xona ma'lumoti uchun: /room 6578"
                            ),
                        },
                    )
                elif text.startswith("/room"):
                    parts = text.split()
                    rid = parts[1] if len(parts) > 1 else "6578"
                    r = get_room(rid)
                    tg_request(
                        "sendMessage",
                        {
                            "chat_id": chat_id,
                            "text": (
                                f"🎮 Xona #{r['room_id']}\n"
                                f"Rejim: {r['mode']}\n"
                                f"Mavzu: {r['topic']}\n"
                                f"Havola: https://jeopardy-viym.onrender.com/?room={r['room_id']}"
                            ),
                        },
                    )
        except Exception:
            time.sleep(5)
