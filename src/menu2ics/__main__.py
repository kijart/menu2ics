"""Entry point: ``menu2ics [--menus DIR] [--out DIR] [--interval S] [--port N] [--once]``,
and ``menu2ics healthcheck [--port N]`` for container health checks."""

import argparse
import logging
import signal
import sys
import threading
import time
import urllib.request
from pathlib import Path

from .serve import make_server
from .sync import sync

log = logging.getLogger("menu2ics")

DEFAULT_PORT = 8090
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def utc_formatter() -> logging.Formatter:
    """Log timestamps in UTC, e.g. ``2026-10-18T22:30:00.123Z``."""
    formatter = logging.Formatter(
        "%(asctime)s.%(msecs)03dZ %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    formatter.converter = time.gmtime
    return formatter


def watch(menus: Path, out: Path, interval: float) -> None:
    """Sync now, then every *interval* seconds, until interrupted."""
    log.info("watching %s every %gs, writing to %s", menus, interval, out)
    failed: dict[str, str] = {}
    while True:
        sync(menus, out, failed)
        time.sleep(interval)


class _Stop(Exception):
    """Raised by the SIGTERM handler to leave the watch loop."""


def _stop(signum: int, frame: object) -> None:
    raise _Stop


def healthcheck(port: int) -> int:
    """0 if the calendars are served on *port* of this host, else 1."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=3) as response:
            if response.status == 200:
                return 0
            reason = f"HTTP {response.status}"
    except OSError as exc:
        reason = str(exc)
    print(f"unhealthy: {reason}", file=sys.stderr)
    return 1


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Turn folders of monthly menu PDFs (<menus>/<name>/YYYY-MM.pdf) "
        "into calendars (<out>/<name>.ics), and keep them updated."
    )
    parser.add_argument(
        "--menus",
        type=Path,
        default=Path("data/menus"),
        help="folder with one sub-folder of PDFs per menu (default: data/menus)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/ics"),
        help="where the .ics files are written (default: data/ics)",
    )
    parser.add_argument(
        "--interval", type=float, default=3600, help="seconds between checks (default: 3600)"
    )
    parser.add_argument(
        "--port",
        type=int,
        help="serve the calendars over HTTP on this port, "
        f"e.g. http://HOST:PORT/<name>.ics (default: {DEFAULT_PORT}; "
        "not with --once)",
    )
    parser.add_argument("--host", default="0.0.0.0", help="address to serve on (default: 0.0.0.0)")
    parser.add_argument("--once", action="store_true", help="sync once and exit")
    parser.add_argument(
        "--log-level",
        type=str.upper,
        default="INFO",
        choices=LOG_LEVELS,
        help="DEBUG also logs every HTTP request (default: INFO)",
    )
    commands = parser.add_subparsers(dest="command", metavar="{healthcheck}")
    check = commands.add_parser("healthcheck", help="exit 0 if the calendars are being served")
    check.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"port to check on 127.0.0.1 (default: {DEFAULT_PORT})",
    )
    args = parser.parse_args()

    if args.command == "healthcheck":
        sys.exit(healthcheck(args.port))

    handler = logging.StreamHandler()
    handler.setFormatter(utc_formatter())
    logging.basicConfig(level=args.log_level, handlers=[handler])

    if not args.menus.is_dir():
        parser.error(f"menus folder not found: {args.menus}")
    if args.once:
        if args.port is not None:
            parser.error("--port cannot be used with --once")
        sync(args.menus, args.out)
        return
    port = DEFAULT_PORT if args.port is None else args.port
    server = make_server(args.out, args.host, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("serving calendars on http://%s:%d/", args.host, server.server_address[1])
    signal.signal(signal.SIGTERM, _stop)  # as PID 1 in a container, SIGTERM is ignored otherwise
    try:
        watch(args.menus, args.out, args.interval)
    except (KeyboardInterrupt, _Stop):
        log.info("stopping")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
