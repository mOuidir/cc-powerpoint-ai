"""Render a deck spec (JSON) into a .pptx file with python-pptx.

The spec is the contract between the agent, the page and this renderer:

    {
      "title": "Les volcans",
      "theme": {"bg": "0F2B46", "accent": "E4572E", "font": "Calibri"},
      "slides": [
        {"layout": "title", "title": "Les volcans", "subtitle": "Un voyage au cœur de la Terre"},
        {"layout": "bullets", "title": "Types de volcans", "bullets": ["Bouclier", "Stratovolcan"],
         "notes": "Source : Géodynamique, p. 4", "image_document_id": null},
        {"layout": "section", "title": "Partie 2"},
        {"layout": "image", "title": "Le Krakatoa", "bullets": [], "image_document_id": "<uuid>"},
      ]
    }

Layouts: title, bullets, section, image. The renderer NEVER trusts the spec:
unknown layouts fall back to bullets, images go through the documents storage
layer, and every text is plain. The file is generated in memory and returned
as bytes; storage is `services.py`'s job.
"""
from __future__ import annotations

import io

from pptx import Presentation as PptxPresentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from apps.documents import storage

LAYOUTS = ("title", "bullets", "section", "image")
DEFAULT_THEME = {"bg": "1F3864", "accent": "2E75B6", "font": "Calibri"}

# Built-in template indices (python-pptx default template): 0=Title Slide,
# 1=Title and Content, 5=Title Only, 6=Blank. We mostly build shapes ourselves
# so the theme is honoured whatever the template.
_LAYOUT_INDEX = {"title": 0, "bullets": 1, "section": 5, "image": 1}


def theme_of(spec: dict) -> dict:
    theme = dict(DEFAULT_THEME)
    theme.update(spec.get("theme") or {})
    return theme


def _rgb(hex_color: str) -> RGBColor:
    try:
        return RGBColor.from_string(str(hex_color).lstrip("#")[:6])
    except Exception:  # malformed theme colour: fall back to the deck accent
        return RGBColor.from_string(DEFAULT_THEME["accent"])


def _set_bg(slide, theme: dict) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = _rgb(theme["bg"])


def _text_box(slide, left, top, width, height, text: str, *, size: int, bold: bool = False, color: str = "FFFFFF", font: str = "Calibri"):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    para = tf.paragraphs[0]
    para.text = text or ""
    para.font.size = Pt(size)
    para.font.bold = bold
    para.font.name = font
    para.font.color.rgb = _rgb(color)
    return box


def _image_stream(document_id):
    """Bytes of a stored document image, or None (missing/unreadable: skip silently)."""
    if not document_id:
        return None
    try:
        from apps.documents.models import Document

        document = Document.objects.filter(pk=document_id).first()
        if document is None:
            return None
        with storage.open_file(document.storage_key) as handle:
            return io.BytesIO(handle.read())
    except Exception:  # a broken image must never break the whole deck
        return None


def render_pptx(spec: dict) -> bytes:
    """Render `spec` (see module docstring) to .pptx bytes."""
    theme = theme_of(spec)
    font = theme.get("font") or "Calibri"
    prs = PptxPresentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    slides = spec.get("slides") or []
    if not slides:
        slides = [{"layout": "title", "title": spec.get("title") or "Sans titre"}]

    for slide_spec in slides:
        layout = slide_spec.get("layout") if slide_spec.get("layout") in LAYOUTS else "bullets"
        slide = prs.slides.add_slide(prs.slide_layouts[_LAYOUT_INDEX[layout]])
        _set_bg(slide, theme)

        title = str(slide_spec.get("title") or "")
        bullets = [str(b) for b in (slide_spec.get("bullets") or [])]

        if layout == "title":
            _text_box(slide, 0.8, 2.2, 11.7, 1.6, title or spec.get("title") or "Sans titre", size=44, bold=True, font=font)
            subtitle = str(slide_spec.get("subtitle") or "")
            if subtitle:
                _text_box(slide, 0.8, 3.9, 11.7, 0.9, subtitle, size=24, color=theme["accent"], font=font)
        elif layout == "section":
            _text_box(slide, 0.8, 2.9, 11.7, 1.4, title, size=40, bold=True, font=font)
        else:
            _text_box(slide, 0.6, 0.35, 12.1, 1.0, title, size=32, bold=True, font=font)
            if layout == "bullets" and bullets:
                box = slide.shapes.add_textbox(Inches(0.7), Inches(1.5), Inches(11.9), Inches(5.4))
                tf = box.text_frame
                tf.word_wrap = True
                for i, bullet in enumerate(bullets):
                    para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    para.text = f"• {bullet}"
                    para.font.size = Pt(20)
                    para.font.name = font
                    para.font.color.rgb = _rgb("FFFFFF")
                    para.space_after = Pt(8)
            if layout == "image":
                stream = _image_stream(slide_spec.get("image_document_id"))
                if stream is not None:
                    slide.shapes.add_picture(stream, Inches(3.2), Inches(1.5), width=Inches(6.9))
                elif bullets:
                    box = slide.shapes.add_textbox(Inches(0.7), Inches(2.2), Inches(11.9), Inches(4.2))
                    tf = box.text_frame
                    tf.word_wrap = True
                    for i, bullet in enumerate(bullets):
                        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                        para.text = f"• {bullet}"
                        para.font.size = Pt(20)
                        para.font.name = font
                        para.font.color.rgb = _rgb("FFFFFF")

        notes = str(slide_spec.get("notes") or "")
        if notes:
            slide.notes_slide.notes_text_frame.text = notes

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()
