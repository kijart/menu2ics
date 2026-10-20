"""Parsing the two real October 2026 menus (tests/fixtures/<name>/2026-10.pdf)."""

import shutil
from datetime import date
from pathlib import Path

import pytest

from menu2ics.parser import MenuError, parse_menu

FIXTURES = Path(__file__).parent / "fixtures"
MENU_A = FIXTURES / "menu-a" / "2026-10.pdf"
MENU_B = FIXTURES / "menu-b" / "2026-10.pdf"

SCHOOL_DAYS = [1, 2, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16, 19, 20, 21, 22, 23, 26, 27, 28, 29, 30]


def test_menu_a_has_every_school_day() -> None:
    menu = parse_menu(MENU_A)

    assert sorted(d.day for d in menu) == [date(2026, 10, d) for d in SCHOOL_DAYS]


def test_menu_a_day_text_is_clean() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_A)}

    assert menu[date(2026, 10, 1)] == ["Menestra de verduras pollo con tomate", "Yogur"]
    assert menu[date(2026, 10, 2)] == ["Bacalao ajoarriero", "Fruta de temporada"]
    assert menu[date(2026, 10, 12)] == ["Fiesta"]
    assert menu[date(2026, 10, 19)] == ["Coditos a la carbonara", "Fruta de temporada"]
    assert menu[date(2026, 10, 30)] == ["Arroz con tomate y merluza", "Fruta de temporada"]


def test_menu_b_skips_days_without_menu() -> None:
    menu = parse_menu(MENU_B)

    assert sorted(d.day for d in menu) == [
        date(2026, 10, d) for d in SCHOOL_DAYS if d != 12  # day 12 is empty
    ]


def test_menu_b_day_text_is_clean() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_B)}

    assert menu[date(2026, 10, 1)] == [
        "Coliflor ecólogica rehogada con ajito y aceite de oliva",
        "Cinta de lomo fresca en salsa de calabaza con patata cocida",
        "Pan integral y Fruta",
    ]
    assert menu[date(2026, 10, 2)] == [
        "Espaguetis salteados con verduritas",
        "Tacos de atun en salsa de tomate",
        "Pan y Postre Lácteo",
    ]
    assert menu[date(2026, 10, 30)] == [
        "Arroz con verduras",
        "Filete de pollo encebollado c/ Lechuga",
        "Pan y Postre Lácteo",
    ]


def test_month_comes_from_the_file_name(tmp_path: Path) -> None:
    pdf = tmp_path / "menu.pdf"
    shutil.copy(MENU_A, pdf)

    with pytest.raises(MenuError, match="file name must be YYYY-MM.pdf"):
        parse_menu(pdf)


def test_file_name_must_match_the_month_in_the_pdf(tmp_path: Path) -> None:
    pdf = tmp_path / "2026-11.pdf"
    shutil.copy(MENU_A, pdf)

    with pytest.raises(MenuError, match="says OCTUBRE 2026 but the file name is 2026-11"):
        parse_menu(pdf)


def test_a_file_that_is_not_a_pdf_is_a_menu_error(tmp_path: Path) -> None:
    pdf = tmp_path / "2026-10.pdf"
    pdf.write_bytes(b"not a pdf")

    with pytest.raises(MenuError, match="cannot read the PDF"):
        parse_menu(pdf)
