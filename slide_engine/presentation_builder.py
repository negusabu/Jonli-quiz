import io
import os
import re
from pathlib import Path

from PIL import Image, ImageOps
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Pt

PLACEHOLDER_RE = re.compile(r"\{\{([A-Z0-9_]+)\}\}")
MEDIA_TOKENS = {"IMAGE", "CHART", "TABLE"}


def _delete_slide(prs: Presentation, idx: int):
    sld_id_lst = prs.slides._sldIdLst
    r_id = sld_id_lst[idx].rId
    prs.part.drop_rel(r_id)
    del sld_id_lst[idx]


def _clone_slide_before_last(prs: Presentation, src_idx: int):
    src = prs.slides[src_idx]
    new_slide = prs.slides.add_slide(src.slide_layout)
    for shp in src.shapes:
        if not shp.has_text_frame:
            continue
        tb = new_slide.shapes.add_textbox(shp.left, shp.top, shp.width, shp.height)
        tf = tb.text_frame
        tf.word_wrap = shp.text_frame.word_wrap
        for p_i, sp in enumerate(shp.text_frame.paragraphs):
            tp = tf.paragraphs[0] if p_i == 0 else tf.add_paragraph()
            tp.alignment = sp.alignment
            if sp.runs:
                r0 = sp.runs[0]
                tr = tp.add_run()
                tr.text = sp.text
                if r0.font.name:
                    tr.font.name = r0.font.name
                if r0.font.size:
                    tr.font.size = r0.font.size
                if r0.font.bold is not None:
                    tr.font.bold = r0.font.bold
                try:
                    if r0.font.color and r0.font.color.rgb:
                        tr.font.color.rgb = r0.font.color.rgb
                except Exception:
                    pass
            else:
                tp.text = sp.text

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


def build_from_template(template_path: Path, planned_slides: list) -> bytes:
    prs = Presentation(str(template_path))
    _match_slide_count(prs, len(planned_slides))

    for slide, slot in zip(prs.slides, planned_slides):
        media_boxes = {}
        to_remove = []

        for shp in list(slide.shapes):
            if not shp.has_text_frame:
                continue
            tokens = PLACEHOLDER_RE.findall(shp.text_frame.text or "")
            if not tokens:
                continue
            media_hit = next((t for t in tokens if t in MEDIA_TOKENS), None)
            if media_hit:
                media_boxes[media_hit] = (shp.left, shp.top, shp.width, shp.height)
                to_remove.append(shp)
            else:
                _replace_text_tokens(shp, slot)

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
