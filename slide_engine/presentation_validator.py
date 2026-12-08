import io
import re
from pptx import Presentation

LEFTOVER_RE = re.compile(r"\{\{[A-Z0-9_]+\}\}")


def validate_pptx_bytes(data: bytes) -> dict:
    prs = Presentation(io.BytesIO(data))
    leftovers = []
    empty_slides = []

    for idx, slide in enumerate(prs.slides, start=1):
        texts = []
        for shp in slide.shapes:
            if shp.has_text_frame and shp.text_frame.text:
                txt = shp.text_frame.text
                texts.append(txt)
                found = LEFTOVER_RE.findall(txt)
                if found:
                    leftovers.append((idx, found))
        if not "".join(texts).strip() and len(slide.shapes) == 0:
            empty_slides.append(idx)

    return {
        "slide_count": len(prs.slides),
        "leftovers": leftovers,
        "empty_slides": empty_slides,
        "ok": not leftovers and not empty_slides,
    }
