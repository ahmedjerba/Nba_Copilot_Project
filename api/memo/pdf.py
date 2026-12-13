"""
api / memo / pdf.py
Génération PDF pure Python via fpdf2 avec police Unicode et bandeau de synthèse.
"""

from __future__ import annotations

from pathlib import Path
from fpdf import FPDF


def _find_unicode_font() -> str | None:
    candidates = [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for c in candidates:
        if Path(c).exists():
            return c
    return None


def render_memo_pdf(
    memo_text: str,
    title: str = "NBA Front-Office Memo",
    banner: str = "",
) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    font_path = _find_unicode_font()
    use_unicode = font_path is not None
    if use_unicode:
        pdf.add_font("UniFont", "", font_path)
        font_family = "UniFont"
    else:
        font_family = "Helvetica"

    def _txt(s: str) -> str:
        return s if use_unicode else s.encode("latin-1", "replace").decode("latin-1")

    pdf.set_font(font_family, size=14)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 8, _txt(title))

    if banner:
        pdf.set_fill_color(240, 244, 248)
        pdf.set_font(font_family, size=9)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 6, _txt(banner), fill=True)
    pdf.ln(3)

    pdf.set_font(font_family, size=9)
    for line in memo_text.splitlines():
        pdf.set_x(pdf.l_margin)
        if not line.strip():
            pdf.ln(3)
        else:
            pdf.multi_cell(pdf.epw, 5, _txt(line))

    return bytes(pdf.output())
