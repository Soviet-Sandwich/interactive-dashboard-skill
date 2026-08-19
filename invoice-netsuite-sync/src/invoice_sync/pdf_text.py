"""Extract text from a PDF while preserving page layout.

Invoice parsing needs the *visual* arrangement of a page, not the order operators
happen to appear in the content stream. A vendor's total is identifiable because it
sits on the same visual row as the word "Balance due", even though the two may be
emitted thousands of bytes apart in the stream. So this module replays the content
stream's text-positioning operators, records where each string actually landed on
the page, and rebuilds rows from those coordinates.

Stdlib only: PDF content streams are Flate-compressed and the text operators we care
about are a small, stable subset of the spec.
"""

from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field

# Rows within this many PDF units of each other are the same visual line. Content
# streams often nudge the baseline a unit or two mid-row for kerning or superscripts.
ROW_TOLERANCE = 6.0

# Horizontal gap (in units of the current font size) wide enough to read as a column
# break rather than ordinary inter-word spacing.
COLUMN_GAP_RATIO = 0.6


@dataclass
class Fragment:
    """One drawn string and the page position where it landed."""

    text: str
    x: float
    y: float
    size: float


@dataclass
class Page:
    number: int
    fragments: list[Fragment] = field(default_factory=list)

    def rows(self) -> list[list[Fragment]]:
        """Group fragments into visual rows, top of page first, left to right."""
        rows: list[list[Fragment]] = []
        for frag in sorted(self.fragments, key=lambda f: (-f.y, f.x)):
            for row in rows:
                if abs(row[0].y - frag.y) <= ROW_TOLERANCE:
                    row.append(frag)
                    break
            else:
                rows.append([frag])
        for row in rows:
            row.sort(key=lambda f: f.x)
        return rows

    def text(self) -> str:
        """Reconstruct the page as text, with wide column gaps preserved as runs of spaces."""
        lines = []
        for row in self.rows():
            parts = [row[0].text]
            for prev, frag in zip(row, row[1:]):
                gap = frag.x - (prev.x + _advance(prev.text, prev.size))
                if gap > prev.size * COLUMN_GAP_RATIO:
                    parts.append("  ")
                elif gap > 0 and not parts[-1].endswith(" "):
                    parts.append(" ")
                parts.append(frag.text)
            lines.append("".join(parts).rstrip())
        return "\n".join(lines)


def _advance(text: str, size: float) -> float:
    """Approximate the width of a drawn string.

    Real widths live in the font's metrics, which would mean resolving font
    descriptors and embedded programs. Every use here is a *relative* comparison
    between fragments on one row, so the mean glyph width of a proportional face
    is close enough to place text in the right column.
    """
    return len(text) * size * 0.5


_ESCAPES = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f", "(": "(", ")": ")", "\\": "\\"}


def _decode_literal(raw: str) -> str:
    """Decode a PDF literal string body, resolving backslash and octal escapes."""
    out: list[str] = []
    i = 0
    while i < len(raw):
        char = raw[i]
        if char != "\\":
            out.append(char)
            i += 1
            continue
        i += 1
        if i >= len(raw):
            break
        nxt = raw[i]
        if nxt in _ESCAPES:
            out.append(_ESCAPES[nxt])
            i += 1
        elif nxt == "\n":  # line continuation
            i += 1
        elif nxt.isdigit():
            octal = raw[i : i + 3]
            out.append(chr(int(octal, 8) & 0xFF))
            i += len(octal)
        else:
            out.append(nxt)
            i += 1
    return "".join(out)


def _multiply(a: tuple, b: tuple) -> tuple:
    """Multiply two PDF 2x3 affine matrices given as (a, b, c, d, e, f)."""
    a0, a1, a2, a3, a4, a5 = a
    b0, b1, b2, b3, b4, b5 = b
    return (
        a0 * b0 + a1 * b2,
        a0 * b1 + a1 * b3,
        a2 * b0 + a3 * b2,
        a2 * b1 + a3 * b3,
        a4 * b0 + a5 * b2 + b4,
        a4 * b1 + a5 * b3 + b5,
    )


IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

# One token of a content stream: a literal string, a hex string, a name, a number,
# an array delimiter, or a bare operator.
_TOKEN = re.compile(
    rb"""
      \((?:\\.|[^()\\])*\)     # literal string (escaped parens handled by the escape branch)
    | <[0-9A-Fa-f\s]*>         # hex string
    | /[^\s/\[\]<>(){}]+       # name
    | [-+]?[0-9]*\.?[0-9]+     # number
    | [\[\]]                   # array delimiters
    | [A-Za-z'"*]+             # operator
    """,
    re.VERBOSE | re.DOTALL,
)


def _content_streams(data: bytes) -> list[bytes]:
    """Return every content stream in the file, decompressed where possible."""
    streams = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.DOTALL):
        body = match.group(1)
        try:
            body = zlib.decompress(body)
        except zlib.error:
            pass  # already plain text, or a filter we do not handle (images, encryption)
        if b"BT" in body:
            streams.append(body)
    return streams


def _parse_stream(stream: bytes, page: Page) -> None:
    """Replay one content stream's text operators, appending what it draws to `page`."""
    ctm = IDENTITY
    stack: list[tuple] = []
    text_matrix = line_matrix = IDENTITY
    size = 12.0
    leading = 0.0
    operands: list = []

    def show(value: str) -> None:
        nonlocal text_matrix
        if not value:
            return
        trm = _multiply(text_matrix, ctm)
        # Scale the nominal font size by the matrix so sizes stay comparable across
        # streams that scale the whole page (this invoice draws at 0.12x).
        scale = (abs(trm[0]) + abs(trm[3])) / 2 or 1.0
        page.fragments.append(Fragment(value, trm[4], trm[5], size * scale))
        text_matrix = _multiply((1, 0, 0, 1, _advance(value, size), 0), text_matrix)

    def numbers(count: int) -> list[float] | None:
        vals = [v for v in operands[-count:] if isinstance(v, float)]
        return vals if len(vals) == count else None

    for token in (m.group(0) for m in _TOKEN.finditer(stream)):
        head = token[:1]
        if head == b"(":
            operands.append(_decode_literal(token[1:-1].decode("latin-1")))
            continue
        if head == b"<":
            hex_digits = re.sub(rb"\s", b"", token[1:-1])
            if len(hex_digits) % 2:
                hex_digits += b"0"
            operands.append(bytes.fromhex(hex_digits.decode("ascii")).decode("latin-1"))
            continue
        if head == b"/" or token in (b"[", b"]"):
            operands.append(token.decode("latin-1"))
            continue
        try:
            operands.append(float(token))
            continue
        except ValueError:
            pass

        op = token
        if op == b"q":
            stack.append(ctm)
        elif op == b"Q":
            ctm = stack.pop() if stack else IDENTITY
        elif op == b"cm":
            if (vals := numbers(6)) is not None:
                ctm = _multiply(tuple(vals), ctm)
        elif op == b"BT":
            text_matrix = line_matrix = IDENTITY
        elif op == b"Tf":
            if (vals := numbers(1)) is not None:
                size = vals[0]
        elif op == b"TL":
            if (vals := numbers(1)) is not None:
                leading = vals[0]
        elif op == b"Tm":
            if (vals := numbers(6)) is not None:
                text_matrix = line_matrix = tuple(vals)
        elif op in (b"Td", b"TD"):
            if (vals := numbers(2)) is not None:
                if op == b"TD":
                    leading = -vals[1]
                line_matrix = _multiply((1, 0, 0, 1, vals[0], vals[1]), line_matrix)
                text_matrix = line_matrix
        elif op == b"T*":
            line_matrix = _multiply((1, 0, 0, 1, 0, -leading), line_matrix)
            text_matrix = line_matrix
        elif op == b"Tj":
            if operands and isinstance(operands[-1], str):
                show(operands[-1])
        elif op in (b"'", b'"'):
            line_matrix = _multiply((1, 0, 0, 1, 0, -leading), line_matrix)
            text_matrix = line_matrix
            if operands and isinstance(operands[-1], str):
                show(operands[-1])
        elif op == b"TJ":
            # Array of alternating strings and kerning adjustments, in thousandths
            # of an em, subtracted from the advance.
            start = len(operands) - 1 - operands[::-1].index("[") if "[" in operands else 0
            for item in operands[start:]:
                if isinstance(item, str) and item not in ("[", "]"):
                    show(item)
                elif isinstance(item, float):
                    text_matrix = _multiply((1, 0, 0, 1, -item / 1000.0 * size, 0), text_matrix)
        operands = []


def extract_pages(path: str) -> list[Page]:
    """Extract every page of `path` as positioned text fragments."""
    with open(path, "rb") as handle:
        data = handle.read()
    pages = []
    for index, stream in enumerate(_content_streams(data), start=1):
        page = Page(number=index)
        _parse_stream(stream, page)
        if page.fragments:
            pages.append(page)
    return pages


def extract_text(path: str) -> str:
    """Extract `path` as layout-preserving plain text, pages separated by form feeds."""
    return "\f".join(page.text() for page in extract_pages(path))
