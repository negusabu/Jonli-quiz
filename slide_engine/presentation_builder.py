import copy
import io
import os
import re
from pathlib import Path

from PIL import Image, ImageOps
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.util import Pt

PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
MEDIA_TOKENS = {"IMAGE", "CHART", "TABLE"}
PAGE_BADGE_RE = re.compile(r"^\d{1,3}(?:\s*/\s*\d{1,3})?$")


def _delete_slide(prs: Presentation, idx: int):
    sld_id_lst = prs.slides._sldIdLst
    r_id = sld_id_lst[idx].rId
    prs.part.drop_rel(r_id)
    del sld_id_lst[idx]


def _clone_slide_before_last(prs: Presentation, src_idx: int):
    src = prs.slides[src_idx]
    new_slide = prs.slides.add_slide(src.slide_layout)

    # Shablondagi fon va dekorativ shakllarni (rel ID siz) nusxalash
    for shp in src.shapes:
        xml_bytes = shp._element.xml
        if "r:embed=" in xml_bytes or "r:link=" in xml_bytes or "r:id=" in xml_bytes:
            continue
        new_el = copy.deepcopy(shp._element)
        new_slide.shapes._spTree.insert_element_before(new_el, "p:extLst")

    sld_id_lst = prs.slides._sldIdLst
    added = sld_id_lst[-1]
    sld_id_lst.remove(added)
    sld_id_lst.insert(len(sld_id_lst) - 1, added)


def _match_slide_count(prs: Presentation, target: int):
    target = max(1, int(target))
    cur = len(prs.slides)
    if cur == target:
        return

    if cur > target:
        if target == 1:
            keep = {0}
        elif target == 2:
            keep = {0, cur - 1}
        else:
            mids = list(range(1, cur - 1))
            need_mid = target - 2
            step = len(mids) / need_mid
            chosen_mid = [mids[min(len(mids) - 1, int(i * step))] for i in range(need_mid)]
            keep = {0, cur - 1, *chosen_mid}
        for i in range(cur - 1, -1, -1):
            if i not in keep:
                _delete_slide(prs, i)
        return

    src_mid = 1 if cur >= 3 else 0
    while len(prs.slides) < target:
        _clone_slide_before_last(prs, src_mid)
        if cur >= 4:
            src_mid = 1 + (src_mid % (cur - 2))


def _remove_shape(shape):
    el = shape._element
    parent = el.getparent()
    if parent is not None:
        parent.remove(el)


def _fit_image_stream(img_path: str, box_w: int, box_h: int) -> io.BytesIO:
    im = Image.open(img_path).convert("RGB")
    ratio = max(0.25, min(4.0, float(box_w) / max(1.0, float(box_h))))
    target_w = 1000
    target_h = max(250, int(round(target_w / ratio)))
    fitted = ImageOps.fit(im, (target_w, target_h), method=Image.Resampling.LANCZOS, centering=(0.5, 0.45))
    buf = io.BytesIO()
    fitted.save(buf, format="JPEG", quality=90)
    buf.seek(0)
    return buf


def _add_native_chart(slide, box, chart_spec: dict):
    left, top, width, height = box
    cdata = CategoryChartData()
    cdata.categories = [str(c) for c in chart_spec["categories"]]
    for s_name, vals in (chart_spec.get("series") or {}).items():
        cdata.add_series(str(s_name), vals)
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, left, top, width, height, cdata)


def _add_native_table(slide, box, rows: list):
    left, top, width, height = box
    n_rows = len(rows)
    n_cols = max(len(r) for r in rows)
    tbl = slide.shapes.add_table(n_rows, n_cols, left, top, width, height).table
    for r_i, row in enumerate(rows):
        for c_i in range(n_cols):
            cell = tbl.cell(r_i, c_i)
            cell.text = str(row[c_i]) if c_i < len(row) else ""
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(11 if r_i > 0 else 12)
                    run.font.bold = r_i == 0


def _replace_text_tokens(shape, slot: dict):
    tf = shape.text_frame
    for p in tf.paragraphs:
        orig = p.text
        if "{{" not in orig:
            continue
        new_txt = PLACEHOLDER_RE.sub(lambda m: str(slot.get(m.group(1), "")), orig).strip()
        if p.runs:
            p.runs[0].text = new_txt
            for extra in p.runs[1:]:
                extra.text = ""
            if len(new_txt) > 130 and p.runs[0].font.size:
                cur_pt = p.runs[0].font.size.pt
                p.runs[0].font.size = Pt(max(11.0, round(cur_pt * 0.82, 1)))
        else:
            p.text = new_txt


# === TEGSIZ SHABLONLAR (011-066) UCHUN AVTO-TO'LDIRISH ===
def _capture_para_style(p) -> dict:
    style = {"name": None, "size": None, "bold": None, "italic": None, "rgb": None, "align": p.alignment}
    if p.font.size:
        style["size"] = p.font.size.pt
    if p.font.name:
        style["name"] = p.font.name
    if p.font.bold is not None:
        style["bold"] = p.font.bold
    if p.font.italic is not None:
        style["italic"] = p.font.italic
    for r in p.runs:
        if r.font.name and not style["name"]:
            style["name"] = r.font.name
        if r.font.size and not style["size"]:
            style["size"] = r.font.size.pt
        if r.font.bold is not None and style["bold"] is None:
            style["bold"] = r.font.bold
        if r.font.italic is not None and style["italic"] is None:
            style["italic"] = r.font.italic
        try:
            if r.font.color and r.font.color.rgb and not style["rgb"]:
                style["rgb"] = r.font.color.rgb
        except Exception:
            pass
    return style


def _apply_para_text(p, text: str, style: dict, scale: float = 1.0):
    if style.get("align") is not None:
        p.alignment = style["align"]
    if p.runs:
        r0 = p.runs[0]
        r0.text = text
        for extra in p.runs[1:]:
            extra.text = ""
    else:
        r0 = p.add_run()
        r0.text = text

    if style.get("name"):
        r0.font.name = style["name"]
    if style.get("bold") is not None:
        r0.font.bold = style["bold"]
    if style.get("italic") is not None:
        r0.font.italic = style["italic"]
    if style.get("rgb"):
        try:
            r0.font.color.rgb = style["rgb"]
        except Exception:
            pass
    if style.get("size"):
        new_pt = max(9.5, round(float(style["size"]) * scale, 1))
        r0.font.size = Pt(new_pt)


def _max_font_pt(shp) -> float:
    best = 0.0
    for p in shp.text_frame.paragraphs:
        if p.font.size and p.font.size.pt > best:
            best = p.font.size.pt
        for r in p.runs:
            if r.font.size and r.font.size.pt > best:
                best = r.font.size.pt
    return best or 14.0


def _write_shape_lines(shp, lines: list[str]):
    tf = shp.text_frame
    tf.word_wrap = True
    clean_lines = [str(x).strip() for x in lines if str(x or "").strip()]
    orig_len = max(1, len((tf.text or "").strip()))

    if not clean_lines:
        for p in tf.paragraphs:
            if p.runs:
                p.runs[0].text = ""
                for extra in p.runs[1:]:
                    extra.text = ""
            else:
                p.text = ""
        return

    new_len = sum(len(x) for x in clean_lines)
    ratio = orig_len / max(1, new_len)
    scale = 1.0 if ratio >= 0.85 else max(0.72, min(0.95, ratio ** 0.35))

    base_style = _capture_para_style(tf.paragraphs[0])
    while len(tf.paragraphs) < len(clean_lines):
        tf.add_paragraph()

    for i, line in enumerate(clean_lines):
        st = _capture_para_style(tf.paragraphs[i]) if i < len(tf.paragraphs) else base_style
        if not st.get("size"):
            st = base_style
        _apply_para_text(tf.paragraphs[i], line, st, scale=scale)

    for extra_p in tf.paragraphs[len(clean_lines):]:
        if extra_p.runs:
            for r in extra_p.runs:
                r.text = ""
        else:
            extra_p.text = ""


def _write_card_shape(shp, text: str):
    tf = shp.text_frame
    non_empty = [p for p in tf.paragraphs if (p.text or "").strip()]
    if len(non_empty) >= 2 and len(non_empty[0].text.strip()) <= 45:
        head_style = _capture_para_style(non_empty[0])
        body_style = _capture_para_style(non_empty[1])
        if ":" in text[:55]:
            head, body = [x.strip() for x in text.split(":", 1)]
        else:
            words = text.split()
            head = " ".join(words[:3]).rstrip(".,;:")
            body = text
        scale = 0.85 if len(body) > 110 else 1.0
        _apply_para_text(tf.paragraphs[0], head, head_style, scale=1.0)
        _apply_para_text(tf.paragraphs[1], body, body_style, scale=scale)
        for extra_p in tf.paragraphs[2:]:
            for r in extra_p.runs:
                r.text = ""
            if not extra_p.runs:
                extra_p.text = ""
        return
    _write_shape_lines(shp, [text])


def _fill_tagless_slide(slide, slot: dict, slide_idx: int, total_slides: int, slide_area: int):
    # 1. Kontent rasmni almashtirish (fon va kichik ikonkalarga tegmasdan)
    img_path = slot.get("IMAGE_PATH") or ""
    if img_path and os.path.isfile(img_path):
        pic_candidates = []
        for shp in slide.shapes:
            if shp.shape_type == MSO_SHAPE_TYPE.PICTURE:
                area_ratio = (shp.width * shp.height) / max(1, slide_area)
                if 0.10 <= area_ratio <= 0.78 and shp.width >= 1_200_000 and shp.height >= 1_200_000:
                    pic_candidates.append((area_ratio, shp))
        if pic_candidates:
            pic_candidates.sort(key=lambda x: x[0], reverse=True)
            _, target_pic = pic_candidates[0]
            l, t, w, h = target_pic.left, target_pic.top, target_pic.width, target_pic.height
            _remove_shape(target_pic)
            stream = _fit_image_stream(img_path, w, h)
            slide.shapes.add_picture(stream, l, t, width=w, height=h)

    # 2. Matnli shakllarni tahlil qilish
    text_shapes = []
    for shp in slide.shapes:
        if not shp.has_text_frame:
            continue
        raw = " ".join((shp.text_frame.text or "").split())
        if not raw or PAGE_BADGE_RE.match(raw):
            continue
        text_shapes.append(shp)

    if not text_shapes:
        return

    # Eng katta shriftli blokni Sarlavha (TITLE) deb olish
    title_shp = max(text_shapes, key=lambda s: (_max_font_pt(s), -s.top))
    _write_shape_lines(title_shp, [slot.get("TITLE") or ""])

    others = sorted(
        [s for s in text_shapes if s is not title_shp],
        key=lambda s: (round(s.top / 300000), s.left),
    )
    if not others:
        return

    if slide_idx == 1:
        _write_shape_lines(others[0], [slot.get("SUBTITLE") or slot.get("DESCRIPTION") or ""])
        if len(others) >= 2:
            _write_shape_lines(others[1], [slot.get("DESCRIPTION") or slot.get("SOURCE") or ""])
        for extra in others[2:]:
            _write_shape_lines(extra, [])
        return

    if slide_idx == total_slides:
        summary_chunks = [
            x for x in [
                slot.get("CONCLUSION"),
                slot.get("KEY_POINT_1"),
                slot.get("KEY_POINT_2"),
                slot.get("SOURCE"),
            ] if str(x or "").strip()
        ]
        if len(others) == 1:
            _write_shape_lines(others[0], summary_chunks)
        else:
            for i, shp in enumerate(others):
                _write_card_shape(shp, summary_chunks[i]) if i < len(summary_chunks) else _write_shape_lines(shp, [])
        return

    # Asosiy kontent slaydlari (2 .. N-1)
    chunks = []
    for k in ("DESCRIPTION", "KEY_POINT_1", "KEY_POINT_2", "KEY_POINT_3", "CONCLUSION"):
        val = str(slot.get(k) or "").strip()
        if val and val not in chunks:
            chunks.append(val)
    if not chunks and slot.get("MAIN_TEXT"):
        chunks.append(str(slot["MAIN_TEXT"]).strip())

    if len(others) == 1:
        _write_shape_lines(others[0], chunks)
    else:
        for i, shp in enumerate(others):
            if i < len(chunks):
                _write_card_shape(shp, chunks[i])
            else:
                _write_shape_lines(shp, [])


def build_from_template(template_path: Path, planned_slides: list) -> bytes:
    prs = Presentation(str(template_path))
    _match_slide_count(prs, len(planned_slides))
    total = len(planned_slides)
    slide_area = int(prs.slide_width) * int(prs.slide_height)

    for idx, (slide, slot) in enumerate(zip(prs.slides, planned_slides), start=1):
        media_boxes = {}
        to_remove = []
        has_tokens = False

        for shp in list(slide.shapes):
            if not shp.has_text_frame:
                continue
            tokens = PLACEHOLDER_RE.findall(shp.text_frame.text or "")
            if not tokens:
                continue
            has_tokens = True
            media_hit = next((t for t in tokens if t in MEDIA_TOKENS), None)
            if media_hit:
                media_boxes[media_hit] = (shp.left, shp.top, shp.width, shp.height)
                to_remove.append(shp)
            else:
                _replace_text_tokens(shp, slot)

        if not has_tokens:
            _fill_tagless_slide(slide, slot, idx, total, slide_area)
            continue

        for shp in to_remove:
            _remove_shape(shp)

        img_path = slot.get("IMAGE_PATH") or ""
        if "IMAGE" in media_boxes and img_path and os.path.isfile(img_path):
            l, t, w, h = media_boxes["IMAGE"]
            stream = _fit_image_stream(img_path, w, h)
            slide.shapes.add_picture(stream, l, t, width=w, height=h)

        if "CHART" in media_boxes and slot.get("CHART"):
            _add_native_chart(slide, media_boxes["CHART"], slot["CHART"])

        if "TABLE" in media_boxes and slot.get("TABLE"):
            _add_native_table(slide, media_boxes["TABLE"], slot["TABLE"])

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()
