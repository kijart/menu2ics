"""Parsing the real menus in tests/fixtures/<name>/YYYY-MM.pdf."""

import shutil
from datetime import date
from pathlib import Path

import pytest

from menu2ics.parser import MenuError, _column_edges, _day_labels, parse_menu

FIXTURES = Path(__file__).parent / "fixtures"
MENU_A = FIXTURES / "menu-a" / "2026-10.pdf"
MENU_A_DEC = FIXTURES / "menu-a" / "2026-12.pdf"
MENU_B = FIXTURES / "menu-b" / "2026-10.pdf"
MENU_B_SEP = FIXTURES / "menu-b" / "2026-09.pdf"
MENU_B_NOV = FIXTURES / "menu-b" / "2026-11.pdf"
MENU_B_DEC = FIXTURES / "menu-b" / "2026-12.pdf"

SCHOOL_DAYS = [1, 2, 5, 6, 7, 8, 9, 12, 13, 14, 15, 16, 19, 20, 21, 22, 23, 26, 27, 28, 29, 30]


def test_menu_a_has_every_school_day() -> None:
    menu = parse_menu(MENU_A)

    assert sorted(d.day for d in menu) == [date(2026, 10, d) for d in SCHOOL_DAYS]


def test_menu_a_day_text_is_clean() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_A)}

    assert menu[date(2026, 10, 1)] == ["Menestra de verduras", "Pollo con tomate", "Yogur"]
    assert menu[date(2026, 10, 2)] == ["Bacalao ajoarriero", "Fruta de temporada"]
    assert menu[date(2026, 10, 12)] == ["Fiesta"]
    assert menu[date(2026, 10, 19)] == ["Coditos a la carbonara", "Fruta de temporada"]
    assert menu[date(2026, 10, 30)] == ["Arroz con tomate y merluza", "Fruta de temporada"]


def test_menu_a_all_caps_dishes_end_where_a_line_does_not_end_in_a_connector() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_A)}

    assert menu[date(2026, 10, 5)] == ["Pavo con arroz y verduras", "Fruta de temporada"]
    assert menu[date(2026, 10, 6)] == ["Pisto", "Merluza a la plancha", "Yogur"]
    assert menu[date(2026, 10, 8)] == [
        "Judías verdes salteadas",
        "Croquetas caseras de pollo",
        "Yogur",
    ]


def test_menu_a_mixed_case_dishes_start_with_a_capital() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_A_DEC)}

    assert menu[date(2026, 12, 1)] == [
        "Crema de guisantes y zanahoria",
        "Tortilla de patatas",
        "Fruta de temporada",
    ]
    assert menu[date(2026, 12, 3)] == [
        "Arroz pilaff con zanahoria",
        "Merluza a la plancha con ensalada de lechuga, zanahoria y maíz",
        "Yogur natural",
    ]


def test_text_at_the_bottom_of_a_cell_stays_in_its_row() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_A_DEC)}

    assert menu[date(2026, 12, 16)][-1] == "Fruta de temporada"
    assert menu[date(2026, 12, 23)] == [
        "Lentejas guisadas con arroz y verduras",
        "Ensalada de pepino y tomate",
        "Fruta de temporada",
    ]


def test_menu_b_skips_days_without_menu() -> None:
    menu = parse_menu(MENU_B)

    assert sorted(d.day for d in menu) == [
        date(2026, 10, d)
        for d in SCHOOL_DAYS
        if d != 12  # day 12 is empty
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


def test_menu_b_a_dish_marker_starts_a_new_dish() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_B_SEP)}

    assert menu[date(2026, 9, 7)] == [
        "Macarrones integrales con salsa de tomate",
        "Albondigas de burger meat mixta en salsa casera con patatas cuadro",
        "Pan y Fruta",
    ]


def test_menu_b_a_line_ending_in_a_connector_continues_past_allergen_icons() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_B_NOV)}

    assert menu[date(2026, 11, 3)] == [
        "Macarrones integrales a la napolitana",
        "Filete de bacalao rebozado c/ Lechuga y remolacha",
        "Pan integral y Fruta",
    ]


def test_a_word_that_runs_into_a_day_label_keeps_its_last_letter() -> None:
    menu = {d.day: d.items for d in parse_menu(MENU_B_DEC)}

    assert menu[date(2026, 12, 15)][0] == "Crema de calabacín con queso crema"
    assert menu[date(2026, 12, 17)][0] == "Macarrones integrales a la napolitana"


def test_month_comes_from_the_file_name(tmp_path: Path) -> None:
    pdf = tmp_path / "menu.pdf"
    shutil.copy(MENU_A, pdf)

    with pytest.raises(MenuError, match=r"file name must be YYYY-MM\.pdf"):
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


def test_a_pdf_with_more_pages_warns_that_only_the_first_is_read(tmp_path: Path, caplog) -> None:
    import pypdfium2  # a pdfplumber dependency

    pdf = pypdfium2.PdfDocument(MENU_A)
    pdf.import_pages(pypdfium2.PdfDocument(MENU_A))
    two_pages = tmp_path / "2026-10.pdf"
    pdf.save(two_pages)

    assert len(parse_menu(two_pages)) == len(parse_menu(MENU_A))
    assert "2 pages; only the first is read" in caplog.text


def word(text: str, x0: float, top: float = 100, size: float = 8) -> dict:
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + 5 * len(text),
        "top": top,
        "bottom": top + size,
        "size": size,
    }


@pytest.mark.parametrize("dia", ["Día", "DÍA", "Dia", "DIA", "día"])
def test_day_labels_ignore_case_and_accents(dia: str) -> None:
    words = [word("-", 10), word(dia, 15), word("5", 40), word("-", 50)]

    assert [(n, top) for n, top, _ in _day_labels(words)] == [(5, 100)]


def test_weekday_headers_ignore_case_and_accents() -> None:
    names = ["LUNES", "Martes", "MIERCOLES", "jueves", "VIERNES"]
    words = [word(name, 100 * i) for i, name in enumerate(names)]

    assert len(_column_edges(words, 500)) == 6
