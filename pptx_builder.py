import io
import re
import zipfile
from xml.sax.saxutils import escape as xml_escape

TONE_PALETTE = {
    "blue": {
        "fill": "EFF6FF",
        "border": "60A5FA",
        "badge": "1D4ED8",
        "title": "0F2C67",
    },
    "green": {
        "fill": "ECFDF5",
        "border": "34D399",
        "badge": "059669",
        "title": "065F46",
    },
    "gold": {
        "fill": "FFFBEB",
        "border": "FBBF24",
        "badge": "D97706",
        "title": "92400E",
    },
    "red": {
        "fill": "FEF2F2",
        "border": "F87171",
        "badge": "DC2626",
        "title": "991B1B",
    },
}


def _esc(val) -> str:
    return xml_escape(str(val or "")).replace("\r", " ").replace("\n", " ")


def _p_xml(text: str, sz: int = 1400, color: str = "1E293B", bold: bool = False, align: str = "l") -> str:
    b_attr = ' b="1"' if bold else ""
    safe = _esc(text)
    return (
        f'<a:p><a:pPr algn="{align}"/>'
        f'<a:r><a:rPr lang="uz-UZ" sz="{sz}"{b_attr}>'
        f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
        f'</a:rPr><a:t>{safe}</a:t></a:r></a:p>'
    )


def _shape_box(
    shape_id: int,
    name: str,
    x: int,
    y: int,
    cx: int,
    cy: int,
    paragraphs: list,
    fill_hex: str = "",
    border_hex: str = "",
    border_w: int = 12700,
    rounded: bool = True,
    anchor: str = "t",
    pad_lr: int = 110000,
    pad_tb: int = 75000,
) -> str:
    geom = "roundRect" if rounded else "rect"
    fill_xml = (
        f'<a:solidFill><a:srgbClr val="{fill_hex}"/></a:solidFill>'
        if fill_hex
        else "<a:noFill/>"
    )
    ln_xml = (
        f'<a:ln w="{border_w}"><a:solidFill><a:srgbClr val="{border_hex}"/></a:solidFill></a:ln>'
        if border_hex
        else "<a:ln><a:noFill/></a:ln>"
    )
    body_xml = "\n".join(paragraphs) if paragraphs else _p_xml("")
    return f"""
      <p:sp>
        <p:nvSpPr>
          <p:cNvPr id="{shape_id}" name="{_esc(name)}"/>
          <p:cNvSpPr/>
          <p:nvPr/>
        </p:nvSpPr>
        <p:spPr>
          <a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>
          <a:prstGeom prst="{geom}"><a:avLst/></a:prstGeom>
          {fill_xml}
          {ln_xml}
        </p:spPr>
        <p:txBody>
          <a:bodyPr wrap="square" anchor="{anchor}" lIns="{pad_lr}" rIns="{pad_lr}" tIns="{pad_tb}" bIns="{pad_tb}"/>
          <a:lstStyle/>
          {body_xml}
        </p:txBody>
      </p:sp>"""


def _write_pptx_scaffold(zf: zipfile.ZipFile, num_slides: int):
    slide_overrides = "\n".join(
        f'  <Override PartName="/ppt/slides/slide{i+1}.xml" '
        f'ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(num_slides)
    )
    content_types = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
  <Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
  <Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
{slide_overrides}
</Types>"""
    zf.writestr("[Content_Types].xml", content_types)

    zf.writestr(
        "_rels/.rels",
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>""",
    )

    sld_ids = "\n".join(
        f'    <p:sldId id="{256 + i}" r:id="rId{i + 2}"/>' for i in range(num_slides)
    )
    zf.writestr(
        "ppt/presentation.xml",
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
  <p:sldIdLst>
{sld_ids}
  </p:sldIdLst>
  <p:sldSz cx="12192000" cy="6858000"/>
  <p:notesSz cx="6858000" cy="9144000"/>
</p:presentation>""",
    )

    rel_lines = [
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]
    for i in range(num_slides):
        rel_lines.append(
            f'<Relationship Id="rId{i + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i + 1}.xml"/>'
        )
    zf.writestr(
        "ppt/_rels/presentation.xml.rels",
        f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  {chr(10).join(rel_lines)}
</Relationships>""",
    )

    zf.writestr(
        "ppt/theme/theme1.xml",
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="EdTechAcademic">
  <a:themeElements>
    <a:clrScheme name="AcademicLight">
      <a:dk1><a:srgbClr val="0F2C67"/></a:dk1>
      <a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>
      <a:dk2><a:srgbClr val="1E293B"/></a:dk2>
      <a:lt2><a:srgbClr val="F4F7FB"/></a:lt2>
      <a:accent1><a:srgbClr val="1D4ED8"/></a:accent1>
      <a:accent2><a:srgbClr val="059669"/></a:accent2>
      <a:accent3><a:srgbClr val="F59E0B"/></a:accent3>
      <a:accent4><a:srgbClr val="DC2626"/></a:accent4>
      <a:accent5><a:srgbClr val="0284C7"/></a:accent5>
      <a:accent6><a:srgbClr val="7C3AED"/></a:accent6>
      <a:hlink><a:srgbClr val="2563EB"/></a:hlink>
      <a:folHlink><a:srgbClr val="4F46E5"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="AcademicFont">
      <a:majorFont><a:latin typeface="Calibri"/></a:majorFont>
      <a:minorFont><a:latin typeface="Calibri"/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="AcademicFmt">
      <a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>
      <a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>
      <a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
      <a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>
    </a:fmtScheme>
  </a:themeElements>
</a:theme>""",
    )

    zf.writestr(
        "ppt/slideMasters/slideMaster1.xml",
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>
  <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
</p:sldMaster>""",
    )
    zf.writestr(
        "ppt/slideMasters/_rels/slideMaster1.xml.rels",
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
</Relationships>""",
    )
    zf.writestr(
        "ppt/slideLayouts/slideLayout1.xml",
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank">
  <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/></p:spTree></p:cSld>
</p:sldLayout>""",
    )
    zf.writestr(
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
        """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
</Relationships>""",
    )


def _render_slide_xml(slide: dict, idx: int, total: int) -> str:
    shapes = []
    sid = 2

    # 1. Yuqori dekorativ lenta va sarlavha qutisi (#0F2C67)
    title = str(slide.get("title") or f"{idx + 1}-slayd")
    subtitle = str(slide.get("subtitle") or "")
    header_paras = [_p_xml(title, sz=2200, color="FFFFFF", bold=True, align="l")]
    if subtitle:
        header_paras.append(_p_xml(subtitle, sz=1300, color="FDE047", bold=True, align="l"))

    shapes.append(
        _shape_box(
            sid,
            "HeaderBanner",
            450000,
            240000,
            11292000,
            820000 if subtitle else 660000,
            header_paras,
            fill_hex="0F2C67",
            border_hex="1D4ED8",
            border_w=19050,
            rounded=True,
            anchor="ctr",
            pad_lr=180000,
            pad_tb=80000,
        )
    )
    sid += 1

    cursor_y = 1140000 if subtitle else 980000
    bottom_limit = 5560000

    # 2. Ta'rif bloki (agar mavjud bo'lsa)
    definition = str(slide.get("definition") or "").strip()
    if definition:
        def_h = 760000
        shapes.append(
            _shape_box(
                sid,
                "DefinitionBox",
                450000,
                cursor_y,
                11292000,
                def_h,
                [_p_xml(definition, sz=1450, color="0F2C67", bold=False)],
                fill_hex="EFF6FF",
                border_hex="60A5FA",
                border_w=15875,
                rounded=True,
                anchor="ctr",
            )
        )
        sid += 1
        cursor_y += def_h + 110000

    # 3. Markaziy formula / asosiy qoida qutisi
    fbox = slide.get("formula_box") or {}
    expr = str(fbox.get("expression") or "").strip() if isinstance(fbox, dict) else ""
    if expr:
        legend = fbox.get("legend") or []
        f_paras = [_p_xml(expr, sz=1900, color="0F2C67", bold=True, align="ctr")]
        if legend:
            leg_line = "   |   ".join(str(x) for x in legend[:4])
            f_paras.append(_p_xml(leg_line, sz=1250, color="78350F", bold=False, align="ctr"))
        f_h = 840000 if legend else 620000
        shapes.append(
            _shape_box(
                sid,
                "FormulaBox",
                450000,
                cursor_y,
                11292000,
                f_h,
                f_paras,
                fill_hex="FFFBEB",
                border_hex="F59E0B",
                border_w=22225,
                rounded=True,
                anchor="ctr",
            )
        )
        sid += 1
        cursor_y += f_h + 110000

    # 4. Sabab-oqibat jarayon zanjiri (flow_steps)
    flow_steps = [str(x).strip() for x in (slide.get("flow_steps") or []) if str(x).strip()][:4]
    if flow_steps:
        n_steps = len(flow_steps)
        gap = 160000
        step_w = (11292000 - gap * (n_steps - 1)) // n_steps
        step_h = 640000
        step_tones = ["blue", "gold", "green", "blue"]
        for i, st_txt in enumerate(flow_steps):
            pal = TONE_PALETTE[step_tones[i % len(step_tones)]]
            prefix = f"{i + 1}. " if i == n_steps - 1 else f"{i + 1}. "
            suffix = "  →" if i < n_steps - 1 else ""
            sx = 450000 + i * (step_w + gap)
            shapes.append(
                _shape_box(
                    sid,
                    f"FlowStep{i+1}",
                    sx,
                    cursor_y,
                    step_w,
                    step_h,
                    [_p_xml(f"{prefix}{st_txt}{suffix}", sz=1300, color=pal["title"], bold=True, align="ctr")],
                    fill_hex=pal["fill"],
                    border_hex=pal["border"],
                    rounded=True,
                    anchor="ctr",
                )
            )
            sid += 1
        cursor_y += step_h + 110000

    # 5. Ijobiy va Salbiy taqqoslash bloklari (Yashil va Qizil lentalar)
    comp = slide.get("compare") or {}
    if isinstance(comp, dict) and (comp.get("positive_steps") or comp.get("negative_steps")):
        half_w = 5520000
        comp_h = min(1650000, max(950000, bottom_limit - cursor_y - 100000))
        pos_title = str(comp.get("positive_title") or "Ijobiy o'sish holati")
        pos_chain = "  →  ".join(str(x) for x in (comp.get("positive_steps") or [])[:4])
        shapes.append(
            _shape_box(
                sid,
                "PositiveCompare",
                450000,
                cursor_y,
                half_w,
                comp_h,
                [
                    _p_xml(f"▲ {pos_title}", sz=1450, color="065F46", bold=True),
                    _p_xml(pos_chain, sz=1300, color="047857", bold=False),
                ],
                fill_hex="ECFDF5",
                border_hex="10B981",
                border_w=19050,
                rounded=True,
                anchor="ctr",
            )
        )
        sid += 1

        neg_title = str(comp.get("negative_title") or "Pasayish / Xavf holati")
        neg_chain = "  →  ".join(str(x) for x in (comp.get("negative_steps") or [])[:4])
        shapes.append(
            _shape_box(
                sid,
                "NegativeCompare",
                450000 + half_w + 252000,
                cursor_y,
                half_w,
                comp_h,
                [
                    _p_xml(f"▼ {neg_title}", sz=1450, color="991B1B", bold=True),
                    _p_xml(neg_chain, sz=1300, color="B91C1C", bold=False),
                ],
                fill_hex="FEF2F2",
                border_hex="EF4444",
                border_w=19050,
                rounded=True,
                anchor="ctr",
            )
        )
        sid += 1
        cursor_y += comp_h + 110000

    # 6. Grafik ko'rsatkichlari (agar chart_data bo'lsa)
    chart = slide.get("chart_data") or {}
    points = chart.get("points") if isinstance(chart, dict) else None
    if isinstance(points, list) and points and (bottom_limit - cursor_y) > 750000:
        cap = str(chart.get("caption") or "Dinamik ko'rsatkichlar")
        pts_line = "   |   ".join(
            f"{p.get('label', '')}: {p.get('value', '')}"
            for p in points[:6]
            if isinstance(p, dict)
        )
        ch_h = 720000
        shapes.append(
            _shape_box(
                sid,
                "ChartSummary",
                450000,
                cursor_y,
                11292000,
                ch_h,
                [
                    _p_xml(f"📊 {cap}", sz=1350, color="0F2C67", bold=True),
                    _p_xml(pts_line, sz=1300, color="1D4ED8", bold=True),
                ],
                fill_hex="E0F2FE",
                border_hex="38BDF8",
                rounded=True,
                anchor="ctr",
            )
        )
        sid += 1
        cursor_y += ch_h + 110000

    # 7. Rangli strukturaviy kartalar (2, 3 yoki 4 ta karta)
    cards = [c for c in (slide.get("cards") or []) if isinstance(c, dict)][:4]
    rem_h = bottom_limit - cursor_y
    if cards and rem_h > 650000:
        n_cards = len(cards)
        if n_cards == 4 and rem_h >= 1900000:
            # 2x2 kvadrant panjarasi
            gap_x, gap_y = 220000, 140000
            cw = (11292000 - gap_x) // 2
            ch = (rem_h - gap_y) // 2
            for i, c in enumerate(cards):
                col = i % 2
                row = i // 2
                pal = TONE_PALETTE.get(str(c.get("tone", "blue")), TONE_PALETTE["blue"])
                badge = str(c.get("badge") or (i + 1))
                ctitle = str(c.get("title") or "")
                ctext = str(c.get("text") or "")
                shapes.append(
                    _shape_box(
                        sid,
                        f"Card{i+1}",
                        450000 + col * (cw + gap_x),
                        cursor_y + row * (ch + gap_y),
                        cw,
                        ch,
                        [
                            _p_xml(f"[{badge}]  {ctitle}", sz=1450, color=pal["title"], bold=True),
                            _p_xml(ctext, sz=1300, color="1E293B", bold=False),
                        ],
                        fill_hex=pal["fill"],
                        border_hex=pal["border"],
                        border_w=15875,
                        rounded=True,
                        anchor="t",
                    )
                )
                sid += 1
        else:
            # Gorizontal ustunli kartalar (1..4 ustun)
            gap_x = 180000
            cw = (11292000 - gap_x * (n_cards - 1)) // n_cards
            ch = min(2950000, rem_h)
            for i, c in enumerate(cards):
                pal = TONE_PALETTE.get(str(c.get("tone", "blue")), TONE_PALETTE["blue"])
                badge = str(c.get("badge") or (i + 1))
                ctitle = str(c.get("title") or "")
                ctext = str(c.get("text") or "")
                shapes.append(
                    _shape_box(
                        sid,
                        f"ColCard{i+1}",
                        450000 + i * (cw + gap_x),
                        cursor_y,
                        cw,
                        ch,
                        [
                            _p_xml(f"● {badge}. {ctitle}", sz=1450, color=pal["title"], bold=True),
                            _p_xml(ctext, sz=1300, color="1E293B", bold=False),
                        ],
                        fill_hex=pal["fill"],
                        border_hex=pal["border"],
                        border_w=15875,
                        rounded=True,
                        anchor="t",
                    )
                )
                sid += 1

    # 8. Har bir slayd ostidagi qirollik ko'k Xulosa lentasi (#0F2C67)
    conclusion = str(slide.get("conclusion") or "Xulosa: Mavzu bo'yicha asosiy tushunchalar umumlashtirildi.").strip()
    if not conclusion.lower().startswith("xulosa"):
        conclusion = f"Xulosa: {conclusion}"

    shapes.append(
        _shape_box(
            sid,
            "ConclusionRibbon",
            450000,
            5680000,
            11292000,
            600000,
            [_p_xml(f"✔  {conclusion}", sz=1400, color="FDE047", bold=True, align="l")],
            fill_hex="0F2C67",
            border_hex="F59E0B",
            border_w=15875,
            rounded=True,
            anchor="ctr",
            pad_lr=180000,
            pad_tb=60000,
        )
    )
    sid += 1

    # 9. Pastki kolontitul (Jeo Quiz yozuvi — xona raqamisiz)
    shapes.append(
        _shape_box(
            sid,
            "FooterBrand",
            450000,
            6360000,
            11292000,
            340000,
            [_p_xml(f"Jeo Quiz   |   Slayd {idx + 1} / {total}", sz=1150, color="475569", bold=True, align="r")],
            rounded=False,
            anchor="ctr",
            pad_lr=40000,
            pad_tb=20000,
        )
    )

    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
  xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:bg>
      <p:bgPr>
        <a:solidFill><a:srgbClr val="F4F7FB"/></a:solidFill>
        <a:effectLst/>
      </p:bgPr>
    </p:bg>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr/>
      {''.join(shapes)}
    </p:spTree>
  </p:cSld>
</p:sld>"""


def _legacy_build_pptx_bytes(slides: list, topic: str = "Jeo Quiz Taqdimot") -> bytes:
    if not slides:
        slides = [
            {
                "title": topic,
                "subtitle": "Akademik ma'ruza slaydlar to'plami",
                "cards": [
                    {"badge": "1", "title": "Kirish", "text": "Mavzuning asosiy mazmuni va maqsadi.", "tone": "blue"},
                    {"badge": "2", "title": "Tahlil", "text": "Asosiy omillar va tarkibiy qismlar.", "tone": "green"},
                    {"badge": "3", "title": "Xulosa", "text": "Amaliy natijalar va tavsiyalar.", "tone": "gold"},
                ],
                "conclusion": "Xulosa: Jeo Quiz EdTech platformasi orqali yaratilgan taqdimot.",
            }
        ]

    buf = io.BytesIO()
    num = len(slides)
    slide_rel = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
</Relationships>"""

    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        _write_pptx_scaffold(zf, num)
        for i, sl in enumerate(slides):
            zf.writestr(f"ppt/slides/slide{i + 1}.xml", _render_slide_xml(sl, i, num))
            zf.writestr(f"ppt/slides/_rels/slide{i + 1}.xml.rels", slide_rel)

    return buf.getvalue()


def build_slides_print_html(slides: list, topic: str = "Jeo Quiz Taqdimot", template: dict = None) -> bytes:
    """
    Generates a high-resolution A4/16:9 print-ready HTML document for instant PDF saving.
    """
    pal = (template or {}).get("palette") or ["0F2C67", "1D4ED8", "F59E0B", "FFFFFF", "F4F7FB"]
    c_primary = f"#{str(pal[0]).lstrip('#')}" if len(pal) > 0 else "#0F2C67"
    c_accent = f"#{str(pal[2] if len(pal) > 2 else (pal[1] if len(pal) > 1 else 'F59E0B')).lstrip('#')}"
    tpl_label = (
        f"Shablon: {template.get('id', '')} — {template.get('name', '')}"
        if template and template.get("name")
        else "Jeo Quiz"
    )
    tone_css = {
        "blue": ("#EFF6FF", "#60A5FA", "#0F2C67"),
        "green": ("#ECFDF5", "#34D399", "#065F46"),
        "gold": ("#FFFBEB", "#FBBF24", "#92400E"),
        "red": ("#FEF2F2", "#F87171", "#991B1B"),
    }
    pages = []
    total = len(slides)
    for idx, s in enumerate(slides):
        title = xml_escape(str(s.get("title") or f"{idx+1}-slayd"))
        sub = xml_escape(str(s.get("subtitle") or ""))
        defn = xml_escape(str(s.get("definition") or ""))
        conc = xml_escape(str(s.get("conclusion") or ""))

        fbox = s.get("formula_box") or {}
        expr = xml_escape(str(fbox.get("expression") or "")) if isinstance(fbox, dict) else ""
        formula_html = f'<div class="formula">{expr}</div>' if expr else ""

        cards_html = []
        for i, c in enumerate(s.get("cards") or []):
            if not isinstance(c, dict):
                continue
            bg, bd, fg = tone_css.get(str(c.get("tone", "blue")), tone_css["blue"])
            badge = xml_escape(str(c.get("badge") or (i + 1)))
            ct = xml_escape(str(c.get("title") or ""))
            tx = xml_escape(str(c.get("text") or ""))
            cards_html.append(
                f'<div class="card" style="background:{bg};border-color:{bd}">'
                f'<div class="ctitle" style="color:{fg}"><span class="badge" style="background:{fg}">{badge}</span> {ct}</div>'
                f'<div class="ctext">{tx}</div></div>'
            )

        pages.append(
            f"""<section class="slide">
  <div class="s-head"><h2>{title}</h2>{f'<div class="s-sub">{sub}</div>' if sub else ''}</div>
  {f'<div class="s-def">{defn}</div>' if defn else ''}
  {formula_html}
  <div class="cards-grid">{''.join(cards_html)}</div>
  <div class="s-conc" style="background:{c_primary}">✔ {conc}</div>
  <div class="s-foot">{xml_escape(tpl_label)} | Slayd {idx + 1} / {total}</div>
</section>"""
        )

    html = f"""<!DOCTYPE html>
<html lang="uz"><head><meta charset="UTF-8"><title>{xml_escape(topic)} — PDF / Chop etish</title>
<style>
@page {{ size: landscape; margin: 10mm; }}
body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background:#e2e8f0; margin:0; padding:16px; }}
.toolbar {{ max-width:1040px; margin:0 auto 14px; display:flex; justify-content:space-between; align-items:center; background:{c_primary}; color:#fff; padding:12px 18px; border-radius:10px; }}
.toolbar button {{ background:{c_accent}; color:#0F2C67; border:none; padding:9px 16px; border-radius:8px; font-weight:700; cursor:pointer; }}
.slide {{ width:1040px; min-height:585px; margin:0 auto 20px; background:#F4F7FB; border-radius:14px; padding:22px 26px; box-sizing:border-box; display:flex; flex-direction:column; justify-content:space-between; box-shadow:0 8px 24px rgba(15,44,103,.12); page-break-after:always; }}
.s-head {{ background:{c_primary}; color:#fff; padding:14px 20px; border-radius:10px; border-left:6px solid {c_accent}; }}
.s-head h2 {{ margin:0; font-size:22px; }}
.s-sub {{ color:#FDE047; font-size:13px; margin-top:4px; font-weight:600; }}
.s-def {{ background:#EFF6FF; border:1.5px solid #60A5FA; color:#0F2C67; padding:12px 16px; border-radius:10px; font-size:15px; margin-top:12px; }}
.formula {{ background:#FFFBEB; border:2px solid #F59E0B; color:#0F2C67; padding:12px; border-radius:10px; font-size:19px; font-weight:800; text-align:center; margin-top:12px; }}
.cards-grid {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:12px; margin:14px 0; flex:1; }}
.card {{ border:1.5px solid; border-radius:10px; padding:14px; }}
.ctitle {{ font-weight:700; font-size:15px; margin-bottom:6px; display:flex; align-items:center; gap:8px; }}
.badge {{ color:#fff; width:22px; height:22px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:12px; }}
.ctext {{ font-size:13.5px; color:#1E293B; line-height:1.45; }}
.s-conc {{ background:#0F2C67; color:#FDE047; padding:11px 16px; border-radius:9px; font-weight:700; font-size:14px; }}
.s-foot {{ text-align:right; font-size:11px; color:#475569; font-weight:700; margin-top:6px; }}
@media print {{ body {{ background:#fff; padding:0; }} .toolbar {{ display:none; }} .slide {{ box-shadow:none; margin:0; width:100%; border-radius:0; }} }}
</style></head><body>
<div class="toolbar"><span>📄 <b>{xml_escape(topic)}</b> — PDF sifatida saqlash uchun tugmani bosing</span><button onclick="window.print()">🖨 PDF sifatida saqlash</button></div>
{''.join(pages)}
</body></html>"""
    return html.encode("utf-8")



def resolve_slides_template(topic: str = "Taqdimot", template_id: str = "auto") -> dict:
    from slide_engine.template_selector import select_template
    return select_template(topic=topic, template_id=template_id)


def build_pptx_with_meta(
    slides,
    topic: str = "Taqdimot",
    template_id: str = "auto",
    language: str = "uz",
    **kwargs,
) -> tuple[bytes, dict]:
    if isinstance(slides, dict):
        slides = slides.get("slides") or []
    from slide_engine.template_selector import select_template, resolve_template_path
    from slide_engine.presentation_planner import plan_slide_slots
    from slide_engine.presentation_builder import build_from_template

    tpl = select_template(topic=topic, template_id=template_id)
    tpl_path = resolve_template_path(tpl)
    planned = plan_slide_slots(slides, topic=topic, language=language, palette=tpl.get("palette"))
    try:
        return build_from_template(tpl_path, planned), tpl
    except Exception:
        fallback_tpl = select_template(topic=topic, template_id="001")
        return build_from_template(resolve_template_path(fallback_tpl), planned), fallback_tpl


def build_pptx_bytes(
    slides,
    topic: str = "Taqdimot",
    template_id: str = "auto",
    language: str = "uz",
    **kwargs,
):
    data, _ = build_pptx_with_meta(
        slides,
        topic=topic,
        template_id=template_id,
        language=language,
        **kwargs,
    )
    return data
