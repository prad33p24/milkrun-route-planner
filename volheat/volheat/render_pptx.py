"""Insert a PNG into a PowerPoint slide at a box given in points, keeping its aspect ratio."""
from __future__ import annotations

from pathlib import Path


def insert_image(deck: Path, slide_no: int, box: tuple[float, float, float, float], image: Path,
                 out: Path | None = None) -> Path:
    from PIL import Image
    from pptx import Presentation
    from pptx.util import Pt

    prs = Presentation(str(deck))
    if not 1 <= slide_no <= len(prs.slides):
        raise ValueError(f"Slide {slide_no} does not exist (deck has {len(prs.slides)} slides)")
    slide = prs.slides[slide_no - 1]
    x, y, w, h = box
    with Image.open(image) as im:
        iw, ih = im.size
    scale = min(w / iw, h / ih)                    # fit inside the box
    pw, ph = iw * scale, ih * scale
    px, py = x + (w - pw) / 2, y + (h - ph) / 2    # centred in the box
    slide.shapes.add_picture(str(image), Pt(px), Pt(py), Pt(pw), Pt(ph))
    out = out or deck.with_name(deck.stem + "_volheat.pptx")
    prs.save(str(out))
    return out
