"""Read a monthly school-menu PDF laid out as a Monday-Friday calendar grid.

The file name gives the month (``YYYY-MM.pdf``). On the page we find:

* the weekday headers ("Lunes" ... "Viernes"), which give the column edges;
* one day-number label per cell ("5" in a big font, or "- Día 5 -");
* the menu text inside each cell.

Columns come from each date's weekday, rows from the day labels' vertical
position, so the same code reads different templates.
"""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import pdfplumber

WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes")
MONTHS = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
    "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)
BIG_FONT = 14  # day numbers drawn as big standalone digits
SAME_LINE = 3  # points between char tops still on the same line
LEGEND = ("alérgenos", "gluten")  # first word of the allergen legend at the bottom


class MenuError(ValueError):
    """The PDF cannot be read as a monthly menu."""


@dataclass(frozen=True)
class DayMenu:
    day: date
    items: list[str]  # dishes/desserts, in reading order


def parse_menu(pdf_path: Path) -> list[DayMenu]:
    year, month = _month_from_name(pdf_path)
    try:
        pdf = pdfplumber.open(pdf_path)
    except Exception as exc:  # pdfminer raises several types for damaged files
        raise MenuError(f"{pdf_path}: cannot read the PDF ({exc})") from exc
    with pdf:
        page = pdf.pages[0].filter(_upright)
        words = page.extract_words(extra_attrs=["size"])
        _check_month_in_pdf(words, year, month, pdf_path)
        edges = _column_edges(words, page.width)
        labels = _day_labels(words)
        rows = _row_tops([top for _, top, _ in labels])
        bottom = _grid_bottom(words, rows, page.height)
        skip = [box for _, _, box in labels if box] + _header_boxes(words)

        menus = []
        for number, top, _ in sorted(labels):
            day = _date(year, month, number, pdf_path)
            row = max(i for i, row_top in enumerate(rows) if row_top <= top + SAME_LINE)
            y1 = rows[row + 1] if row + 1 < len(rows) else bottom
            col = day.weekday()
            cell = (edges[col], rows[row] - SAME_LINE, edges[col + 1], y1 - SAME_LINE)
            items = _cell_items(page.chars, cell, skip)
            if items:
                menus.append(DayMenu(day, items))
    if not menus:
        raise MenuError(f"{pdf_path}: no menu found")
    return menus


def _grid_bottom(words: list[dict], rows: list[float], page_height: float) -> float:
    """Bottom of the last row: as tall as the others, and above the allergen legend."""
    legend = min(
        (w["top"] for w in words if w["text"].lower().startswith(LEGEND)), default=page_height
    )
    if len(rows) < 2:
        return legend
    heights = sorted(b - a for a, b in zip(rows, rows[1:]))
    return min(legend, rows[-1] + heights[len(heights) // 2])


def _upright(obj: dict[str, Any]) -> bool:
    """Drop rotated text (vertical sidebars)."""
    return obj.get("object_type") != "char" or obj.get("upright", True)


def _month_from_name(pdf_path: Path) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{4})-(\d{2})", pdf_path.stem)
    if not match or not 1 <= int(match[2]) <= 12:
        raise MenuError(f"{pdf_path}: file name must be YYYY-MM.pdf, e.g. 2026-10.pdf")
    return int(match[1]), int(match[2])


def _check_month_in_pdf(words: list[dict], year: int, month: int, pdf_path: Path) -> None:
    """If the PDF names its month ("OCTUBRE 2026"), it must match the file name."""
    texts = [w["text"].lower() for w in words]
    for i, text in enumerate(texts[:-1]):
        if text in MONTHS and re.fullmatch(r"\d{4}", texts[i + 1]):
            found = (int(texts[i + 1]), MONTHS.index(text) + 1)
            if found != (year, month):
                raise MenuError(
                    f"{pdf_path}: the PDF says {text.upper()} {texts[i + 1]} "
                    f"but the file name is {year}-{month:02d}"
                )
            return


def _column_edges(words: list[dict], width: float) -> list[float]:
    centers = {}
    for w in words:
        name = w["text"].lower()
        if name in WEEKDAYS and name not in centers:
            centers[name] = (w["x0"] + w["x1"]) / 2
    missing = [d for d in WEEKDAYS if d not in centers]
    if missing:
        raise MenuError(f"weekday headers not found: {', '.join(missing)}")
    xs = [centers[d] for d in WEEKDAYS]
    return [0.0, *((a + b) / 2 for a, b in zip(xs, xs[1:])), width]


def _header_boxes(words: list[dict]) -> list[tuple[float, float, float, float]]:
    return [_box(w) for w in words if w["text"].lower() in WEEKDAYS]


def _day_labels(words: list[dict]) -> list[tuple[int, float, tuple | None]]:
    """(day number, top, box to skip) for "5" in a big font or "- Día 5 -"."""
    labels = []
    for i, w in enumerate(words):
        if not re.fullmatch(r"\d{1,2}", w["text"]):
            continue
        if w["size"] > BIG_FONT:
            labels.append((int(w["text"]), w["top"], None))  # skipped by font size
        elif i and words[i - 1]["text"] == "Día":
            group = words[max(i - 2, 0) : i + 2]  # "-", "Día", "5", "-"
            box = (min(g["x0"] for g in group), min(g["top"] for g in group),
                   max(g["x1"] for g in group), max(g["bottom"] for g in group))
            labels.append((int(w["text"]), w["top"], box))
    return labels


def _row_tops(tops: list[float]) -> list[float]:
    rows: list[float] = []
    for top in sorted(tops):
        if not rows or top - rows[-1] > 15:
            rows.append(top)
    return rows


def _date(year: int, month: int, number: int, pdf_path: Path) -> date:
    try:
        day = date(year, month, number)
    except ValueError as exc:
        raise MenuError(f"{pdf_path}: day {number} does not exist in {year}-{month:02d}") from exc
    if day.weekday() > 4:
        raise MenuError(
            f"{pdf_path}: day {number} is a weekend in {year}-{month:02d}; is the file name right?"
        )
    return day


def _box(w: dict) -> tuple[float, float, float, float]:
    return (w["x0"], w["top"], w["x1"], w["bottom"])


def _inside(x: float, y: float, box: tuple[float, float, float, float]) -> bool:
    return box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _cell_items(chars: list[dict], cell: tuple, skip: list[tuple]) -> list[str]:
    """Text in *cell*, as paragraphs separated by vertical gaps."""
    picked = []
    for c in chars:
        if not c.get("upright", True) or (c["size"] > BIG_FONT and c["text"].isdigit()):
            continue
        x, y = (c["x0"] + c["x1"]) / 2, (c["top"] + c["bottom"]) / 2
        if _inside(x, y, cell) and not any(_inside(x, y, box) for box in skip):
            picked.append(c)

    lines: list[list[dict]] = []  # chars keep the PDF's order within a line
    for c in picked:
        line = next((ln for ln in lines if abs(c["top"] - ln[0]["top"]) <= SAME_LINE), None)
        if line is None:
            lines.append([c])
        else:
            line.append(c)
    lines.sort(key=lambda ln: ln[0]["top"])

    paragraphs: list[list[str]] = []
    previous = None
    for line in lines:
        text = _clean_line("".join(c["text"] for c in line))
        if not text:
            continue
        height = line[0]["bottom"] - line[0]["top"]
        if previous is None or line[0]["top"] - previous["bottom"] > height * 0.8:
            paragraphs.append([])
        paragraphs[-1].append(text)
        previous = line[0]
    return [_sentence_case(" ".join(p)) for p in paragraphs]


def _clean_line(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if re.match(r"Kcal:", text):  # nutrition facts
        return ""
    return re.sub(r"^(E-|[.*])\s*", "", text)  # dish markers


def _sentence_case(text: str) -> str:
    """'POLLO CON TOMATE' -> 'Pollo con tomate'; mixed case is left alone."""
    return text.capitalize() if text.isupper() else text
