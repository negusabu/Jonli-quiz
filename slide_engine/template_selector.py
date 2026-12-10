import hashlib
import json
import re
from pathlib import Path
from pptx import Presentation

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "presentation_templates"
MANIFEST_PATH = TEMPLATES_DIR / "templates_manifest.json"
TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")

DOMAIN_SYNONYMS = {
    "iqtisodiyot": [
        "iqtisod", "ekonom", "macro", "micro", "inflyatsiya", "yalpi", "bozor",
        "talab", "taklif", "byudjet", "soliq", "economics", "economy", "gdp",
    ],
    "moliya": [
        "moliya", "bank", "kredit", "valyuta", "invest", "kapital", "aksiya",
        "foyda", "buxgalter", "audit", "finance", "financial", "hisobot",
    ],
    "biznes": [
        "biznes", "tadbirkor", "startap", "kompaniya", "korxona", "loyiha",
        "menejment", "boshqaruv", "management", "business", "pitch", "strategiya",
    ],
    "marketing": [
        "marketing", "reklama", "brend", "savdo", "mijoz", "bozor", "smm", "brand",
    ],
    "texnologiya": [
        "texnolog", "dastur", "python", "javascript", "java", "kompyuter", "it",
        "sun'iy intellekt", "ai", "algoritm", "kiber", "tarmoq", "server",
        "robot", "raqamli", "software", "code", "coding", "tech", "data",
    ],
    "tibbiyot": [
        "tibbiyot", "sog'liq", "med", "kasallik", "shifokor", "yurak", "qon",
        "farmatsev", "biologiya", "anatomiya", "genetika", "hujayra", "virus",
        "immun", "medicine", "health", "biology", "clinical",
    ],
    "ekologiya": [
        "ekologiya", "iqlim", "tabiat", "atrof-muhit", "yashil", "energiya",
        "qishloq xo'jaligi", "suv", "o'rmon", "geografiya", "barqaror",
        "ecology", "climate", "nature", "sustainability", "green",
    ],
    "tarix": [
        "tarix", "sulola", "imperiya", "urush", "madaniyat", "tamaddun",
        "amir temur", "navoiy", "bobur", "qadimgi", "history", "historical",
    ],
    "huquq": [
        "huquq", "qonun", "konstitutsiya", "sud", "jinoyat", "fuqarolik",
        "davlat", "siyosat", "law", "legal", "justice",
    ],
    "ilm-fan": [
        "ilm", "fan", "fizika", "kimyo", "matematika", "geometriya", "algebra",
        "ehtimol", "statistika", "tadqiqot", "ilmiy", "nazariya", "eksperiment",
        "science", "physics", "chemistry", "math", "research", "astronomy",
    ],
    "ta'lim": [
        "ta'lim", "maktab", "talaba", "o'qitish", "pedagog", "dars", "ma'ruza",
        "universitet", "adabiyot", "ona tili", "ingliz", "rus tili", "education",
    ],
    "arxitektura": [
        "arxitektura", "qurilish", "bino", "shahar", "ko'chmas mulk", "dizayn",
        "architecture", "building", "urban", "real estate",
    ],
}


def _inspect_pptx_meta(pptx_path: Path, tid: str) -> dict:
    prs = Presentation(str(pptx_path))
    tokens = set()
    fonts = []
    for sl in prs.slides:
        for shp in sl.shapes:
            if not shp.has_text_frame:
                continue
            txt = shp.text_frame.text or ""
            for m in TOKEN_RE.findall(txt):
                tokens.add(m)
            for p in shp.text_frame.paragraphs:
                for r in p.runs:
                    if r.font.name and r.font.name not in fonts:
                        fonts.append(r.font.name)
    return {
        "id": tid,
        "file": pptx_path.name,
        "name": f"Design Template {tid}",
        "category": "custom",
        "slides": len(prs.slides),
        "palette": ["0F2C67", "1D4ED8", "F59E0B", "FFFFFF", "F1F5F9"],
        "fonts": fonts[:3] or ["Calibri"],
        "topics": ["umumiy", "ta'lim", "iqtisodiyot", "texnologiya", "biznes"],
        "placeholders": sorted(tokens),
    }


def sync_manifest_with_folder() -> dict:
    manifest = {"version": "1.1", "count": 0, "templates": []}
    if MANIFEST_PATH.is_file():
        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    by_file = {t.get("file"): t for t in (manifest.get("templates") or []) if t.get("file")}
    used_ids = {str(t.get("id")) for t in by_file.values() if t.get("id")}
    changed = False

    for f in sorted(TEMPLATES_DIR.glob("*.pptx")):
        if f.name in by_file:
            continue
        m = re.search(r"(\d+)", f.stem)
        tid = m.group(1).zfill(3) if m else f"{len(by_file) + 1:03d}"
        while tid in used_ids:
            tid = f"{int(tid) + 1:03d}"
        used_ids.add(tid)
        by_file[f.name] = _inspect_pptx_meta(f, tid)
        changed = True

    valid_list = [
        t for fname, t in sorted(by_file.items(), key=lambda kv: str(kv[1].get("id", kv[0])))
        if (TEMPLATES_DIR / fname).is_file()
    ]
    if changed or len(valid_list) != manifest.get("count"):
        manifest["templates"] = valid_list
        manifest["count"] = len(valid_list)
        MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def load_manifest() -> dict:
    return sync_manifest_with_folder()


def list_templates() -> list:
    return list(load_manifest().get("templates") or [])


def _detect_topic_domains(topic: str) -> set[str]:
    low = (topic or "").lower()
    matched = set()
    for domain, syns in DOMAIN_SYNONYMS.items():
        if domain in low or any(s in low for s in syns):
            matched.add(domain)
    return matched


def select_template(topic: str = "", template_id: str = "auto") -> dict:
    templates = list_templates()
    if not templates:
        raise FileNotFoundError(f"Shablonlar topilmadi: {MANIFEST_PATH}")

    req = str(template_id or "auto").strip().lower()
    if req and req != "auto":
        req_num = req.replace("template_", "").replace(".pptx", "").zfill(3) if req.isdigit() else req
        for tpl in templates:
            tid = str(tpl.get("id", "")).lower()
            fname = str(tpl.get("file", "")).lower()
            if req in (tid, req_num, fname, fname.replace(".pptx", "")):
                return tpl

    low_topic = (topic or "").lower()
    words = set(low_topic.replace("-", " ").split())
    detected_domains = _detect_topic_domains(low_topic)

    scored = []
    for tpl in templates:
        score = 0
        tpl_topics = [str(kw).lower() for kw in (tpl.get("topics") or [])]

        # To'g'ridan-to'g'ri kalit so'z mosligi
        for idx, k in enumerate(tpl_topics):
            pos_bonus = 2 if idx == 0 else (1 if idx == 1 else 0)
            if k in low_topic:
                score += 6 + pos_bonus
            elif any(w[:5] == k[:5] for w in words if len(w) >= 4 and len(k) >= 4):
                score += 3 + pos_bonus

        # Sinonim domenlar orqali moslik
        for dom in detected_domains:
            if dom in tpl_topics:
                idx = tpl_topics.index(dom)
                score += 5 + (2 if idx == 0 else 0)
            elif dom == "ilm-fan" and "ilmiy tadqiqotlar" in tpl_topics:
                score += 5
            elif dom == "moliya" and "iqtisodiyot" in tpl_topics:
                score += 3

        cat = str(tpl.get("category", "")).lower()
        if cat and cat in low_topic:
            score += 3

        # Maxsus placeholderli dizayn shablonlarga ustunlik (001-010, 067-074)
        if tpl.get("placeholders"):
            score += 2

        scored.append((score, tpl))

    max_score = max(s for s, _ in scored)
    top_candidates = [tpl for s, tpl in scored if s == max_score]

    if max_score <= 2:
        # Umumiy mavzular uchun akademik/taqdimot shablonlaridan deterministik tanlov
        academic_pool = [t for t in templates if t.get("id") in ("008", "067", "070", "004", "002", "001")]
        pool = academic_pool or top_candidates
    else:
        pool = top_candidates

    digest = int(hashlib.sha256(low_topic.encode("utf-8")).hexdigest()[:8], 16)
    return pool[digest % len(pool)]


def resolve_template_path(tpl: dict) -> Path:
    path = TEMPLATES_DIR / str(tpl["file"])
    if not path.is_file():
        raise FileNotFoundError(f"Shablon fayli yo'q: {path}")
    return path
