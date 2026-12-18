import monitoring
import arena
from copy import deepcopy
import live_v10
import group_arena
monitoring.init_db()
import os
import re
import json
import time
import uuid
import random
import threading
import urllib.request
import urllib.parse
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

from storage_manager import (
    get_settings,
    update_settings,
    register_user,
    login_user,
    get_user_by_token,
    logout_token,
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
    build_pptx_with_meta,
    build_slides_print_html,
    resolve_slides_template,
)
from slide_resilience import (
    make_cache_key,
    get_cached_slides,
    set_cached_slides,
    build_smart_skeleton,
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
ROOMS_LOCK = threading.RLock()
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
        "data": arena.prepare(build_default_jeopardy(), "jeopardy"),
        "played": {}, "finished": False, "revision": uuid.uuid4().hex,
        "slides_deck": [],
        "slides_topic": "Yalpi talab va yalpi taklif",
        "slides_template": "auto",
        "slides_template_name": "",
        "slides_template_info": None,
        "slides_lang": "uz",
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
    data = json.dumps(_patch_outgoing_payload(payload)).encode("utf-8")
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
                monitoring.record_telegram_update(upd)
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

import inspect
import random
import threading
import urllib.parse


def _call_compat(fn, **kwargs):
    sig = inspect.signature(fn)
    params = sig.parameters
    has_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    accepted = {k: v for k, v in kwargs.items() if has_kw or k in params}
    return fn(**accepted)


def _new_room_id() -> str:
    for _ in range(50):
        rid = str(random.SystemRandom().randint(10000000, 99999999))
        if rid not in ROOMS:
            return rid
    return uuid.uuid4().hex[:8]



import base64
import io
import zipfile
import xml.etree.ElementTree as ET

def _extract_uploaded_text(filename: str, b64_data: str, raw_text: str = "") -> str:
    extracted = (raw_text or "").strip()
    if b64_data:
        try:
            if "," in b64_data:
                b64_data = b64_data.split(",", 1)[1]
            blob = base64.b64decode(b64_data)
            fname = (filename or "").lower()
            if fname.endswith(".docx"):
                with zipfile.ZipFile(io.BytesIO(blob)) as zf:
                    xml_bytes = zf.read("word/document.xml")
                tree = ET.fromstring(xml_bytes)
                parts = [el.text for el in tree.iter() if el.text]
                extracted = (" ".join(parts) + "\n" + extracted).strip()
            elif fname.endswith(".pdf"):
                try:
                    import pypdf
                    reader = pypdf.PdfReader(io.BytesIO(blob))
                    pdf_txt = "\n".join(p.extract_text() or "" for p in reader.pages)
                    extracted = (pdf_txt + "\n" + extracted).strip()
                except Exception:
                    # Never pass raw PDF binary as study material.
                    pass
            else:
                extracted = (blob.decode("utf-8", errors="ignore") + "\n" + extracted).strip()
        except Exception:
            pass
    return extracted[:14000]



def _fallback_slides_from_topic(topic: str, count: int) -> list:
    clean_t = (topic or "Taqdimot").split("\n")[0][:80]
    slides = []
    for i in range(1, max(3, min(15, int(count or 6))) + 1):
        slides.append({
            "slide_num": i,
            "layout": "agenda_3col" if i == 1 else ("summary" if i == count else "definition_formula"),
            "title": f"{clean_t} — {i}-bo'lim" if i > 1 else clean_t,
            "subtitle": "Akademik tahlil va asosiy tushunchalar",
            "definition": f"{clean_t} mavzusi bo'yicha {i}-bosqich nazariy va amaliy tahlil ma'lumotlari.",
            "formula_box": {"expression": f"Asosiy qoida #{i}", "legend": ["1-ko'rsatkich", "2-ko'rsatkich"]},
            "cards": [
                {"badge": "1", "title": "Asosiy mohiyat", "text": f"{clean_t} ning muhim jihatlari va tarkibiy qismlari.", "tone": "blue"},
                {"badge": "2", "title": "Amaliy tahlil", "text": "Statistik ko'rsatkichlar va real misollar asosida baholash.", "tone": "green"},
                {"badge": "3", "title": "Natija", "text": "Samaradorlikni oshirish bo'yicha asosiy xulosalar.", "tone": "gold"}
            ],
            "conclusion": f"Xulosa: {clean_t} bo'yicha {i}-slayd yakuni."
        })
    return slides



def _safe_slides(slides, topic, count):
    if isinstance(slides, list) and len(slides) > 0:
        return slides
    clean = (topic or "Taqdimot").splitlines()[0].strip()[:80] or "Taqdimot"
    n = max(3, min(15, int(count or 5)))
    out = []
    for i in range(1, n + 1):
        out.append({
            "slide_num": i,
            "layout": "agenda_3col" if i == 1 else ("summary" if i == n else "definition_formula"),
            "title": clean if i == 1 else f"{clean} — {i}-qism",
            "subtitle": "jeo quiz",
            "definition": f"{clean} mavzusi bo'yicha {i}-asosiy tushuncha va tahlil.",
            "formula_box": {"expression": f"Asosiy qoida #{i}", "legend": ["1-omil", "2-omil"]},
            "cards": [
                {"badge": "1", "title": "Mohiyat", "text": f"{clean} ning asosiy belgisi.", "tone": "blue"},
                {"badge": "2", "title": "Hisoblash", "text": "Ma'lumotlar asosida taqqoslash.", "tone": "green"},
                {"badge": "3", "title": "Qo'llash", "text": "Amaliy misolda tekshirish.", "tone": "gold"},
            ],
            "conclusion": f"Xulosa: {clean} ({i}/{n}) — jeo quiz",
        })
    return out

def _safe_quiz_questions(questions, topic, count):
    if isinstance(questions, list) and len(questions) > 0:
        return questions
    clean = (topic or "Mavzu").splitlines()[0].strip()[:60] or "Mavzu"
    n = max(4, min(20, int(count or 8)))
    return [
        {
            "q": f"{clean} bo'yicha {i}-savol: asosiy ko'rsatkich nimani bildiradi?",
            "options": ["Tarqalish yoki farq darajasini", "Faqat tartib raqamini", "Fayl hajmini", "Vaqt zonasini"],
            "answer": "Tarqalish yoki farq darajasini",
            "explanation": f"{clean} mavzusida ko'rsatkichlar orasidagi farq baholanadi."
        }
        for i in range(1, n + 1)
    ]


def _patch_outgoing_payload(payload):
    if not isinstance(payload, dict):
        return payload
    if "questions" in payload and not payload.get("questions"):
        payload["questions"] = _safe_quiz_questions([], payload.get("topic", "Mavzu"), payload.get("count", 10))
        payload["provider"] = payload.get("provider") or "zaxira"
        payload["ok"] = True
    return payload

def _apply_room_template(room: dict, topic: str, req_template_id: str = "auto") -> dict:
    tpl = resolve_slides_template(topic=topic, template_id=req_template_id or "auto")
    room["slides_template"] = tpl.get("id", "001")
    room["slides_template_name"] = tpl.get("name", "")
    room["slides_template_info"] = tpl
    return tpl


class QuizHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _extract_session_token(self) -> str:
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        x_tok = (self.headers.get("X-Auth-Token") or "").strip()
        if x_tok:
            return x_tok
        cookie_hdr = self.headers.get("Cookie") or ""
        if cookie_hdr:
            try:
                c = SimpleCookie()
                c.load(cookie_hdr)
                if "jeo_session" in c:
                    return c["jeo_session"].value.strip()
            except Exception:
                pass
        return ""

    def _current_user(self):
        return get_user_by_token(self._extract_session_token())

    def _send_json(self, data: dict, status: int = 200, session_cookie: str = None):
        body = json.dumps(_patch_outgoing_payload(data), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if session_cookie is not None:
            if session_cookie:
                self.send_header(
                    "Set-Cookie",
                    f"jeo_session={session_cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age=2592000",
                )
            else:
                self.send_header(
                    "Set-Cookie",
                    "jeo_session=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0",
                )
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, body: bytes, content_type: str, status: int = 200, filename: str = "", extra_headers: dict = None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        for hk, hv in (extra_headers or {}).items():
            self.send_header(hk, str(hv))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        return json.loads(raw) if raw.strip() else {}

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if parsed.path in ("/admin.html", "/admin"):
            with open("admin.html", "rb") as af:
                ab = af.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(ab)))
            self.end_headers()
            self.wfile.write(ab)
            return
        if parsed.path == "/api/monitor/dashboard":
            if not monitoring.require_admin(self.headers):
                self.send_response(403)
                self.end_headers()
                return
            q = (qs.get("q") or [""])[0]
            media_only = (qs.get("media") or ["0"])[0] == "1"
            days = int((qs.get("days") or ["7"])[0] or 7)
            raw_b = json.dumps(monitoring.get_dashboard(q, media_only, days), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw_b)))
            self.end_headers()
            self.wfile.write(raw_b)
            return
        if parsed.path == "/api/monitor/media":
            if not monitoring.require_admin(self.headers):
                self.send_response(403)
                self.end_headers()
                return
            fid = (qs.get("file_id") or [""])[0]
            try:
                blob, ctype = monitoring.fetch_tg_media(fid)
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(blob)))
                self.end_headers()
                self.wfile.write(blob)
            except Exception:
                self.send_response(404)
                self.end_headers()
            return
        if path == "/group.html":
            with open(os.path.join(BASE_DIR, "group.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8", extra_headers={"Cache-Control": "no-store"})
        if path == "/expedition.html":
            with open(os.path.join(BASE_DIR, "expedition.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8")
        if path == "/classic-screen.html":
            with open(os.path.join(BASE_DIR, "classic-screen.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8")
        if path == "/live.html":
            with open(os.path.join(BASE_DIR, "live.html"), "rb") as f:
                return self._send_bytes(f.read(), "text/html; charset=utf-8")

        room_id = (qs.get("room") or ["6578"])[0]

        if path in ("/", "/index.html"):
            idx_path = os.path.join(BASE_DIR, "index.html")
            if os.path.exists(idx_path):
                with open(idx_path, "rb") as f:
                    return self._send_bytes(f.read(), "text/html; charset=utf-8")
            return self._send_json({"ok": False, "error": "index.html topilmadi"}, 404)

        if path.startswith("/assets/"):
            rel = path[len("/assets/"):].lstrip("/")
            if ".." in rel:
                return self._send_json({"ok": False, "error": "Ruxsat yo'q"}, 403)
            fpath = os.path.join(BASE_DIR, "assets", rel)
            if not os.path.isfile(fpath):
                return self._send_json({"ok": False, "error": "Fayl topilmadi"}, 404)
            ctype = "text/css; charset=utf-8" if fpath.endswith(".css") else (
                "application/javascript; charset=utf-8" if fpath.endswith(".js") else "application/octet-stream"
            )
            with open(fpath, "rb") as f:
                return self._send_bytes(f.read(), ctype)

        if path == "/api/auth/me":
            user = self._current_user()
            return self._send_json({"ok": True, "authenticated": bool(user), "user": user})

        if path == "/api/templates":
            from slide_engine.template_selector import list_templates
            return self._send_json({"ok": True, "templates": list_templates()})

        if path == "/api/room/resolve":
            # A join attempt must never create a blank replacement for a mistyped code.
            code = (qs.get("room") or [""])[0]
            kind = None
            if re.fullmatch(r"[0-9]{6}", code):
                with group_arena.LOCK:
                    group_arena.clean_rooms(time.monotonic())
                    if code in group_arena.ROOMS:
                        kind = "group"
                with live_v10._LOCK:
                    if not kind and code in live_v10._ROOMS:
                        kind = "live"
            with ROOMS_LOCK:
                if not kind and code in ROOMS:
                    kind = "arena"
            return self._send_json({"ok": bool(kind), "kind": kind})

        if path == "/api/arena/state":
            revision = (qs.get("revision") or [""])[0]
            with ROOMS_LOCK:
                room = ROOMS.get(room_id)
                reply = {"ok": bool(room), "server_time": time.time()}
                if room and revision != room["revision"]:
                    fields = ("room_id", "revision", "topic", "mode", "teams", "active",
                              "data", "played", "finished")
                    reply["state"] = deepcopy({k: room[k] for k in fields})
            return self._send_json(reply)

        if path == "/api/bootstrap":
            user = self._current_user()
            uid = user["id"] if user else None
            with ROOMS_LOCK:
                snapshot = deepcopy(get_room(room_id))
            return self._send_json({
                "ok": True,
                "authenticated": bool(user),
                "user": user,
                "settings": get_settings(),
                "ai_status": get_ai_status(),
                "dashboard": get_dashboard_summary(uid),
                "state": snapshot, "server_time": time.time(),
            })

        if path == "/api/library":
            user = self._current_user()
            itype = (qs.get("type") or [""])[0]
            return self._send_json({
                "ok": True,
                "requires_auth": not bool(user),
                "items": list_library(itype, user_id=user["id"] if user else None),
            })

        if path == "/api/results":
            user = self._current_user()
            return self._send_json({
                "ok": True,
                "items": list_results(user_id=user["id"] if user else None),
            })

        if path == "/api/export_pptx":
            room = get_room(room_id)
            slides = room.get("slides_deck") or []
            if not slides:
                return self._send_json({"ok": False, "error": "Slaydlar hali yaratilmagan"}, 400)
            topic = room.get("slides_topic") or room.get("topic") or "Jeo_Quiz_Taqdimot"
            req_tpl = (qs.get("template") or [""])[0].strip()
            effective_tpl = req_tpl if (req_tpl and req_tpl.lower() != "auto") else (room.get("slides_template") or "auto")
            pptx_data, used_tpl = build_pptx_with_meta(
                slides,
                topic=topic,
                template_id=effective_tpl,
                language=room.get("slides_lang", "uz"),
            )
            return self._send_bytes(
                pptx_data,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                filename="Jeo_Quiz_Taqdimot.pptx",
                extra_headers={
                    "X-Template-Id": used_tpl.get("id", ""),
                    "X-Template-Name": re.sub(r"[^\x20-\x7E]", "", str(used_tpl.get("name", ""))),
                },
            )

        if path == "/api/export_pdf":
            room = get_room(room_id)
            slides = room.get("slides_deck") or []
            if not slides:
                return self._send_json({"ok": False, "error": "Slaydlar hali yaratilmagan"}, 400)
            topic = room.get("slides_topic") or room.get("topic") or "Jeo Quiz Taqdimot"
            tpl = resolve_slides_template(topic=topic, template_id=room.get("slides_template", "auto"))
            html_bytes = build_slides_print_html(slides, topic=topic, template=tpl)
            return self._send_bytes(html_bytes, "text/html; charset=utf-8")

        if path == "/api/export_test":
            room = get_room(room_id)
            qs_list = (room.get("data") or {}).get("questions") or []
            lines = [f"Mavzu: {room.get('topic', 'Test')}\n" + "=" * 40]
            for i, q in enumerate(qs_list, 1):
                lines.append(f"\n{i}. {q.get('q', '')}")
                for oi, opt in enumerate(q.get("options") or []):
                    lines.append(f"   {chr(65 + oi)}) {opt}")
                ans = q.get("answer")
                if isinstance(ans, int) and isinstance(q.get("options"), list) and 0 <= ans < len(q["options"]):
                    ans = q["options"][ans]
                lines.append(f"   Javob: {ans}")
            return self._send_bytes("\n".join(lines).encode("utf-8"), "text/plain; charset=utf-8", filename="Jeo_Quiz_Test.txt")

        return self._send_json({"ok": False, "error": "Topilmadi"}, 404)

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path in ("/api/monitor/collect", "/api/monitor/reply"):
            clen = int(self.headers.get("Content-Length") or 0)
            mbody = json.loads((self.rfile.read(clen) if clen else b"{}").decode("utf-8") or "{}")
            if path == "/api/monitor/collect":
                monitoring.record_visit(mbody, self.headers.get("User-Agent", ""))
                self.send_response(204)
                self.end_headers()
                return
            if not monitoring.require_admin(self.headers):
                self.send_response(403)
                self.end_headers()
                return
            res = monitoring.send_admin_reply(int(mbody["chat_id"]), mbody.get("text", ""))
            raw_b = json.dumps({"ok": True, "result": res}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw_b)))
            self.end_headers()
            self.wfile.write(raw_b)
            return
        if path.startswith("/api/group/"):
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 262144:
                    return self._send_json({"ok": False, "error": "So‘rov hajmi noto‘g‘ri."}, 400)
                data = group_arena.dispatch(path.removeprefix("/api/group/"), self._read_json_body())
                return self._send_json({"ok": True, **data})
            except PermissionError as e:
                return self._send_json({"ok": False, "error": str(e)}, 403)
            except (ValueError, TypeError, UnicodeError) as e:
                return self._send_json({"ok": False, "error": str(e)}, 400)
        try:
            body = self._read_json_body()
        except Exception:
            return self._send_json({"ok": False, "error": "Noto'g'ri JSON"}, 400)

        if path.startswith("/api/v10/"):
            action = path.removeprefix("/api/v10/")
            try:
                if action == "create":
                    data = live_v10.create(body.get("topic"), body.get("questions"), body.get("seconds", 20))
                    return self._send_json({"ok": True, **data})
                if action == "join":
                    data = live_v10.join(body.get("code"), body.get("name"))
                    return self._send_json({"ok": True, **data})
                if action == "state":
                    return self._send_json(live_v10.state(body.get("code"), body.get("token")))
                if action == "answer":
                    return self._send_json(live_v10.answer(body.get("code"), body.get("token"), body.get("choice")))
                if action == "control":
                    return self._send_json(live_v10.control(body.get("code"), body.get("token"), body.get("action")))
                return self._send_json({"ok": False, "error": "Noma’lum v10 amali"}, 404)
            except PermissionError as e:
                return self._send_json({"ok": False, "error": str(e)}, 403)
            except ValueError as e:
                return self._send_json({"ok": False, "error": str(e)}, 400)

        room_id = str(body.get("room") or "6578")

        if path == "/api/auth/register":
            user_with_tok, err = register_user(
                username=body.get("username", ""),
                password=body.get("password", ""),
                display_name=body.get("display_name", ""),
                role=body.get("role", "O‘qituvchi"),
            )
            if err:
                return self._send_json({"ok": False, "error": err}, 400)
            tok = user_with_tok.pop("token", "")
            return self._send_json(
                {
                    "ok": True,
                    "user": user_with_tok,
                    "token": tok,
                    "dashboard": get_dashboard_summary(user_with_tok["id"]),
                },
                session_cookie=tok,
            )

        if path == "/api/auth/login":
            user_with_tok, err = login_user(
                username=body.get("username", ""),
                password=body.get("password", ""),
            )
            if err:
                return self._send_json({"ok": False, "error": err}, 401)
            tok = user_with_tok.pop("token", "")
            return self._send_json(
                {
                    "ok": True,
                    "user": user_with_tok,
                    "token": tok,
                    "dashboard": get_dashboard_summary(user_with_tok["id"]),
                },
                session_cookie=tok,
            )

        if path == "/api/auth/logout":
            logout_token(self._extract_session_token())
            return self._send_json({"ok": True}, session_cookie="")

        if path == "/api/action":
            act = body.get("action")
            extra_resp = {}
            with ROOMS_LOCK:
                if act == "create_room":
                    nid = _new_room_id()
                    room = deepcopy(get_room(nid))
                    extra_resp["room_id"] = nid
                else:
                    current = get_room(room_id)
                    if body.get("revision") and body["revision"] != current["revision"]:
                        return self._send_json({"ok":False,"error":"Xona yangilandi. Qayta tanlang.","state":deepcopy(current)},409)
                    try:
                        arena.apply(current,body)
                    except (ValueError,TypeError) as exc:
                        return self._send_json({"ok":False,"error":str(exc)},400)
                    current["revision"] = uuid.uuid4().hex
                    room = deepcopy(current)
            if act == "load_quiz_data":
                user = self._current_user()
                if user and isinstance(room["data"], dict) and (room["data"].get("questions") or room["data"].get("categories")):
                    saved_item = save_library_item(
                        {
                            "id": body.get("library_id") or "",
                            "item_type": "quiz",
                            "mode": room["mode"],
                            "title": room["topic"] or "Viktorina",
                            "topic": room["topic"] or "Umumiy",
                            "difficulty": body.get("difficulty", "orta"),
                            "language": body.get("language", "uz"),
                            "payload": room["data"],
                        },
                        user_id=user["id"],
                        deduplicate=True,
                    )
                    extra_resp["library_item"] = saved_item
                    extra_resp["dashboard"] = get_dashboard_summary(user["id"])
            return self._send_json({"ok": True, "state": room, "server_time":time.time(), **extra_resp})

        if path == "/api/generate_quiz":
            try:
                clean_topic = (
                    (body.get("topic") or "").strip()
                    or re.sub(r"\.[^.]+$", "", (body.get("file_name") or "").strip())
                    or "Umumiy bilimlar"
                ).splitlines()[0].strip()[:120]
                q_mode = body.get("mode", "classic_test")
                q_diff = body.get("difficulty", "orta")
                q_lang = body.get("language", "uz")
                source_requested = bool(body.get("file_b64") or body.get("source_text"))
                source_text = _extract_uploaded_text(body.get("file_name", ""), body.get("file_b64", ""), body.get("source_text", "")) if source_requested else ""
                if source_requested and not source_text.strip():
                    return self._send_json({"ok": False, "error": "Fayldan matn o'qilmadi. Matnli PDF, DOCX yoki TXT fayl yuklang."}, 400)
                raw = _call_compat(
                    generate_quiz_content,
                    mode=q_mode,
                    topic=clean_topic,
                    source_text=source_text,
                    count=int(body.get("count", 10)),
                    difficulty=q_diff,
                    language=q_lang,
                    lang=q_lang,
                )
                err_msg = ""
                if isinstance(raw, tuple):
                    data = raw[0]
                    provider = raw[1] if len(raw) > 1 else "AI"
                    err_msg = raw[2] if len(raw) > 2 else ""
                elif isinstance(raw, dict) and "ok" in raw:
                    if not raw.get("ok"):
                        return self._send_json(raw, 400)
                    data, provider = raw.get("data", raw), raw.get("provider", "AI")
                else:
                    data = raw
                    provider = (get_ai_status().get("stats") or {}).get("last_provider") or "AI"

                if not isinstance(data, dict) or (not data.get("questions") and not data.get("categories")):
                    return self._send_json(
                        {"ok": False, "error": err_msg or "AI savollar yarata olmadi"},
                        502,
                    )

                user = self._current_user()
                lib_item = None
                if user:
                    lib_item = save_library_item(
                        {
                            "item_type": "quiz",
                            "mode": q_mode,
                            "title": clean_topic,
                            "topic": clean_topic,
                            "difficulty": q_diff,
                            "language": q_lang,
                            "payload": data,
                        },
                        user_id=user["id"],
                        deduplicate=True,
                    )
                return self._send_json({
                    "ok": True,
                    "data": data,
                    "provider": provider,
                    "library_item": lib_item,
                    "auto_saved": bool(lib_item),
                    "dashboard": get_dashboard_summary(user["id"]) if user else None,
                })
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/generate_slides":
            try:
                raw_topic = (body.get("topic") or "").strip()
                file_stem = re.sub(r"\.[^.]+$", "", (body.get("file_name") or "").strip())
                src_txt = _extract_uploaded_text(
                    body.get("file_name", ""),
                    body.get("file_b64", ""),
                    body.get("source_text", ""),
                )
                if body.get("file_b64") and not src_txt:
                    return self._send_json({"ok": False, "error": "Fayldan matn ajratilmadi. Matnli PDF/DOCX yoki TXT yuklang."}, 400)
                base_topic = (
                    raw_topic
                    or file_stem
                    or ("Konspekt asosida taqdimot" if src_txt else "Taqdimot")
                ).splitlines()[0].strip()[:120]

                topic = (
                    f"{base_topic}\n\n"
                    f"QUYIDAGI MANBA MATNI ASOSIDA SLAYDLAR TUZ:\n{src_txt}"
                    if src_txt
                    else base_topic
                )
                scount = max(3, min(20, int(body.get("slide_count", 8))))
                lang = body.get("language", "uz")
                audience = body.get("audience", "talabalar")
                purpose = body.get("purpose", "maruza")
                req_tpl_id = (body.get("template_id") or "auto").strip()
                from slide_turbo import normalize_mode
                generation_mode = normalize_mode(body.get("generation_mode"))
                skip_cache = bool(body.get("skip_cache", False)) or bool(src_txt)
                allow_skeleton = bool(body.get("allow_skeleton", False))

                cache_key = make_cache_key(base_topic, scount, lang, audience, purpose, src_txt, generation_mode=generation_mode)
                if not skip_cache:
                    cached = get_cached_slides(cache_key)
                    if cached:
                        slides = cached["slides"]
                        room = get_room(room_id)
                        room["slides_deck"] = slides
                        room["slides_topic"] = base_topic
                        room["slides_lang"] = lang
                        tpl = _apply_room_template(room, base_topic, req_tpl_id)
                        return self._send_json({
                            "ok": True,
                            "slides": slides,
                            "provider": cached.get("provider") or "AI",
                            "source": "cache",
                            "template": tpl,
                            "template_id": tpl.get("id"),
                            "template_name": tpl.get("name"),
                        })

                raw = _call_compat(
                    generate_slides_content,
                    topic=topic,
                    slide_count=scount,
                    count=scount,
                    num_slides=scount,
                    language=lang,
                    lang=lang,
                    audience=audience,
                    purpose=purpose,
                    generation_mode=generation_mode,
                )

                err = ""
                if isinstance(raw, tuple):
                    data_part = raw[0]
                    provider = raw[1] if len(raw) > 1 else "AI"
                    err = raw[2] if len(raw) > 2 else ""
                elif isinstance(raw, dict) and "ok" in raw:
                    if not raw.get("ok"):
                        data_part, provider, err = [], "AI", raw.get("error") or "AI xatosi"
                    else:
                        data_part = raw.get("slides") or raw.get("data") or []
                        provider = raw.get("provider", "AI")
                else:
                    data_part = raw
                    provider = (get_ai_status().get("stats") or {}).get("last_provider") or "AI"

                if isinstance(data_part, dict):
                    slides = data_part.get("slides") or []
                elif isinstance(data_part, list):
                    slides = data_part
                else:
                    slides = []

                if not err and not slides:
                    err = "AI bo'sh slayd ro'yxatini qaytardi"

                if err:
                    if not allow_skeleton:
                        return self._send_json(
                            {"ok": False, "error": err, "provider": provider, "source": "error"},
                            502,
                        )
                    slides = build_smart_skeleton(base_topic, scount, lang)
                    for slide in slides:
                        slide["visual_policy"] = "local"
                    room = get_room(room_id)
                    room["slides_deck"] = slides
                    room["slides_topic"] = base_topic
                    room["slides_lang"] = lang
                    tpl = _apply_room_template(room, base_topic, req_tpl_id)
                    return self._send_json({
                        "ok": True,
                        "slides": slides,
                        "provider": "Smart Skeleton + Slide Bank",
                        "source": "skeleton",
                        "ai_error": err,
                        "template": tpl,
                        "template_id": tpl.get("id"),
                        "template_name": tpl.get("name"),
                    })

                if not skip_cache:
                    try:
                        set_cached_slides(cache_key, base_topic, slides, provider)
                    except OSError:
                        pass
                room = get_room(room_id)
                room["slides_deck"] = slides
                room["slides_topic"] = base_topic
                room["slides_lang"] = lang
                tpl = _apply_room_template(room, base_topic, req_tpl_id)
                return self._send_json({
                    "ok": True,
                    "slides": slides,
                    "provider": provider,
                    "source": "ai",
                    "template": tpl,
                    "template_id": tpl.get("id"),
                    "template_name": tpl.get("name"),
                })
            except Exception as e:
                return self._send_json({"ok": False, "error": str(e)}, 500)

        if path == "/api/update_slides":
            room = get_room(room_id)
            room["slides_deck"] = body.get("slides") or []
            room["slides_topic"] = body.get("topic") or room.get("slides_topic", "")
            req_tpl_id = (body.get("template_id") or "").strip()
            tpl = None
            if req_tpl_id:
                tpl = _apply_room_template(room, room["slides_topic"], req_tpl_id)
            elif room.get("slides_template"):
                tpl = _apply_room_template(room, room["slides_topic"], room["slides_template"])
            return self._send_json({"ok": True, "template": tpl})

        if path == "/api/library/save":
            user = self._current_user()
            if not user:
                return self._send_json({"ok": False, "error": "Kutubxonaga saqlash uchun tizimga kiring"}, 401)
            entry = dict(body or {})
            if entry.get("item_type") == "slides":
                topic_for_tpl = entry.get("topic") or entry.get("title") or "Taqdimot"
                tpl_id = entry.get("template_id") or (entry.get("payload") or {}).get("template_id") or ""
                if not tpl_id or tpl_id == "auto":
                    tpl = resolve_slides_template(topic=topic_for_tpl, template_id="auto")
                    entry["template_id"] = tpl.get("id", "")
                    entry["template_name"] = tpl.get("name", "")
            item = save_library_item(entry, user_id=user["id"])
            return self._send_json({"ok": True, "item": item, "dashboard": get_dashboard_summary(user["id"])})

        if path == "/api/library/load_to_room":
            user = self._current_user()
            if not user:
                return self._send_json({"ok": False, "error": "Kutubxonadan ochish uchun tizimga kiring"}, 401)
            item = get_library_item(str(body.get("id", "")), user_id=user["id"])
            if not item:
                return self._send_json({"ok": False, "error": "Material topilmadi"}, 404)
            room = get_room(room_id)
            tpl = None
            if item.get("item_type") == "slides":
                payload = item.get("payload") or {}
                room["slides_deck"] = payload.get("slides") or []
                room["slides_topic"] = item.get("topic") or item.get("title") or ""
                req_tpl = item.get("template_id") or payload.get("template_id") or "auto"
                tpl = _apply_room_template(room, room["slides_topic"], req_tpl)
            else:
                try:
                    with ROOMS_LOCK:
                        arena.start(room, item.get("mode") or "jeopardy", item.get("payload"),
                                    item.get("topic") or item.get("title"))
                except (ValueError,TypeError) as exc:
                    return self._send_json({"ok":False,"error":str(exc)},400)
            return self._send_json({"ok": True, "item": item, "state": room, "template": tpl})

        if path == "/api/library/delete":
            user = self._current_user()
            if not user:
                return self._send_json({"ok": False, "error": "Ruxsat berilmagan"}, 401)
            delete_library_item(str(body.get("id", "")), user_id=user["id"])
            return self._send_json({"ok": True, "dashboard": get_dashboard_summary(user["id"])})

        if path == "/api/results/save":
            user = self._current_user()
            score = int(body.get("score", 0))
            total = int(body.get("total", 0))
            body["percentage"] = round((score / total) * 100) if total else 0
            uid = user["id"] if user else None
            save_result(body, user_id=uid)
            return self._send_json({"ok": True, "dashboard": get_dashboard_summary(uid)})

        if path == "/api/settings/save":
            st = update_settings(body)
            return self._send_json({"ok": True, "settings": st})

        if path == "/api/send_telegram":
            chat_id = resolve_tg_chat_id((get_settings() or {}).get("tg_chat_id", ""))
            if not chat_id:
                return self._send_json({"ok": False, "error": "Telegram Chat ID sozlanmagan"}, 400)
            room = get_room(room_id)
            if body.get("send_type") == "pptx":
                slides = room.get("slides_deck") or []
                if not slides:
                    return self._send_json({"ok": False, "error": "Slaydlar bo'sh"}, 400)
                topic = room.get("slides_topic") or room.get("topic") or "Taqdimot"
                req_tpl = (body.get("template_id") or "").strip()
                effective_tpl = req_tpl if (req_tpl and req_tpl.lower() != "auto") else (room.get("slides_template") or "auto")
                pptx_bytes, used_tpl = build_pptx_with_meta(slides, topic=topic, template_id=effective_tpl, language=room.get("slides_lang", "uz"))
                res = tg_send_file(chat_id, "Jeo_Quiz_Taqdimot.pptx", pptx_bytes, caption=f"📽️ {topic} ({used_tpl.get('name', '')})")
                return self._send_json({"ok": bool(res.get("ok")), "error": res.get("description", "")})
            url = f"https://jeopardy-viym.onrender.com/?room={room_id}"
            res = tg_request("sendMessage", {"chat_id": chat_id, "text": f"🎮 Jeo Quiz xona #{room_id}\n🔗 {url}"})
            return self._send_json({"ok": bool(res.get("ok")), "error": res.get("description", "")})

        return self._send_json({"ok": False, "error": "Noma'lum yo'nalish"}, 404)


def run_server():
    if TELEGRAM_BOT_TOKEN:
        threading.Thread(target=telegram_bot_poller, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), QuizHandler)
    print(f"Jeo Quiz EdTech server {PORT}-portda ishga tushdi...", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    run_server()
