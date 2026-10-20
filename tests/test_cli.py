"""Command-line defaults."""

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
        [sys.executable, "-m", "menu2ics", "--menus", str(tmp_path / "menus"),
         "--out", str(tmp_path / "ics"), "--host", "127.0.0.1"],
        stderr=subprocess.PIPE, text=True,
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
