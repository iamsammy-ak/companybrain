"""Rendering of demo and sample content into real files: PDF, DOCX, XLSX, CSV, TXT and PPTX.

Text documents are written in a small markup (``# title``, ``## heading``, paragraphs, ``- bullets``, ``| a | b |``
table rows) and rendered into the requested format, so the same content exercises every parser.

The PDF writer is deliberately tiny and dependency-free: the standard Helvetica fonts (no font files, no system
fonts), WinAnsi text, uncompressed content streams and fixed metadata, which makes the output byte-for-byte
deterministic on every platform.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

# Helvetica advance widths (1/1000 em) for the printable ASCII range 32..126.
_HELVETICA = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278, 556, 556, 556, 556, 556, 556,
    556, 556, 556, 556, 278, 278, 584, 584, 584, 556, 1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667,
    556, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556, 333, 556,
    556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556, 556, 556, 333, 500, 278, 556, 500, 722,
    500, 500, 500, 334, 260, 334, 584,
]
PAGE_WIDTH, PAGE_HEIGHT = 595.0, 842.0
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 62.0, 70.0, 64.0
FIXED_STAMP = datetime(2026, 1, 1, 9, 0, 0)


def _width(text: str, size: float, bold: bool = False) -> float:
    total = 0
    for ch in text:
        code = ord(ch)
        total += _HELVETICA[code - 32] if 32 <= code <= 126 else 556
    return total * size / 1000.0 * (1.07 if bold else 1.0)


def _wrap(text: str, size: float, max_width: float, bold: bool = False) -> list[str]:
    lines: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if current and _width(candidate, size, bold) > max_width:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines or [""]


def _pdf_string(text: str) -> str:
    out = []
    for byte in text.encode("cp1252", errors="replace"):
        if byte in (0x28, 0x29, 0x5C):
            out.append("\\" + chr(byte))
        elif 32 <= byte <= 126:
            out.append(chr(byte))
        else:
            out.append(f"\\{byte:03o}")
    return "".join(out)


def parse_markup(markup: str) -> list[tuple[str, Any]]:
    """Blocks of the markup: ``("h1"|"h2"|"h3"|"p"|"bullet", text)`` and ``("table", rows)``."""
    blocks: list[tuple[str, Any]] = []
    paragraph: list[str] = []
    table: list[list[str]] = []

    def flush() -> None:
        nonlocal paragraph, table
        if paragraph:
            blocks.append(("p", " ".join(paragraph)))
            paragraph = []
        if table:
            blocks.append(("table", table))
            table = []

    for raw in markup.strip().split("\n"):
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            flush()
        elif stripped.startswith("### "):
            flush()
            blocks.append(("h3", stripped[4:]))
        elif stripped.startswith("## "):
            flush()
            blocks.append(("h2", stripped[3:]))
        elif stripped.startswith("# "):
            flush()
            blocks.append(("h1", stripped[2:]))
        elif stripped.startswith("- "):
            flush()
            blocks.append(("bullet", stripped[2:]))
        elif stripped.startswith("|") and stripped.endswith("|"):
            if paragraph:
                flush()
            table.append([cell.strip() for cell in stripped.strip("|").split("|")])
        else:
            if table:
                flush()
            paragraph.append(stripped)
    flush()
    return blocks


def _table_as_bullets(rows: list[list[str]]) -> list[str]:
    header, body = rows[0], rows[1:]
    out = []
    for row in body:
        pairs = [f"{header[i]}: {cell}" for i, cell in enumerate(row) if i < len(header) and cell]
        out.append("; ".join(pairs) + ".")
    return out


# ---------------------------------------------------------------------------------------------------------- PDF
def render_pdf(markup: str, title: str = "") -> bytes:
    """A text PDF (A4, Helvetica) with a "Page n of m" footer."""
    usable = PAGE_WIDTH - 2 * MARGIN_X
    lines: list[tuple[str, float, bool, float, float]] = []  # text, size, bold, indent, space before

    def add(text: str, size: float, bold: bool, indent: float, before: float) -> None:
        for i, piece in enumerate(_wrap(text, size, usable - indent, bold)):
            lines.append((piece, size, bold, indent if i == 0 or indent == 0 else indent + 9.0,
                          before if i == 0 else 0.0))

    for kind, value in parse_markup(markup):
        if kind == "h1":
            add(value, 17.0, True, 0.0, 6.0)
        elif kind == "h2":
            add(value, 12.5, True, 0.0, 12.0)
        elif kind == "h3":
            add(value, 11.0, True, 0.0, 8.0)
        elif kind == "p":
            add(value, 10.5, False, 0.0, 7.0)
        elif kind == "bullet":
            add("- " + value, 10.5, False, 10.0, 3.0)
        elif kind == "table":
            for row in _table_as_bullets(value):
                add("- " + row, 10.5, False, 10.0, 3.0)

    pages: list[list[tuple[str, float, bool, float, float]]] = [[]]
    y = PAGE_HEIGHT - MARGIN_TOP
    positions: list[list[float]] = [[]]
    for text, size, bold, indent, before in lines:
        leading = size * 1.38
        needed = before + leading
        if y - needed < MARGIN_BOTTOM and pages[-1]:
            pages.append([])
            positions.append([])
            y = PAGE_HEIGHT - MARGIN_TOP
            before = 0.0
        y -= before + leading
        pages[-1].append((text, size, bold, indent, before))
        positions[-1].append(y)

    objects: list[bytes] = []

    def obj(body: str | bytes) -> int:
        objects.append(body.encode("latin-1") if isinstance(body, str) else body)
        return len(objects)

    font_regular = obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    font_bold = obj("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    pages_id = len(objects) + 1
    objects.append(b"")  # placeholder for the page tree
    page_ids = []
    total = len(pages)
    for number, (page, ys) in enumerate(zip(pages, positions, strict=True), start=1):
        parts = ["BT"]
        for (text, size, bold, indent, _), y_pos in zip(page, ys, strict=True):
            font = "F2" if bold else "F1"
            parts.append(f"/{font} {size:.1f} Tf 1 0 0 1 {MARGIN_X + indent:.2f} {y_pos:.2f} Tm "
                         f"({_pdf_string(text)}) Tj")
        footer = f"Page {number} of {total}"
        parts.append(f"/F1 8.5 Tf 1 0 0 1 {PAGE_WIDTH - MARGIN_X - _width(footer, 8.5):.2f} 36.00 Tm "
                     f"({footer}) Tj")
        parts.append("ET")
        stream = "\n".join(parts).encode("latin-1")
        content_id = obj(b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream
                         + b"\nendstream")
        page_ids.append(obj(f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {PAGE_WIDTH:.0f} "
                            f"{PAGE_HEIGHT:.0f}] /Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R "
                            f">> >> /Contents {content_id} 0 R >>"))
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("latin-1")
    catalog_id = obj(f"<< /Type /Catalog /Pages {pages_id} 0 R >>")
    info_id = obj(f"<< /Title ({_pdf_string(title)}) /Producer (CompanyBrain demo data) "
                  f"/CreationDate (D:{FIXED_STAMP:%Y%m%d%H%M%S}Z) >>")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode("ascii") + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode("ascii")
    out += (f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref}\n%%EOF\n").encode("ascii")
    return bytes(out)


# --------------------------------------------------------------------------------------------------------- DOCX
def render_docx(markup: str, title: str = "", author: str = "") -> bytes:
    import docx

    document = docx.Document()
    document.core_properties.title = title
    document.core_properties.author = author
    document.core_properties.created = FIXED_STAMP
    document.core_properties.modified = FIXED_STAMP
    for kind, value in parse_markup(markup):
        if kind == "h1":
            document.add_heading(value, level=0)
        elif kind == "h2":
            document.add_heading(value, level=2)
        elif kind == "h3":
            document.add_heading(value, level=3)
        elif kind == "p":
            document.add_paragraph(value)
        elif kind == "bullet":
            document.add_paragraph(value, style="List Bullet")
        elif kind == "table":
            table = document.add_table(rows=len(value), cols=max(len(r) for r in value))
            table.style = "Table Grid"
            for r, row in enumerate(value):
                for c, cell in enumerate(row):
                    table.cell(r, c).text = cell
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# --------------------------------------------------------------------------------------------------------- PPTX
def render_pptx(markup: str, title: str = "") -> bytes:
    """One slide per ``## heading``; bullets become the slide body; ``Notes: ...`` paragraphs become notes."""
    from pptx import Presentation

    presentation = Presentation()
    presentation.core_properties.title = title
    presentation.core_properties.created = FIXED_STAMP
    presentation.core_properties.modified = FIXED_STAMP
    blocks = parse_markup(markup)
    slide = None
    body = None

    def start(heading: str, layout: int) -> None:
        nonlocal slide, body
        slide = presentation.slides.add_slide(presentation.slide_layouts[layout])
        slide.shapes.title.text = heading
        body = slide.placeholders[1].text_frame if len(slide.placeholders) > 1 else None
        if body is not None:
            body.clear()

    def add_line(text: str) -> None:
        if body is None:
            return
        if body.paragraphs and not body.paragraphs[0].runs and len(body.paragraphs) == 1:
            body.paragraphs[0].add_run().text = text
        else:
            body.add_paragraph().add_run().text = text

    for kind, value in blocks:
        if kind == "h1":
            start(value, 0)
        elif kind in ("h2", "h3"):
            start(value, 1)
        elif slide is None:
            start(title or "Presentation", 1)
            add_line(str(value))
        elif kind == "p" and str(value).startswith("Notes:"):
            slide.notes_slide.notes_text_frame.text = str(value)[6:].strip()
        elif kind in ("p", "bullet"):
            add_line(str(value))
        elif kind == "table":
            for row in _table_as_bullets(value):
                add_line(row)
    buffer = io.BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


# ------------------------------------------------------------------------------------------------ XLSX and CSV
def render_xlsx(sheets: list[tuple[str, list[list[Any]]]], title: str = "") -> bytes:
    import openpyxl
    from openpyxl.styles import Font

    workbook = openpyxl.Workbook()
    workbook.properties.title = title
    workbook.properties.creator = "NovaTech Solutions"
    workbook.properties.created = FIXED_STAMP
    workbook.properties.modified = FIXED_STAMP
    first = True
    for name, rows in sheets:
        sheet = workbook.active if first else workbook.create_sheet()
        first = False
        sheet.title = name[:31]
        for row in rows:
            sheet.append(list(row))
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for column in sheet.columns:
            width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
            sheet.column_dimensions[column[0].column_letter].width = min(48, max(10, width + 2))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def render_csv(rows: list[list[Any]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    for row in rows:
        writer.writerow(["" if v is None else v for v in row])
    return buffer.getvalue().encode("utf-8")


def render_txt(markup: str) -> bytes:
    return (markup.strip() + "\n").encode("utf-8")


def render(fmt: str, content: Any, title: str = "", author: str = "") -> bytes:
    """Render ``content`` (markup, sheets or rows) as ``fmt`` (``pdf``, ``docx``, ``pptx``, ``xlsx``, ``csv``,
    ``txt`` or ``md``)."""
    if fmt == "pdf":
        return render_pdf(content, title)
    if fmt == "docx":
        return render_docx(content, title, author)
    if fmt == "pptx":
        return render_pptx(content, title)
    if fmt == "xlsx":
        return render_xlsx(content, title)
    if fmt == "csv":
        return render_csv(content)
    if fmt in ("txt", "md"):
        return render_txt(content)
    raise ValueError(f"unknown format {fmt}")
