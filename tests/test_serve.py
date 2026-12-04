"""Serving the generated calendars over HTTP."""

import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from menu2ics.serve import make_server


@pytest.fixture
def base_url(tmp_path: Path) -> Iterator[str]:
    out = tmp_path / "ics"
    out.mkdir()
    (out / "menu-a.ics").write_bytes(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n")
    (out / "menu-b.ics").write_bytes(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n")
    (out / "menu-b.ics.tmp").write_bytes(b"half written")
    (out / "notes.txt").write_text("private")
    (tmp_path / "secret.ics").write_text("outside the folder")

    server = make_server(out, "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def get(url: str) -> tuple[int, str, bytes]:
    try:
        with urllib.request.urlopen(url) as response:
            return response.status, response.headers["Content-Type"], response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers["Content-Type"], error.read()


def test_calendar_is_served_as_text_calendar(base_url: str) -> None:
    status, content_type, body = get(f"{base_url}/menu-a.ics")

    assert status == 200
    assert content_type == "text/calendar; charset=utf-8"
    assert body == b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"


def test_index_lists_the_calendars(base_url: str) -> None:
    status, content_type, body = get(f"{base_url}/")

    assert status == 200
    assert content_type.startswith("text/html")
    assert b'href="menu-a.ics"' in body and b'href="menu-b.ics"' in body
    assert b"tmp" not in body and b"notes" not in body


@pytest.mark.parametrize(
    "path",
    ["/missing.ics", "/notes.txt", "/menu-b.ics.tmp", "/../secret.ics", "/%2e%2e/secret.ics"],
)
def test_anything_else_is_not_found(base_url: str, path: str) -> None:
    status, _, body = get(f"{base_url}{path}")

    assert status == 404
    assert b"outside" not in body and b"private" not in body


def request(url: str, method: str = "GET", headers: dict[str, str] | None = None):
    req = urllib.request.Request(url, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as response:
            return response.status, response.headers, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.headers, error.read()


def test_head_gives_the_headers_without_the_body(base_url: str) -> None:
    status, headers, body = request(f"{base_url}/menu-a.ics", "HEAD")

    assert status == 200
    assert headers["Content-Type"] == "text/calendar; charset=utf-8"
    assert headers["Content-Length"] == str(len(b"BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n"))
    assert body == b""


def test_head_of_a_missing_calendar_is_not_found(base_url: str) -> None:
    status, _, _ = request(f"{base_url}/missing.ics", "HEAD")

    assert status == 404


def test_calendar_says_when_it_last_changed(base_url: str) -> None:
    _, headers, _ = request(f"{base_url}/menu-a.ics")

    assert headers["Last-Modified"].endswith(" GMT")


def test_an_unchanged_calendar_is_not_sent_again(base_url: str) -> None:
    _, headers, _ = request(f"{base_url}/menu-a.ics")

    status, _, body = request(
        f"{base_url}/menu-a.ics", headers={"If-Modified-Since": headers["Last-Modified"]}
    )

    assert status == 304
    assert body == b""


def test_a_changed_calendar_is_sent_again(base_url: str) -> None:
    status, _, body = request(
        f"{base_url}/menu-a.ics", headers={"If-Modified-Since": "Thu, 01 Jan 2015 00:00:00 GMT"}
    )

    assert status == 200
    assert body.startswith(b"BEGIN:VCALENDAR")


def test_a_malformed_if_modified_since_is_ignored(base_url: str) -> None:
    status, _, _ = request(f"{base_url}/menu-a.ics", headers={"If-Modified-Since": "yesterday"})

    assert status == 200
