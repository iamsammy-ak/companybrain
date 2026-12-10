"""Text extraction for the six supported formats: PDF, DOCX, PPTX, XLSX, CSV and TXT/MD.

Extraction and cleaning are separate pipeline stages. :func:`extract` returns the raw text exactly as the file gives
it (per page for PDF, per slide for PPTX, per sheet for XLSX); :func:`clean` turns that into the normalised document
text the rest of the system works on, plus the character range of every page. Chunk offsets computed later index
straight into that text, which is also what the document viewer shows.

Tables (XLSX, CSV, tables inside DOCX/PPTX) are rendered as readable rows, ``- column: value; column: value``, so a
row can be retrieved and quoted like a sentence. Failures a user can act on raise :class:`IngestError`.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from .clean import clean_pdf_pages, normalise_text

ROW_GROUP = 12


class IngestError(Exception):
    """A file could not be processed; the message is shown to the user."""


@dataclass
class RawDoc:
    """What a parser returns: text parts as found in the file."""

    kind: str  # pdf | docx | pptx | xlsx | csv | text
    parts: list[str]
    paged: bool = False
    title: str | None = None


@dataclass
class ParsedDoc:
    text: str
    pages: list[dict[str, int]] = field(default_factory=list)
    title: str | None = None


def join_pages(page_texts: list[str]) -> ParsedDoc:
    """Join per-page text with blank lines and record each page's character range (1-based page numbers)."""
    parts: list[str] = []
    pages: list[dict[str, int]] = []
    offset = 0
    for i, page_text in enumerate(page_texts):
        if i:
            parts.append("\n\n")
            offset += 2
        pages.append({"page": i + 1, "start": offset, "end": offset + len(page_text)})
        parts.append(page_text)
        offset += len(page_text)
    return ParsedDoc(text="".join(parts), pages=pages)


def decode_bytes(data: bytes) -> str:
    """UTF-8 (with or without BOM), else Windows-1252, else Latin-1 (which never fails)."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


# ---------------------------------------------------------------------------------------------------------- PDF
def extract_pdf(path: Path) -> RawDoc:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(path))
    except pdfium.PdfiumError as exc:
        raise IngestError("This PDF could not be opened (damaged or password-protected).") from exc
    try:
        raw = []
        for i in range(len(pdf)):
            page = pdf[i]
            textpage = page.get_textpage()
            raw.append(textpage.get_text_bounded())
            textpage.close()
            page.close()
        title = (pdf.get_metadata_value("Title") or "").strip() or None
    finally:
        pdf.close()
    if sum(len(p.strip()) for p in raw) < 20:
        raise IngestError("No selectable text found in this PDF (a scan?). OCR is not supported.")
    return RawDoc(kind="pdf", parts=raw, paged=True, title=title)


# --------------------------------------------------------------------------------------------------------- DOCX
def _table_rows(rows: list[list[str]]) -> str:
    """Render a table: with a header row as ``- header: value; ...`` lines, otherwise ``a | b | c`` lines."""
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return ""
    header = rows[0]
    if len(rows) >= 2 and all(h.strip() for h in header) and len(set(header)) == len(header):
        lines = []
        for row in rows[1:]:
            pairs = [f"{header[i]}: {cell}" for i, cell in enumerate(row) if i < len(header) and cell.strip()]
            lines.append("- " + "; ".join(pairs))
        return "\n".join(lines)
    return "\n".join(" | ".join(c for c in row if c.strip()) for row in rows)


def extract_docx(path: Path) -> RawDoc:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(str(path))
    except Exception as exc:  # python-docx raises several unrelated types for broken files
        raise IngestError("This Word document could not be opened.") from exc
    blocks: list[str] = []
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            text = item.text.strip()
            if not text:
                continue
            style = (item.style.name if item.style is not None else "") or ""
            heading = re.match(r"Heading (\d)", style)
            if heading:
                blocks.append("#" * min(int(heading.group(1)), 6) + " " + text)
            elif style == "Title":
                blocks.append("# " + text)
            elif style.startswith("List"):
                blocks.append("- " + text)
            else:
                blocks.append(text)
        elif isinstance(item, Table):
            rows = []
            for row in item.rows:
                cells: list[str] = []
                for cell in row.cells:
                    value = " ".join(cell.text.split())
                    if not cells or cells[-1] != value:  # merged cells repeat their text
                        cells.append(value)
                rows.append(cells)
            rendered = _table_rows(rows)
            if rendered:
                blocks.append(rendered)
    merged: list[str] = []
    for block in blocks:  # keep consecutive list items in one paragraph
        if merged and block.startswith("- ") and merged[-1].startswith("- ") and "\n\n" not in merged[-1]:
            merged[-1] = merged[-1] + "\n" + block
        else:
            merged.append(block)
    title = (document.core_properties.title or "").strip() or None
    return RawDoc(kind="docx", parts=["\n\n".join(merged)], title=title)


# --------------------------------------------------------------------------------------------------------- PPTX
def _shape_text(shape: Any) -> list[str]:
    lines: list[str] = []
    if getattr(shape, "shape_type", None) is not None and hasattr(shape, "shapes"):  # group shape
        for child in shape.shapes:
            lines.extend(_shape_text(child))
        return lines
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for paragraph in shape.text_frame.paragraphs:
            text = "".join(run.text for run in paragraph.runs).strip()
            if text:
                lines.append("- " + text)
    if getattr(shape, "has_table", False) and shape.has_table:
        rows = [[" ".join(cell.text.split()) for cell in row.cells] for row in shape.table.rows]
        rendered = _table_rows(rows)
        if rendered:
            lines.append(rendered)
    return lines


def extract_pptx(path: Path) -> RawDoc:
    from pptx import Presentation

    try:
        presentation = Presentation(str(path))
    except Exception as exc:
        raise IngestError("This PowerPoint file could not be opened.") from exc
    slides: list[str] = []
    for n, slide in enumerate(presentation.slides, start=1):
        title_shape = slide.shapes.title
        title = " ".join(title_shape.text.split()) if title_shape is not None and title_shape.has_text_frame else ""
        parts = [f"# Slide {n}: {title}" if title else f"# Slide {n}"]
        body: list[str] = []
        for shape in slide.shapes:
            if title_shape is not None and shape.shape_id == title_shape.shape_id:
                continue
            body.extend(_shape_text(shape))
        if body:
            parts.append("\n".join(body))
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ""
            if notes:
                parts.append("Speaker notes: " + " ".join(notes.split()))
        slides.append("\n\n".join(parts))
    title = (presentation.core_properties.title or "").strip() or None
    return RawDoc(kind="pptx", parts=slides, paged=True, title=title)


# ------------------------------------------------------------------------------------------------ XLSX and CSV
def _cell_text(value: Any, number_format: str = "") -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0, 0) else value.strftime("%Y-%m-%d %H:%M")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        if "%" in number_format:
            return f"{value * 100:.1f}".rstrip("0").rstrip(".") + "%"
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.2f}".rstrip("0").rstrip(".")
    if isinstance(value, int) and "%" in number_format:
        return f"{value * 100}%"
    return " ".join(str(value).split())


def render_rows(rows: list[list[str]]) -> str:
    """A table as text: a ``Columns`` line, then rows as ``- column: value; ...`` in groups under headings."""
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return ""
    header = [h.strip() or f"column {i + 1}" for i, h in enumerate(rows[0])]
    body = rows[1:]
    blocks = [f"Columns: {', '.join(header)}. Rows: {len(body)}."]
    for g in range(0, len(body), ROW_GROUP):
        group = body[g : g + ROW_GROUP]
        lines = [f"## Rows {g + 1}-{g + len(group)}", ""]
        for row in group:
            pairs = [f"{header[i] if i < len(header) else f'column {i + 1}'}: {cell.strip()}"
                     for i, cell in enumerate(row) if cell.strip()]
            lines.append("- " + "; ".join(pairs))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def extract_xlsx(path: Path) -> RawDoc:
    import openpyxl

    try:
        workbook = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
    except Exception as exc:
        raise IngestError("This Excel workbook could not be opened.") from exc
    sheets: list[str] = []
    try:
        for sheet in workbook.worksheets:
            rows = []
            for row in sheet.iter_rows():
                cells = [_cell_text(c.value, getattr(c, "number_format", "") or "") for c in row]
                while cells and not cells[-1]:
                    cells.pop()
                rows.append(cells)
            rendered = render_rows(rows)
            if rendered:
                sheets.append(f"# Sheet: {sheet.title}\n\n{rendered}")
        title = (workbook.properties.title or "").strip() or None if workbook.properties else None
    finally:
        workbook.close()
    if not sheets:
        raise IngestError("This Excel workbook has no data.")
    return RawDoc(kind="xlsx", parts=sheets, paged=True, title=title)


def read_csv_rows(data: bytes) -> list[list[str]]:
    """Rows of a CSV file (delimiter sniffed among comma, semicolon, tab and pipe)."""
    text = decode_bytes(data)
    try:
        dialect: Any = csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return [row for row in csv.reader(io.StringIO(text), dialect) if any(cell.strip() for cell in row)]


def extract_csv(path: Path) -> RawDoc:
    rows = read_csv_rows(path.read_bytes())
    if not rows:
        raise IngestError("This CSV file is empty.")
    return RawDoc(kind="csv", parts=[render_rows(rows)])


def extract_text(path: Path) -> RawDoc:
    text = decode_bytes(path.read_bytes())
    if not text.strip():
        raise IngestError("This file is empty.")
    return RawDoc(kind="text", parts=[text])


EXTRACTORS = {".pdf": extract_pdf, ".docx": extract_docx, ".pptx": extract_pptx, ".xlsx": extract_xlsx,
              ".csv": extract_csv, ".txt": extract_text, ".md": extract_text}


def extract(path: Path, ext: str) -> RawDoc:
    """Stage 3: the raw text of a stored file."""
    extractor = EXTRACTORS.get(ext.lower())
    if extractor is None:
        raise IngestError(f"Unsupported file type {ext}.")
    return extractor(path)


def clean(raw: RawDoc) -> ParsedDoc:
    """Stage 4: normalised text plus page ranges."""
    if raw.kind == "pdf":
        doc = join_pages(clean_pdf_pages(raw.parts))
    elif raw.paged:
        doc = join_pages([normalise_text(p) for p in raw.parts])
    else:
        doc = ParsedDoc(text=normalise_text("\n\n".join(raw.parts)))
    doc.title = raw.title
    if not doc.text.strip():
        raise IngestError("No readable text was found in this file.")
    return doc


def parse_file(path: Path, ext: str) -> ParsedDoc:
    """Extraction followed by cleaning."""
    return clean(extract(path, ext))
