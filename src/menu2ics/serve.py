"""Serve the generated calendars read-only over HTTP: ``GET /<name>.ics``."""

import logging
import re
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

log = logging.getLogger(__name__)

CALENDAR_NAME = re.compile(r"[\w-]+\.ics")  # no slashes or dots: cannot leave the folder


def make_server(out_dir: Path, host: str, port: int) -> ThreadingHTTPServer:
    """An HTTP server for the ``.ics`` files directly in *out_dir*. Start it with
    ``serve_forever()``; calendars are read on every request, so updates show at once."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                self._index()
                return
            name = path.removeprefix("/")
            calendar = out_dir / name
            if not CALENDAR_NAME.fullmatch(name) or not calendar.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self._send(calendar.read_bytes(), "text/calendar; charset=utf-8")

        def _index(self) -> None:
            names = sorted(p.name for p in out_dir.glob("*.ics") if CALENDAR_NAME.fullmatch(p.name))
            items = "".join(f'<li><a href="{escape(n)}">{escape(n)}</a></li>' for n in names)
            body = f"<!doctype html><title>menu2ics</title><ul>{items}</ul>"
            self._send(body.encode(), "text/html; charset=utf-8")

        def _send(self, body: bytes, content_type: str) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            log.debug("%s %s", self.address_string(), format % args)

    return ThreadingHTTPServer((host, port), Handler)
