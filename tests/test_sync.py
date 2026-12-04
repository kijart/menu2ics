"""Turning folders of PDFs into .ics files, as the watcher does."""

import os
import shutil
from pathlib import Path

from icalendar import Calendar

from menu2ics.sync import sync

FIXTURES = Path(__file__).parent / "fixtures"


def menus_dir(tmp_path: Path) -> Path:
    menus = tmp_path / "menus"
    shutil.copytree(FIXTURES, menus)
    return menus


def events(ics: Path) -> dict[str, str]:
    calendar = Calendar.from_ical(ics.read_bytes())
    return {
        event["DTSTART"].dt.isoformat(): str(event["SUMMARY"])
        for event in calendar.walk("VEVENT")
    }


def test_one_calendar_per_folder(tmp_path: Path) -> None:
    out = tmp_path / "ics"

    written = sync(menus_dir(tmp_path), out)

    assert sorted(p.name for p in written) == ["menu-a.ics", "menu-b.ics"]
    menu_a = events(out / "menu-a.ics")
    assert len([day for day in menu_a if day.startswith("2026-10")]) == 22
    assert menu_a["2026-10-01"] == "Menestra de verduras · Pollo con tomate · Yogur"


def test_events_are_all_day_with_stable_uids(tmp_path: Path) -> None:
    out = tmp_path / "ics"
    sync(menus_dir(tmp_path), out)

    calendar = Calendar.from_ical((out / "menu-b.ics").read_bytes())
    event = next(e for e in calendar.walk("VEVENT") if e["DTSTART"].dt.isoformat() == "2026-10-02")

    assert event["DTSTART"].params["VALUE"] == "DATE"
    assert str(event["UID"]) == "2026-10-02@menu-b.menu2ics"
    assert str(event["DESCRIPTION"]).splitlines() == [
        "Espaguetis salteados con verduritas",
        "Tacos de atun en salsa de tomate",
        "Pan y Postre Lácteo",
    ]


def test_unchanged_folders_are_not_rewritten(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    assert sync(menus, out) == []


def test_a_changed_pdf_regenerates_only_its_calendar(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    pdf = menus / "menu-b" / "2026-10.pdf"
    shutil.copy(menus / "menu-a" / "2026-10.pdf", pdf)  # a corrected menu replaces it
    os.utime(pdf, (2_000_000_000, 2_000_000_000))

    assert sync(menus, out) == [out / "menu-b.ics"]
    assert events(out / "menu-b.ics")["2026-10-01"].startswith("Menestra de verduras")


def test_a_broken_pdf_keeps_the_previous_calendar(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)
    before = (out / "menu-a.ics").read_bytes()

    (menus / "menu-a" / "2026-11.pdf").write_bytes(b"not a pdf")

    assert sync(menus, out) == []
    assert (out / "menu-a.ics").read_bytes() == before


def test_folders_without_pdfs_are_ignored(tmp_path: Path) -> None:
    menus = menus_dir(tmp_path)
    (menus / "empty").mkdir()

    written = sync(menus, tmp_path / "ics")

    assert "empty.ics" not in [p.name for p in written]


def test_a_copied_pdf_with_an_old_date_is_still_picked_up(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    pdf = menus / "menu-b" / "2026-10.pdf"
    shutil.copy(menus / "menu-a" / "2026-10.pdf", pdf)
    os.utime(pdf, (0, 0))  # e.g. copied with Finder, which keeps the original date

    assert sync(menus, out) == [out / "menu-b.ics"]


def test_a_broken_pdf_is_reported_once(tmp_path: Path, caplog) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    (menus / "menu-a" / "2026-11.pdf").write_bytes(b"not a pdf")
    failed: dict[str, str] = {}

    sync(menus, out, failed)
    sync(menus, out, failed)

    assert sum("menu-a.ics not updated" in r.message for r in caplog.records) == 1


def test_a_new_version_of_the_code_rebuilds_every_calendar(tmp_path: Path, monkeypatch) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    monkeypatch.setattr("menu2ics.sync.CODE_HASH", b"a parser fix")

    assert sorted(p.name for p in sync(menus, out)) == ["menu-a.ics", "menu-b.ics"]


def test_a_removed_folder_removes_its_calendar(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    shutil.rmtree(menus / "menu-b")
    sync(menus, out)

    assert sorted(p.name for p in out.iterdir()) == ["menu-a.ics"]


def test_a_folder_emptied_of_pdfs_removes_its_calendar(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    for pdf in (menus / "menu-b").glob("*.pdf"):
        pdf.unlink()
    sync(menus, out)

    assert not (out / "menu-b.ics").exists()


def test_calendars_not_made_by_menu2ics_are_kept(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    out.mkdir()
    other = out / "holidays.ics"
    other.write_bytes(b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n")

    sync(menus, out)

    assert other.exists()


def test_an_empty_menus_folder_removes_nothing(tmp_path: Path) -> None:
    menus, out = menus_dir(tmp_path), tmp_path / "ics"
    sync(menus, out)

    shutil.rmtree(menus)
    menus.mkdir()  # e.g. a volume that is not mounted yet
    sync(menus, out)

    assert sorted(p.name for p in out.iterdir()) == ["menu-a.ics", "menu-b.ics"]
