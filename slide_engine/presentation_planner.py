def _clean(val, limit: int = 320) -> str:
    txt = " ".join(str(val or "").split())
    if len(txt) <= limit:
        return txt
    return txt[: limit - 1].rstrip() + "…"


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


def plan_slide_slots(slides: list, topic: str = "Taqdimot", language: str = "uz") -> list:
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

        main_parts = [p for p in [sl.get("main_text"), formula, legend] if str(p or "").strip()]
        if not main_parts and len(pts) == 1:
            main_parts.append(pts[0])

        planned.append(
            {
                "index": idx,
                "TITLE": _clean(sl.get("title") or (topic if idx == 1 else f"{topic} ({idx})"), 110),
                "SUBTITLE": _clean(sl.get("subtitle") or (topic if idx > 1 else f"{total} slaydli taqdimot"), 120),
                "DESCRIPTION": _clean(sl.get("definition") or sl.get("description") or "", 260),
                "MAIN_TEXT": _clean(" | ".join(main_parts), 340),
                "KEY_POINT_1": pts[0] if len(pts) > 0 else "",
                "KEY_POINT_2": pts[1] if len(pts) > 1 else "",
                "KEY_POINT_3": pts[2] if len(pts) > 2 else "",
                "CONCLUSION": _clean(sl.get("conclusion") or "", 180),
                "SOURCE": _clean(sl.get("source") or default_source, 120),
                "IMAGE_PATH": sl.get("image_path") or "",
                "CHART": _extract_chart(sl),
                "TABLE": _extract_table(sl),
            }
        )
    return planned
