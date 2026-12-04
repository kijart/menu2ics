"""Folders of menu PDFs -> one .ics per folder, rewritten only when its PDFs change."""

import hashlib
import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from icalendar import Calendar, Event

from .parser import DayMenu, MenuError, parse_menu

log = logging.getLogger(__name__)

SOURCE_HASH = "X-MENU2ICS-SOURCE-HASH"
"""Calendar property holding a hash of the folder's PDFs (names and bytes) and of the code."""

CODE_HASH = b"".join(
    hashlib.sha256(Path(__file__).with_name(module).read_bytes()).digest()
    for module in ("parser.py", "sync.py")
)
"""Changes with the code that turns PDFs into calendars, so a fix rebuilds them all."""


def sync(menus_dir: Path, out_dir: Path, failed: dict[str, str] | None = None) -> list[Path]:
    """Rebuild ``out_dir/<folder>.ics`` for every folder of PDFs that changed.

    A folder's calendar holds every month in it. If any of its PDFs cannot be
    read, that calendar is left as it was and the error is logged. Pass the same
    *failed* dict on every call to log each failure once instead of every time.

    Calendars made by menu2ics whose folder is gone or has no PDFs are removed,
    unless no folder has PDFs at all (e.g. *menus_dir* is not mounted yet).

    Returns the calendars that were written.
    """
    failed = {} if failed is None else failed
    written = []
    folders = {}
    for folder in sorted(p for p in menus_dir.iterdir() if p.is_dir()):
        if pdfs := sorted(folder.glob("*.pdf")):
            folders[folder] = pdfs
    for folder, pdfs in folders.items():
        ics = out_dir / f"{folder.name}.ics"
        source_hash = _hash(pdfs)
        if failed.get(folder.name) == source_hash or _built_from(ics) == source_hash:
            continue
        try:
            menus = [day for pdf in pdfs for day in parse_menu(pdf)]
        except Exception as exc:  # a bad PDF must not stop the other folders
            failed[folder.name] = source_hash
            if isinstance(exc, MenuError):
                log.error("%s not updated: %s", ics.name, exc)
            else:
                log.exception("%s not updated: cannot read its PDFs", ics.name)
            continue
        failed.pop(folder.name, None)
        _write_atomically(ics, to_ics(folder.name, menus, source_hash))
        log.info("%s updated: %d days from %d PDF(s)", ics.name, len(menus), len(pdfs))
        written.append(ics)
    if folders:
        _remove_orphans(menus_dir, out_dir, {f.name for f in folders}, failed)
    return written


def to_ics(name: str, menus: list[DayMenu], source_hash: str = "") -> bytes:
    calendar = Calendar()
    calendar.add("prodid", "-//menu2ics//EN")
    calendar.add("version", "2.0")
    calendar.add("x-wr-calname", name)
    if source_hash:
        calendar.add(SOURCE_HASH, source_hash)
    stamp = datetime.now(UTC)
    for menu in sorted(menus, key=lambda m: m.day):
        event = Event()
        # A stable UID, so a corrected PDF updates the event instead of duplicating it.
        event.add("uid", f"{menu.day.isoformat()}@{name}.menu2ics")
        event.add("dtstamp", stamp)
        event.add("dtstart", menu.day)  # a date, so an all-day event
        event.add("dtend", menu.day + timedelta(days=1))
        event.add("summary", " · ".join(menu.items))
        event.add("description", "\n".join(menu.items))
        event.add("transp", "TRANSPARENT")  # a menu does not make anyone busy
        calendar.add_component(event)
    return calendar.to_ical()


def _remove_orphans(
    menus_dir: Path, out_dir: Path, names: set[str], failed: dict[str, str]
) -> None:
    """Remove the calendars menu2ics made for folders not in *names*."""
    for ics in sorted(out_dir.glob("*.ics")):
        if ics.stem not in names and _built_from(ics) is not None:
            ics.unlink()
            failed.pop(ics.stem, None)
            log.info("%s removed: %s has no PDFs", ics.name, menus_dir / ics.stem)


def _hash(pdfs: list[Path]) -> str:
    digest = hashlib.sha256(CODE_HASH)
    for pdf in pdfs:
        digest.update(pdf.name.encode() + b"\0" + pdf.read_bytes() + b"\0")
    return digest.hexdigest()


def _built_from(ics: Path) -> str | None:
    """The source hash recorded in an existing calendar, if any."""
    try:
        source_hash = Calendar.from_ical(ics.read_bytes()).get(SOURCE_HASH)
    except (OSError, ValueError):
        return None
    return str(source_hash) if source_hash else None


def _write_atomically(ics: Path, data: bytes) -> None:
    ics.parent.mkdir(parents=True, exist_ok=True)
    tmp = ics.with_name(ics.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, ics)  # readers never see a half-written calendar
