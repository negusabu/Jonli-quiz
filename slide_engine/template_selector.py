import json
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "presentation_templates"
MANIFEST_PATH = TEMPLATES_DIR / "templates_manifest.json"


def load_manifest() -> dict:
    if not MANIFEST_PATH.is_file():
        return {"version": "1.0", "count": 0, "templates": []}
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))


def list_templates() -> list:
    return list(load_manifest().get("templates") or [])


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

    words = set((topic or "").lower().replace("-", " ").split())
    best_tpl = templates[0]
    best_score = -1

    for tpl in templates:
        score = 0
        for kw in tpl.get("topics") or []:
            k = str(kw).lower()
            if k in (topic or "").lower():
                score += 4
            elif any(w[:5] == k[:5] for w in words if len(w) >= 4 and len(k) >= 4):
                score += 2
        cat = str(tpl.get("category", "")).lower()
        if cat and cat in (topic or "").lower():
            score += 2
        if score > best_score:
            best_score = score
            best_tpl = tpl

    return best_tpl


def resolve_template_path(tpl: dict) -> Path:
    path = TEMPLATES_DIR / str(tpl["file"])
    if not path.is_file():
        raise FileNotFoundError(f"Shablon fayli yo'q: {path}")
    return path
