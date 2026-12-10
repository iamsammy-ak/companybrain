"""Text normalisation, plus the PDF-specific clean-up that turns page text into readable paragraphs.

PDF text arrives as visual lines. :func:`clean_pdf_pages` repairs it in this order, per page:

1. drop running headers/footers: lines in the top or bottom three lines of a page whose digit-insensitive form
   repeats on at least half of the pages, and bare page numbers ("12", "Page 3 of 9", "iv");
2. repair line-break hyphenation: ``"high-\\nlevel"`` becomes ``"high-level"`` if that spelling occurs elsewhere in
   the document, else ``"highlevel"`` if *that* occurs, else the syllable break is removed (``"organi-\\nzation"``);
3. merge wrapped lines into paragraphs: a line ends its paragraph when it is noticeably shorter than a full line
   and ends with terminal punctuation, when the next line is a bullet, or when either line looks like a heading;
4. turn numbered section headings ("3.1. CSF Profiles") into Markdown headings so the chunker can track sections.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter

_LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st",
              "ﬆ": "st"}
SOFT_BREAK = chr(2)  # pdfium marks a line-break hyphen with U+0002
PARAGRAPH_BREAK = chr(10) * 2
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalise_text(text: str) -> str:
    """NFC, ``\\n`` line endings, ligatures expanded, soft hyphens and control characters removed, trailing spaces
    stripped, at most one blank line in a row."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    for lig, rep in _LIGATURES.items():
        text = text.replace(lig, rep)
    text = text.replace("\u00ad", "").replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
    text = text.replace("\t", "    ")
    text = _CONTROL.sub("", text)
    text = re.sub(r"[ ]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_PAGE_NUMBER = re.compile(r"^\s*(?:page\s*)?(?:\d{1,4}|[ivxlcdm]{1,7})(?:\s*(?:of|/)\s*\d{1,4})?\s*$", re.IGNORECASE)
_BULLET = re.compile(r"^\s*(?:[•▪◦‣●■□➢►–—*-]|\(?\d{1,3}[.)]|\(?[a-z][.)])\s+")
_NUMBERED_HEADING = re.compile(r"^((?:\d{1,2}\.)*\d{1,2})\.?\s+([A-Z][^\n]{0,90})$")
_APPENDIX_HEADING = re.compile(r"^(Appendix\s+[A-Z0-9]+[.:]?\s+[A-Z][^\n]{0,80})$")
_TERMINAL = re.compile(r"[.!?:;”\"')\]]$")
_HYPHEN_BREAK = re.compile(r"([A-Za-z]+)[\x02-]$")


def _line_key(line: str) -> str:
    return re.sub(r"\d+", "#", " ".join(line.split())).lower()


def _repeated_lines(pages: list[list[str]], zone: int = 3) -> set[str]:
    """Digit-insensitive line keys that appear in the header/footer zone of at least half the pages."""
    if len(pages) < 3:
        return set()
    counts: Counter[str] = Counter()
    for lines in pages:
        keys = {_line_key(ln) for ln in lines[:zone] + lines[-zone:] if ln.strip()}
        counts.update(keys)
    threshold = max(2, (len(pages) + 1) // 2)
    return {k for k, c in counts.items() if c >= threshold and len(k) > 0}


def _heading_markdown(line: str) -> str | None:
    """``"3.1. CSF Profiles"`` -> ``"## 3.1. CSF Profiles"``; None if the line does not look like a heading."""
    stripped = line.strip()
    if len(stripped) > 90 or stripped[-1] in ".!?:;,":
        return None
    match = _NUMBERED_HEADING.match(stripped)
    if match:
        numbers = match.group(1).split(".")
        if int(numbers[0]) > 30 or len(match.group(2).split()) > 12:
            return None
        return "#" * min(len(numbers), 4) + " " + stripped
    if _APPENDIX_HEADING.match(stripped):
        return "# " + stripped
    return None


def clean_pdf_pages(raw_pages: list[str]) -> list[str]:
    """Turn raw per-page PDF text into cleaned page text (paragraphs separated by blank lines)."""
    pages = [[ln.rstrip() for ln in normalise_text_keep_lines(p).split("\n")] for p in raw_pages]
    repeated = _repeated_lines(pages)
    stripped_pages: list[list[str]] = []
    for lines in pages:
        n = len(lines)
        kept = []
        for i, line in enumerate(lines):
            in_zone = i < 3 or i >= n - 3
            if in_zone and line.strip() and (_line_key(line) in repeated or _PAGE_NUMBER.match(line)):
                continue
            kept.append(line)
        stripped_pages.append(kept)

    vocabulary = Counter(w.lower() for lines in stripped_pages for ln in lines for w in re.findall(r"[A-Za-z-]+", ln))
    return [_paragraphs(lines, vocabulary) for lines in stripped_pages]


def normalise_text_keep_lines(text: str) -> str:
    """Like :func:`normalise_text` but keeps the hyphenation marker ``\\x02`` and every line break."""
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    for lig, rep in _LIGATURES.items():
        text = text.replace(lig, rep)
    text = text.replace("\u00ad", "\x02").replace("\u00a0", " ").replace("\t", " ")
    return re.sub(r"[\x00\x01\x03-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


def _join_hyphenated(left: str, right: str, vocabulary: Counter[str]) -> str:
    """Join ``left`` (ending in a broken word) with the next line ``right``."""
    match = _HYPHEN_BREAK.search(left)
    first = re.match(r"[A-Za-z]+", right)
    if not match or not first:
        return left.replace("\x02", "-") + " " + right
    head, tail = match.group(1), first.group(0)
    hyphenated, joined = f"{head}-{tail}".lower(), f"{head}{tail}".lower()
    keep_hyphen = vocabulary[hyphenated] > 0 or (vocabulary[joined] == 0 and tail[:1].isupper())
    glue = "-" if keep_hyphen else ""
    return left[: match.end(1)] + glue + right


def _paragraphs(lines: list[str], vocabulary: Counter[str]) -> str:
    content = [ln.strip() for ln in lines if ln.strip()]
    lengths = sorted(len(ln) for ln in content)
    full = lengths[int(0.9 * (len(lengths) - 1))] if lengths else 0
    paragraphs: list[str] = []
    current = ""
    ends_paragraph = True  # does the previous line close its paragraph?
    prev_title = False  # was the previous line a short line without punctuation (a title or label)?
    prev_terminal = True  # did the previous line end with terminal punctuation?
    prev_short_bullet = False  # was the previous line the (short) last line of a list item?
    for line in lines:
        text = line.strip()
        if not text:
            if current:
                paragraphs.append(current)
                current = ""
            ends_paragraph, prev_title, prev_terminal, prev_short_bullet = True, False, True, False
            continue
        short = full > 0 and len(text) < 0.6 * full
        heading_position = ends_paragraph or prev_title or (short and (prev_terminal or prev_short_bullet))
        heading = _heading_markdown(text) if heading_position else None
        if heading:
            if current:
                paragraphs.append(current)
            paragraphs.append(heading)
            current = ""
            ends_paragraph, prev_title, prev_terminal, prev_short_bullet = True, False, True, False
            continue
        if current and (_BULLET.match(text) or ends_paragraph or (prev_title and text[:1].isupper())):
            paragraphs.append(current)
            current = ""
        if not current:
            current = text
        elif _HYPHEN_BREAK.search(current) and re.match(r"[a-z]", text):
            current = _join_hyphenated(current, text, vocabulary)
        else:
            current = current.replace(SOFT_BREAK, "-") + " " + text
        terminal = bool(_TERMINAL.search(text))
        ends_paragraph = full > 0 and len(text) < 0.8 * full and terminal
        prev_title = full > 0 and len(text) < 0.5 * full and not terminal
        prev_terminal = terminal
        prev_short_bullet = bool(_BULLET.match(current)) and full > 0 and len(text) < 0.8 * full
    if current:
        paragraphs.append(current)
    return normalise_text(PARAGRAPH_BREAK.join(p.replace(SOFT_BREAK, "-") for p in paragraphs))


