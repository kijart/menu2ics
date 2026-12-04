"""Serve the generated calendars read-only over HTTP: ``GET /<name>.ics``."""

import logging
import re
from datetime import UTC
from email.utils import formatdate, parsedate_to_datetime
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

log = logging.getLogger(__name__)

CALENDAR_NAME = re.compile(r"[\w-]+\.ics")  # no slashes or dots: cannot leave the folder


def make_server(out_dir: Path, host: str, port: int) -> ThreadingHTTPServer:
    """An HTTP server for the ``.ics`` files directly in *out_dir*. Start it with
    ``serve_forever()``; calendars are read on every request, so updates show at once.

    Calendars carry ``Last-Modified`` and answer ``If-Modified-Since`` with 304,
    so clients that poll do not download an unchanged calendar again."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._respond(with_body=True)

        def do_HEAD(self) -> None:
            self._respond(with_body=False)

        def _respond(self, with_body: bool) -> None:
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                self._send(self._index(), "text/html; charset=utf-8", with_body)
                return
            name = path.removeprefix("/")
            calendar = out_dir / name
            if not CALENDAR_NAME.fullmatch(name) or not calendar.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)  # no body for HEAD
                return
            modified = int(calendar.stat().st_mtime)  # HTTP dates have whole seconds
            last_modified = formatdate(modified, usegmt=True)
            if self._not_modified_since(modified):
                self.send_response(HTTPStatus.NOT_MODIFIED)
                self.send_header("Last-Modified", last_modified)
                self.end_headers()
                return
            self._send(
                calendar.read_bytes(),
                "text/calendar; charset=utf-8",
                with_body,
                {"Last-Modified": last_modified},
            )

        def _not_modified_since(self, modified: int) -> bool:
            header = self.headers.get("If-Modified-Since")
            if not header:
                return False
            try:
                since = parsedate_to_datetime(header)
            except (TypeError, ValueError, IndexError):
                return False  # a malformed date is ignored, as HTTP says
            if since.tzinfo is None:
                since = since.replace(tzinfo=UTC)
            return modified <= since.timestamp()

        def _index(self) -> bytes:
            names = sorted(p.name for p in out_dir.glob("*.ics") if CALENDAR_NAME.fullmatch(p.name))
            items = "".join(f'<li><a href="{escape(n)}">{escape(n)}</a></li>' for n in names)
            return f"<!doctype html><title>menu2ics</title><ul>{items}</ul>".encode()

        def _send(
            self,
            body: bytes,
            content_type: str,
            with_body: bool,
            headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if with_body:
                self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            log.debug("%s %s", self.address_string(), format % args)

    return ThreadingHTTPServer((host, port), Handler)
