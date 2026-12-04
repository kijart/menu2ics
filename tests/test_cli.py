"""Command-line defaults."""

import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def test_checks_every_hour_by_default() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "menu2ics", "--help"], capture_output=True, text=True, check=True
    )
    assert "seconds between checks (default: 3600)" in result.stdout


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-m", "menu2ics", *args], capture_output=True, text=True)


def test_serves_on_port_8090_by_default(tmp_path: Path) -> None:
    (tmp_path / "menus").mkdir()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "menu2ics",
            "--menus",
            str(tmp_path / "menus"),
            "--out",
            str(tmp_path / "ics"),
            "--host",
            "127.0.0.1",
        ],
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen("http://127.0.0.1:8090/", timeout=1) as response:
                    assert response.status == 200
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise AssertionError("nothing served on port 8090")
    finally:
        proc.terminate()
        proc.wait()


def test_once_does_not_serve(tmp_path: Path) -> None:
    (tmp_path / "menus").mkdir()
    result = run("--menus", str(tmp_path / "menus"), "--out", str(tmp_path / "ics"), "--once")
    assert result.returncode == 0
    assert "serving" not in result.stderr


def test_once_still_rejects_port(tmp_path: Path) -> None:
    (tmp_path / "menus").mkdir()
    result = run("--menus", str(tmp_path / "menus"), "--once", "--port", "8090")
    assert result.returncode == 2
    assert "--port cannot be used with --once" in result.stderr


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(tmp_path: Path, port: int) -> subprocess.Popen[str]:
    (tmp_path / "menus").mkdir(exist_ok=True)
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "menu2ics",
            "--menus",
            str(tmp_path / "menus"),
            "--out",
            str(tmp_path / "ics"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1).close()
            return proc
        except OSError:
            time.sleep(0.1)
    proc.kill()
    raise AssertionError(f"nothing served on port {port}")


def test_reads_and_writes_under_data_by_default() -> None:
    help_text = " ".join(run("--help").stdout.split())  # argparse wraps to the terminal
    assert "(default: data/menus)" in help_text
    assert "(default: data/ics)" in help_text


def test_sigterm_stops_at_once(tmp_path: Path) -> None:
    proc = start_server(tmp_path, free_port())

    proc.send_signal(signal.SIGTERM)

    assert proc.wait(timeout=3) == 0  # docker stop sends SIGTERM to PID 1
    assert "stopping" in proc.stderr.read()


def test_healthcheck_passes_while_serving(tmp_path: Path) -> None:
    port = free_port()
    proc = start_server(tmp_path, port)
    try:
        result = run("healthcheck", "--port", str(port))
    finally:
        proc.terminate()
        proc.wait()

    assert result.returncode == 0


def test_healthcheck_fails_when_nothing_serves() -> None:
    result = run("healthcheck", "--port", str(free_port()))

    assert result.returncode == 1
    assert "unhealthy" in result.stderr


def test_log_level_hides_lower_levels(tmp_path: Path) -> None:
    menus = Path(__file__).parent / "fixtures"
    args = ("--menus", str(menus), "--once")

    info = run(*args, "--out", str(tmp_path / "info"))
    warning = run(*args, "--out", str(tmp_path / "warning"), "--log-level", "warning")

    assert "updated" in info.stderr
    assert warning.returncode == 0 and "updated" not in warning.stderr
    assert (tmp_path / "warning" / "menu-a.ics").exists()


def test_log_level_debug_logs_http_requests(tmp_path: Path) -> None:
    port = free_port()
    (tmp_path / "menus").mkdir()
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "menu2ics",
            "--menus",
            str(tmp_path / "menus"),
            "--out",
            str(tmp_path / "ics"),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "DEBUG",
        ],
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=1).close()
                break
            except OSError:
                time.sleep(0.1)
    finally:
        proc.terminate()
        proc.wait()

    assert '"GET / HTTP/1.1" 200' in proc.stderr.read()


def test_log_level_rejects_unknown_levels(tmp_path: Path) -> None:
    (tmp_path / "menus").mkdir()
    result = run("--menus", str(tmp_path / "menus"), "--once", "--log-level", "loud")

    assert result.returncode == 2
    assert "invalid choice" in result.stderr
