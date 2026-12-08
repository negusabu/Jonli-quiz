#!/usr/bin/env python3
"""
Jeopardy Quiz - template generator.

Fills one of the 10 PPTX templates with user content and writes an editable .pptx.

Usage (CLI):
    python template_generator.py --content content.json --out result.pptx
    python template_generator.py --content content.json --out result.pptx --template 005
    python template_generator.py --list

Content JSON (all keys optional):
    {
      "topic": "iqtisodiyot",              # used to pick a template when --template is not given
      "title": "...", "subtitle": "...", "description": "...", "main_text": "...",
      "key_points": ["...", "...", "..."],  # -> KEY_POINT_1..3
      "conclusion": "...", "source": "...",
      "image": "/path/to/picture.jpg",      # -> every IMAGE slot (cropped to fit)
      "images": ["a.jpg", "b.jpg"],         # optional: used in order across IMAGE slots
      "chart": {"type": "bar", "categories": ["A", "B"], "series": {"2025": [1, 2]}},
      "table": {"rows": [["Ko'rsatkich", "Qiymat"], ["Daromad", "120"]]}
    }

Chart types: bar, column, line, pie.

Python API:
    from template_generator import generate
    report = generate(content_dict, "out.pptx", template_id="001")  # or template_id=None
"""
import argparse
import copy
import json
import os
import re
import sys

from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST_PATH = os.path.join(HERE, "templates_manifest.json")
PH_RE = re.compile(r"\{\{([A-Z_0-9]+)\}\}")

# content key -> placeholder name used in templates
TEXT_KEYS = {
    "title": "TITLE",
    "subtitle": "SUBTITLE",
    "description": "DESCRIPTION",
    "main_text": "MAIN_TEXT",
    "conclusion": "CONCLUSION",
    "source": "SOURCE",
}
CHART_TYPES = {
    "bar": XL_CHART_TYPE.BAR_CLUSTERED,
    "column": XL_CHART_TYPE.COLUMN_CLUSTERED,
    "line": XL_CHART_TYPE.LINE_MARKERS,
    "pie": XL_CHART_TYPE.PIE,
}


def load_manifest():
    with open(MANIFEST_PATH, encoding="utf-8") as f:
        return json.load(f)


def select_template(manifest, topic=None, template_id=None):
    """Return the manifest entry for an explicit id, else the first template matching the topic, else 001."""
    entries = manifest["templates"]
    if template_id:
        tid = str(template_id).zfill(3)
        for e in entries:
            if e["id"] == tid:
                return e
        raise ValueError(f"Template {tid} topilmadi. Mavjud: {[e['id'] for e in entries]}")
    if topic:
        t = topic.strip().lower()
        for e in entries:
            if t in [x.lower() for x in e["topics"]]:
                return e
    return entries[0]


def _key_values(content):
    """Map placeholder names to plain text values from the content dict."""
    values = {}
    for k, ph in TEXT_KEYS.items():
        if content.get(k):
            values[ph] = str(content[k])
    for i, kp in enumerate(content.get("key_points") or [], start=1):
        values[f"KEY_POINT_{i}"] = str(kp)
    return values


def _set_paragraph_text(paragraph, text):
    runs = paragraph.runs
    if not runs:
        paragraph.text = text
        return
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def _fill_text_frame(text_frame, values):
    """Replace placeholders inside one text frame. Returns the set of placeholder names found."""
    found = set()
    for p in list(text_frame.paragraphs):
        full = "".join(r.text for r in p.runs)
        names = PH_RE.findall(full)
        if not names:
            continue
        found.update(names)
        # a placeholder that is the whole paragraph gets the value; mixed text is replaced inline
        new = full
        for n in names:
            new = new.replace("{{" + n + "}}", values.get(n, ""))
        lines = new.split("\n")
        _set_paragraph_text(p, lines[0])
        # extra lines become new paragraphs with the same formatting
        anchor = p._p
        for line in lines[1:]:
            clone = copy.deepcopy(p._p)
            anchor.addnext(clone)
            anchor = clone
            from pptx.text.text import _Paragraph
            _set_paragraph_text(_Paragraph(clone, p._parent), line)
    return found


def _cover_crop_picture(slide, image_path, left, top, width, height):
    """Insert image covering the box, cropping the overflow instead of stretching it."""
    with Image.open(image_path) as im:
        iw, ih = im.size
    box_ratio = width / height
    img_ratio = iw / ih
    pic = slide.shapes.add_picture(image_path, left, top, width, height)
    if img_ratio > box_ratio:
        excess = 1 - box_ratio / img_ratio
        pic.crop_left = excess / 2
        pic.crop_right = excess / 2
    elif img_ratio < box_ratio:
        excess = 1 - img_ratio / box_ratio
        pic.crop_top = excess / 2
        pic.crop_bottom = excess / 2
    return pic


def _slide_is_dark(slide):
    """True when the slide has a solid dark background (luminance < 0.5)."""
    try:
        fill = slide.background.fill
        if fill.type is None or fill.fore_color.type is None:
            return False
        rgb = fill.fore_color.rgb
        lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255
        return lum < 0.5
    except Exception:
        return False


def _add_chart(slide, spec, left, top, width, height):
    kind = CHART_TYPES.get(spec.get("type", "column"), XL_CHART_TYPE.COLUMN_CLUSTERED)
    cd = CategoryChartData()
    cd.categories = list(spec["categories"])
    for name, vals in spec["series"].items():
        cd.add_series(name, list(vals))
    gf = slide.shapes.add_chart(kind, left, top, width, height, cd)
    chart = gf.chart
    chart.font.size = Pt(12)
    if _slide_is_dark(slide):
        # text on dark slides must be light, or axis labels and titles disappear
        chart.font.color.rgb = RGBColor(0xE6, 0xED, 0xF7)
    chart.has_legend = len(spec["series"]) > 1 or kind == XL_CHART_TYPE.PIE
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
    return gf


def _add_table(slide, spec, left, top, width, height):
    rows = spec["rows"]
    n_rows, n_cols = len(rows), max(len(r) for r in rows)
    gf = slide.shapes.add_table(n_rows, n_cols, left, top, width, height)
    tbl = gf.table
    for r, row in enumerate(rows):
        for c in range(n_cols):
            cell = tbl.cell(r, c)
            cell.text = str(row[c]) if c < len(row) else ""
            for p in cell.text_frame.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(12)
                    run.font.bold = r == 0
    return gf


def _current_font_pt(shape, default=14.0):
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            if r.font.size:
                return r.font.size.pt
    return default


def _needed_height_pt(shape, text, font_pt):
    width_pt = shape.width / 12700
    chars_per_line = max(1, int(width_pt / (font_pt * 0.55)))
    lines = sum(max(1, -(-len(part) // chars_per_line)) for part in text.split("\n"))
    return lines * font_pt * 1.2


def _fit_shape(shape, min_pt=12.0):
    """Shrink runs in a text shape until the estimated text height fits its box. Returns final size or None."""
    text = shape.text_frame.text
    if not text or shape.height is None:
        return None
    size = _current_font_pt(shape)
    box_pt = shape.height / 12700
    if _needed_height_pt(shape, text, size) <= box_pt * 1.05:
        return size
    while size > min_pt and _needed_height_pt(shape, text, size) > box_pt * 1.05:
        size -= 1
        for p in shape.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = Pt(size)
    return size


def generate(content, out_path, template_id=None, manifest=None):
    manifest = manifest or load_manifest()
    entry = select_template(manifest, content.get("topic"), template_id or content.get("template"))
    prs = Presentation(os.path.join(HERE, entry["file"]))
    values = _key_values(content)
    report = {"template": entry["id"], "name": entry["name"], "filled": sorted(values),
              "unfilled": [], "warnings": []}

    images = list(content.get("images") or ([content["image"]] if content.get("image") else []))
    chart_spec = content.get("chart")
    table_spec = content.get("table")
    slots_used = {"IMAGE": 0, "CHART": False, "TABLE": False}

    for slide in prs.slides:
        for shape in list(slide.shapes):
            if not shape.has_text_frame:
                continue
            full = shape.text_frame.text
            names = set(PH_RE.findall(full))
            if not names:
                continue
            # IMAGE / CHART / TABLE slots: replace the placeholder shape with the real object
            if names & {"IMAGE", "CHART", "TABLE"}:
                slot = next(iter(names & {"IMAGE", "CHART", "TABLE"}))
                l, t, w, h = shape.left, shape.top, shape.width, shape.height
                slide_no = list(prs.slides).index(slide) + 1
                if slot == "IMAGE" and images:
                    path_ = images[slots_used["IMAGE"] % len(images)]
                    shape._element.getparent().remove(shape._element)
                    _cover_crop_picture(slide, path_, l, t, w, h)
                    slots_used["IMAGE"] += 1
                    continue
                if slot == "CHART" and chart_spec and not slots_used["CHART"]:
                    shape._element.getparent().remove(shape._element)
                    _add_chart(slide, chart_spec, l, t, w, h)
                    slots_used["CHART"] = True
                    continue
                if slot == "TABLE" and table_spec and not slots_used["TABLE"]:
                    shape._element.getparent().remove(shape._element)
                    _add_table(slide, table_spec, l, t, w, h)
                    slots_used["TABLE"] = True
                    continue
                # no content for this slot: clear the placeholder text, keep the empty panel
                report["unfilled"].append(f"{slot} (slayd {slide_no})")
                shape.text_frame.text = ""
                continue

            slide_no = list(prs.slides).index(slide) + 1
            for n in sorted(names - set(values)):
                report["unfilled"].append(f"{n} (slayd {slide_no})")
            # missing values are cleared so raw {{...}} never reaches the audience
            _fill_text_frame(shape.text_frame, values)
            text_now = shape.text_frame.text
            if text_now:
                original = _current_font_pt(shape)
                final = _fit_shape(shape)
                if final is not None and final < original:
                    report["warnings"].append(
                        f"slayd {slide_no}: matn sig'dirish uchun {original:g}pt dan {final:g}pt gacha kichraytirildi")
                    if final <= 12 and _needed_height_pt(shape, text_now, final) > shape.height / 12700 * 1.05:
                        report["warnings"].append(f"slayd {slide_no}: matn hali ham sig'maydi, qisqartiring")

    report["images_inserted"] = slots_used["IMAGE"]
    report["chart"] = slots_used["CHART"]
    report["table"] = slots_used["TABLE"]
    if images and not slots_used["IMAGE"]:
        report["warnings"].append("rasm berildi, lekin IMAGE joyi topilmadi")
    if chart_spec and not slots_used["CHART"]:
        report["warnings"].append("diagramma berildi, lekin CHART joyi topilmadi")
    if table_spec and not slots_used["TABLE"]:
        report["warnings"].append("jadval berildi, lekin TABLE joyi topilmadi")

    prs.save(out_path)
    report["output"] = out_path
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fill a Jeopardy Quiz PPTX template with content")
    ap.add_argument("--content", help="content JSON file")
    ap.add_argument("--out", help="output .pptx path")
    ap.add_argument("--template", help="template id (001-010); default: chosen by topic")
    ap.add_argument("--list", action="store_true", help="list available templates and exit")
    args = ap.parse_args(argv)

    manifest = load_manifest()
    if args.list:
        for e in manifest["templates"]:
            print(f"{e['id']}  {e['name']:<22} {e['category']:<12} topics: {', '.join(e['topics'])}")
        return 0
    if not args.content or not args.out:
        ap.error("--content and --out are required")
    with open(args.content, encoding="utf-8") as f:
        content = json.load(f)
    report = generate(content, args.out, template_id=args.template, manifest=manifest)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
