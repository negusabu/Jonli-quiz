import hashlib
import json
import os
import threading
import time

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

CACHE_FILE = os.path.join(DATA_DIR, "slide_cache.json")
BANK_FILE = os.path.join(DATA_DIR, "slide_bank.json")
CACHE_TTL_SEC = 7 * 86400
MAX_CACHE_ENTRIES = 60

_LOCK = threading.Lock()


def _read_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path: str, data):
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def make_cache_key(
    topic: str,
    slide_count: int,
    language: str,
    audience: str,
    purpose: str,
    src_text: str = "",
    generation_mode: str = "fast",
) -> str:
    raw = json.dumps(
        {
            "engine": "v3.2",
            "mode": generation_mode,
            "topic": " ".join((topic or "").lower().split()),
            "count": int(slide_count or 8),
            "lang": (language or "uz").lower(),
            "aud": (audience or "talabalar").lower(),
            "purp": (purpose or "maruza").lower(),
            "src": hashlib.sha256((src_text or "").encode("utf-8")).hexdigest()[:16],
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def get_cached_slides(cache_key: str):
    now = int(time.time())
    with _LOCK:
        store = _read_json(CACHE_FILE, {})
        if not isinstance(store, dict):
            return None
        entry = store.get(cache_key)
        if not isinstance(entry, dict):
            return None
        if now - int(entry.get("created_at", 0)) > CACHE_TTL_SEC:
            return None
        slides = entry.get("slides")
        if not isinstance(slides, list) or not slides:
            return None
        return entry


def set_cached_slides(cache_key: str, topic: str, slides: list, provider: str):
    if not isinstance(slides, list) or not slides:
        return
    now = int(time.time())
    with _LOCK:
        store = _read_json(CACHE_FILE, {})
        if not isinstance(store, dict):
            store = {}
        store[cache_key] = {
            "topic": topic,
            "slides": slides,
            "provider": provider,
            "created_at": now,
        }
        if len(store) > MAX_CACHE_ENTRIES:
            ordered = sorted(
                store.items(),
                key=lambda kv: int((kv[1] or {}).get("created_at", 0)),
                reverse=True,
            )[:MAX_CACHE_ENTRIES]
            store = dict(ordered)
        _write_json(CACHE_FILE, store)


def _default_bank() -> list:
    return [
        {
            "domain": "economics",
            "layout": "cause_effect_compare",
            "title": "Talab, taklif va muvozanat",
            "definition": "Bozor mexanizmidagi o'zgarishlar narx, hajm va xarajatlar orqali uzatiladi.",
            "flow_steps": ["Tashqi turtki", "Narx signali", "Ishlab chiqarish", "Yangi muvozanat"],
            "compare": {
                "positive_title": "Kengayish ssenariysi",
                "positive_steps": ["Samaradorlik oshadi", "Taklif kengayadi", "Barqarorlik kuchayadi"],
                "negative_title": "Cheklov ssenariysi",
                "negative_steps": ["Xarajat oshadi", "Tanqislik kuchayadi", "Xatar ortadi"],
            },
        },
        {
            "domain": "technology",
            "layout": "mindmap_split",
            "title": "Arxitektura va ma'lumot oqimi",
            "definition": "Tizim sifati kirish ma'lumoti, qayta ishlash qoidasi va nazorat chegarasiga bog'liq.",
            "cards": [
                {"badge": "1", "title": "Kirish nazorati", "text": "Format va cheklovlarni boshida tekshirish.", "tone": "blue"},
                {"badge": "2", "title": "Modullilik", "text": "Har bir bosqichni alohida sinash imkoniyati.", "tone": "green"},
                {"badge": "3", "title": "Kuzatuv", "text": "Xato manbasini yashirmasdan qayd etish.", "tone": "gold"},
            ],
        },
        {
            "domain": "education",
            "layout": "quadrant_2x2",
            "title": "O'zlashtirish va baholash mezonlari",
            "definition": "Mavzuni tushunish ta'rif, misol, chegaraviy holat va mustaqil tekshiruvga tayanadi.",
            "cards": [
                {"badge": "1", "title": "Asosiy tushuncha", "text": "Atamaning aniq chegarasini belgilash.", "tone": "blue"},
                {"badge": "2", "title": "Amaliy misol", "text": "Qoidani bitta real vaziyatda ko'rish.", "tone": "green"},
                {"badge": "3", "title": "Keng tarqalgan xato", "text": "Sabab va oqibatni almashtirib yuborish.", "tone": "red"},
                {"badge": "4", "title": "Tekshiruv savoli", "text": "Qoida qachon ishlamasligini aniqlash.", "tone": "gold"},
            ],
        },
        {
            "domain": "general",
            "layout": "definition_formula",
            "title": "Muammo chegarasi va asosiy omillar",
            "definition": "Tahlilni boshlashdan oldin obyekt, vaqt oralig'i va o'lchov birligi aniqlanadi.",
            "cards": [
                {"badge": "1", "title": "Kontekst", "text": "Jarayon qaysi sharoitda kechishini yozing.", "tone": "blue"},
                {"badge": "2", "title": "Asosiy drayver", "text": "Natijaga eng kuchli ta'sir qiluvchi omil.", "tone": "green"},
                {"badge": "3", "title": "Cheklov", "text": "Resurs, vaqt yoki qoida cheklovlari.", "tone": "gold"},
            ],
        },
        {
            "domain": "general",
            "layout": "cause_effect_compare",
            "title": "Foyda va xavf muvozanati",
            "definition": "Har bir qaror kutilgan samara bilan birga ikkilamchi oqibat ham olib keladi.",
            "compare": {
                "positive_title": "Kutilgan samara",
                "positive_steps": ["Vaqt tejaladi", "Jarayon tartiblanadi", "Sifat barqarorlashadi"],
                "negative_title": "Ehtimoliy xavf",
                "negative_steps": ["Xarajat oshishi", "Noto'g'ri talqin", "Ijro kechikishi"],
            },
        },
        {
            "domain": "general",
            "layout": "quadrant_2x2",
            "title": "Amaliy joriy etish bosqichlari",
            "definition": "Katta o'zgarishni kichik sinov va o'lchanadigan mezon bilan boshlash xavfni kamaytiradi.",
            "cards": [
                {"badge": "1", "title": "Maqsad", "text": "Bitta aniq muammoni tanlash.", "tone": "blue"},
                {"badge": "2", "title": "Sinov", "text": "Kichik guruhda natijani ko'rish.", "tone": "green"},
                {"badge": "3", "title": "Tuzatish", "text": "Xato chiqqan nuqtani qayta ishlash.", "tone": "gold"},
                {"badge": "4", "title": "Kengaytirish", "text": "Ishlagan yechimni ommalashtirish.", "tone": "blue"},
            ],
        },
    ]


def load_slide_bank() -> list:
    with _LOCK:
        items = _read_json(BANK_FILE, None)
        if isinstance(items, list) and items:
            return items
        seeded = _default_bank()
        _write_json(BANK_FILE, seeded)
        return seeded


def _detect_domain(topic: str) -> str:
    t = (topic or "").lower()
    if any(k in t for k in ("iqtisod", "moliya", "bank", "inflyatsiya", "soliq", "bozor", "yaim", "econ", "finance")):
        return "economics"
    if any(k in t for k in ("ai", "sun'iy", "dastur", "python", "server", "algoritm", "data", "tech")):
        return "technology"
    if any(k in t for k in ("ta'lim", "dars", "talaba", "maktab", "pedagog", "imtihon", "education")):
        return "education"
    return "general"


def build_smart_skeleton(topic: str, slide_count: int = 8, language: str = "uz") -> list:
    clean = (topic or "Taqdimot").splitlines()[0].strip()[:80] or "Taqdimot"
    n = max(3, min(20, int(slide_count or 8)))
    lang = (language or "uz").lower()

    labels = {
        "uz": (
            "Smart Skeleton — qoralama karkas",
            "Reja va asosiy savollar",
            "Yakuniy xulosa va tekshiruv",
            "Xulosa: Qoralama karkas — fakt va raqamlarni manba bilan tasdiqlang.",
        ),
        "ru": (
            "Smart Skeleton — черновой каркас",
            "План и ключевые вопросы",
            "Итоги и проверка фактов",
            "Вывод: Черновой каркас — проверьте факты и цифры по источникам.",
        ),
        "en": (
            "Smart Skeleton — editable draft",
            "Outline and core questions",
            "Summary and verification",
            "Takeaway: Draft structure — verify facts and figures against primary sources.",
        ),
    }.get(lang, (
        "Smart Skeleton — qoralama karkas",
        "Reja va asosiy savollar",
        "Yakuniy xulosa va tekshiruv",
        "Xulosa: Qoralama karkas — fakt va raqamlarni manba bilan tasdiqlang.",
    ))

    subtitle_draft, agenda_title, summary_title, draft_conclusion = labels
    domain = _detect_domain(clean)
    bank = load_slide_bank()
    prioritized = [b for b in bank if b.get("domain") == domain] + [b for b in bank if b.get("domain") != domain]

    slides = [
        {
            "slide_num": 1,
            "layout": "agenda_3col",
            "title": f"{clean}: {agenda_title}",
            "subtitle": subtitle_draft,
            "cards": [
                {"badge": "1", "title": "Mohiyat", "text": f"{clean} nimani anglatadi va chegarasi qayerda.", "tone": "blue"},
                {"badge": "2", "title": "Mexanizm", "text": "Asosiy omillar o'zaro qanday bog'lanadi.", "tone": "green"},
                {"badge": "3", "title": "Qo'llash", "text": "Amaliy qarorlar va tekshiriladigan xavflar.", "tone": "gold"},
            ],
            "conclusion": draft_conclusion,
        }
    ]

    for idx in range(2, n):
        tpl = prioritized[(idx - 2) % len(prioritized)]
        cycle = (idx - 2) // len(prioritized)
        base_title = str(tpl.get("title") or f"Bo'lim {idx}")
        title = f"{clean} — {base_title}" if cycle == 0 else f"{clean} — {base_title} ({cycle + 1})"
        slide = {
            "slide_num": idx,
            "layout": tpl.get("layout", "definition_formula"),
            "title": title,
            "subtitle": subtitle_draft,
            "definition": tpl.get("definition", ""),
            "example": f"{clean} amaliyotda: aniq bir tashkilot yoki kundalik holat misolida ko'rib chiqing.",
            "conclusion": draft_conclusion,
        }
        if tpl.get("cards"):
            slide["cards"] = [dict(c) for c in tpl["cards"]]
        if tpl.get("flow_steps"):
            slide["flow_steps"] = list(tpl["flow_steps"])
        if tpl.get("compare"):
            slide["compare"] = dict(tpl["compare"])
        slides.append(slide)

    slides.append(
        {
            "slide_num": n,
            "layout": "summary",
            "title": f"{clean}: {summary_title}",
            "subtitle": subtitle_draft,
            "cards": [
                {"badge": "1", "title": "Asosiy tezis", "text": f"{clean} bo'yicha 1 ta asosiy xulosani yozing.", "tone": "blue"},
                {"badge": "2", "title": "Dalil", "text": "Tasdiqlangan manba, sana va o'lchov birligini qo'shing.", "tone": "green"},
                {"badge": "3", "title": "Keyingi qadam", "text": "AI qayta ulangach qoralamani boyiting.", "tone": "gold"},
            ],
            "conclusion": draft_conclusion,
        }
    )
    return slides
