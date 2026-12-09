import json
import re
from pathlib import Path
from pptx import Presentation

BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = BASE_DIR / "presentation_templates"
MANIFEST_PATH = TEMPLATES_DIR / "templates_manifest.json"
TOKEN_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")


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
