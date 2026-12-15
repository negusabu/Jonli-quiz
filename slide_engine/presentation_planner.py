import hashlib
import io
import os
import textwrap
import urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

IMG_CACHE_DIR = Path("/tmp/jeo_slide_imgs")
IMG_CACHE_DIR.mkdir(parents=True, exist_ok=True)
UA = "JeoQuizEdTech/1.0 (https://jeopardy-viym.onrender.com)"


def _clean(val, limit: int = 320) -> str:
    txt = " ".join(str(val or "").split())
    if len(txt) <= limit:
        return txt
    return txt[: limit - 1].rstrip() + "…"


def _hex_rgb(hex_str: str, fallback=(15, 44, 103)):
    s = str(hex_str or "").strip().lstrip("#")
    if len(s) == 6:
        try:
            return tuple(int(s[i : i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            pass
    return fallback


def _download_image_to_local(url: str) -> str:
    if not url or not str(url).startswith(("http://", "https://")):
        return ""
    h = hashlib.sha256(url.encode("utf-8")).hexdigest()[:20]
    out = IMG_CACHE_DIR / f"web_{h}.jpg"
    if out.is_file() and out.stat().st_size > 1500:
        return str(out)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = resp.read(4_000_000)
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        im.thumbnail((1280, 960))
        im.save(out, format="JPEG", quality=88)
        return str(out)
    except Exception:
        return ""


def _render_visual_card(slide: dict, palette: list, idx: int) -> str:
    title = _clean(slide.get("title") or f"Slayd {idx}", 64)
    example = _clean(slide.get("example") or "", 135)
    pts = []
    for c in (slide.get("cards") or [])[:3]:
        if isinstance(c, dict):
            t = _clean(c.get("title") or c.get("text"), 48)
            if t:
                pts.append(t)
    if not pts:
        for kp in (slide.get("key_points") or [])[:3]:
            t = _clean(kp, 48)
            if t:
                pts.append(t)
    if not pts and slide.get("definition"):
        pts.append(_clean(slide.get("definition"), 90))

    key_raw = f"{title}|{'|'.join(pts)}|{example}|{','.join(palette or [])}"
    h = hashlib.sha256(key_raw.encode("utf-8")).hexdigest()[:20]
    out = IMG_CACHE_DIR / f"card_{h}.png"
    if out.is_file() and out.stat().st_size > 1000:
        return str(out)

    pal = palette or ["0F2C67", "1D4ED8", "F59E0B", "FFFFFF", "F1F5F9"]
    c_dark = _hex_rgb(pal[0], (15, 44, 103))
    c_accent = _hex_rgb(pal[1] if len(pal) > 1 else pal[0], (29, 78, 216))
    c_gold = _hex_rgb(pal[2] if len(pal) > 2 else "F59E0B", (245, 158, 11))

    W, H = 960, 720
    img = Image.new("RGB", (W, H), c_dark)
    draw = ImageDraw.Draw(img)

    # Dekorativ doiralar va ramka
    draw.ellipse((W - 340, -120, W + 120, 340), fill=c_accent)
    draw.ellipse((-110, H - 260, 260, H + 110), fill=c_accent)
    draw.rounded_rectangle((36, 36, W - 36, H - 36), radius=28, outline=c_gold, width=4)
    draw.rectangle((68, 72, 190, 82), fill=c_gold)

    font_big = ImageFont.load_default(size=34)
    font_med = ImageFont.load_default(size=24)
    font_sm = ImageFont.load_default(size=21)

    y = 104
    for line in textwrap.wrap(title, width=32)[:3]:
        draw.text((68, y), line, fill=(255, 255, 255), font=font_big)
        y += 44

    y += 18
    for i, pt in enumerate(pts[:3], start=1):
        box_h = 84
        draw.rounded_rectangle((68, y, W - 68, y + box_h), radius=16, fill=(255, 255, 255))
        draw.ellipse((86, y + 18, 134, y + 66), fill=c_gold)
        draw.text((103, y + 28), str(i), fill=c_dark, font=font_med)
        wrapped = textwrap.wrap(pt, width=38)[:2]
        ty = y + (26 if len(wrapped) == 1 else 14)
        for wl in wrapped:
            draw.text((152, ty), wl, fill=(15, 23, 42), font=font_sm)
            ty += 28
        y += box_h + 16

    if example and y < H - 120:
        draw.rounded_rectangle((68, y, W - 68, H - 64), radius=16, fill=c_accent)
        ey = y + 14
        for wl in textwrap.wrap(f"Misol: {example}", width=44)[:3]:
            draw.text((88, ey), wl, fill=(255, 255, 255), font=font_sm)
            ey += 26

    img.save(out, format="PNG")
    return str(out)


def _resolve_slide_image(slide: dict, topic: str, palette: list, idx: int) -> str:
    if slide.get("visual_policy") == "local":
        return _render_visual_card(slide, palette, idx)
    local_p = str(slide.get("image_path") or "").strip()
    if local_p and os.path.isfile(local_p):
        return local_p

    img_url = str(slide.get("image_url") or "").strip()
    if not img_url:
        try:
            from ai_engine import fetch_wiki_image
            q = f"{topic} {slide.get('title', '')}".strip()
            img_url = fetch_wiki_image(q) or fetch_wiki_image(topic)
            if img_url:
                slide["image_url"] = img_url
        except Exception:
            img_url = ""

    if img_url:
        downloaded = _download_image_to_local(img_url)
        if downloaded:
            slide["image_path"] = downloaded
            return downloaded

    card_path = _render_visual_card(slide, palette, idx)
    slide["image_path"] = card_path
    return card_path


def _extract_points(slide: dict) -> list:
    pts = []
    for c in slide.get("cards") or []:
        if not isinstance(c, dict):
            continue
        head = _clean(c.get("title"), 60)
        body = _clean(c.get("text"), 150)
        if head and body:
            pts.append(f"{head}: {body}")
        elif head or body:
            pts.append(head or body)

    if not pts and isinstance(slide.get("key_points"), list):
        pts = [_clean(x, 160) for x in slide["key_points"] if str(x or "").strip()]

    if not pts and isinstance(slide.get("flow_steps"), list):
        pts = [_clean(x, 120) for x in slide["flow_steps"] if str(x or "").strip()]

    comp = slide.get("compare") or {}
    if not pts and isinstance(comp, dict):
        pos = comp.get("positive_steps") or []
        neg = comp.get("negative_steps") or []
        if pos:
            pts.append(_clean(f"{comp.get('positive_title', 'Ijobiy')}: " + " → ".join(map(str, pos)), 160))
        if neg:
            pts.append(_clean(f"{comp.get('negative_title', 'Xatar')}: " + " → ".join(map(str, neg)), 160))

    ex = _clean(slide.get("example") or "", 170)
    if ex:
        ex_line = f"Misol: {ex}" if not ex.lower().startswith("misol") else ex
        if len(pts) < 3:
            pts.append(ex_line)
        else:
            pts[2] = ex_line

    return pts[:3]


def _extract_chart(slide: dict):
    ch = slide.get("chart")
    if isinstance(ch, dict) and ch.get("categories") and ch.get("series"):
        return ch

    cd = slide.get("chart_data") or {}
    points = cd.get("points") if isinstance(cd, dict) else None
    if isinstance(points, list) and points:
        cats, vals = [], []
        for p in points[:8]:
            if not isinstance(p, dict):
                continue
            try:
                v = float(p.get("value"))
            except (TypeError, ValueError):
                continue
            cats.append(_clean(p.get("label") or len(cats) + 1, 28))
            vals.append(v)
        if cats:
            series_name = _clean(cd.get("caption") or "Ko'rsatkich", 40)
            return {"type": "column", "categories": cats, "series": {series_name: vals}}
    return None


def _extract_table(slide: dict):
    tbl = slide.get("table")
    if isinstance(tbl, dict) and isinstance(tbl.get("rows"), list) and len(tbl["rows"]) >= 2:
        return tbl["rows"][:6]
    if isinstance(tbl, list) and len(tbl) >= 2 and isinstance(tbl[0], list):
        return tbl[:6]
    return None


def plan_slide_slots(
    slides: list,
    topic: str = "Taqdimot",
    language: str = "uz",
    palette: list | None = None,
) -> list:
    default_source = {
        "uz": "AI qoralamasi — raqam va manbalarni tekshiring",
        "ru": "Черновик ИИ — проверьте цифры и источники",
        "en": "AI draft — verify figures and primary sources",
    }.get((language or "uz").lower(), "AI qoralamasi — raqam va manbalarni tekshiring")

    planned = []
    total = max(1, len(slides or []))
    for idx, sl in enumerate(slides or [], start=1):
        sl = sl if isinstance(sl, dict) else {}
        pts = _extract_points(sl)
        fbox = sl.get("formula_box") or {}
        formula = _clean(fbox.get("expression"), 140) if isinstance(fbox, dict) else ""
        legend = ", ".join(map(str, fbox.get("legend") or [])) if isinstance(fbox, dict) else ""
        ex = _clean(sl.get("example") or "", 180)
        ex_txt = (f"Misol: {ex}" if not ex.lower().startswith("misol") else ex) if ex else ""

        main_parts = [p for p in [sl.get("main_text"), ex_txt, formula, legend] if str(p or "").strip()]
        if not main_parts and pts:
            main_parts.append(pts[0])

        img_path = _resolve_slide_image(sl, topic, palette or [], idx)

        planned.append(
            {
                "index": idx,
                "TITLE": _clean(sl.get("title") or (topic if idx == 1 else f"{topic} ({idx})"), 110),
                "SUBTITLE": _clean(sl.get("subtitle") or (topic if idx > 1 else f"{total} slaydli taqdimot"), 120),
                "DESCRIPTION": _clean(sl.get("definition") or sl.get("description") or ex_txt, 260),
                "MAIN_TEXT": _clean(" | ".join(main_parts), 360),
                "KEY_POINT_1": pts[0] if len(pts) > 0 else "",
                "KEY_POINT_2": pts[1] if len(pts) > 1 else "",
                "KEY_POINT_3": pts[2] if len(pts) > 2 else "",
                "CONCLUSION": _clean(sl.get("conclusion") or "", 180),
                "SOURCE": _clean(sl.get("source") or default_source, 120),
                "IMAGE_PATH": img_path,
                "CHART": _extract_chart(sl),
                "TABLE": _extract_table(sl),
            }
        )
    return planned
