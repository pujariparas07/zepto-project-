"""Automated UI rendering verification across all 8 Streamlit pages + HTTP health probe."""
from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from streamlit.testing.v1 import AppTest

DASHBOARD_DIR = Path(__file__).resolve().parent.parent
APP_PATH = DASHBOARD_DIR / "app.py"
STREAMLIT_EXE = DASHBOARD_DIR.parent / ".venv" / "Scripts" / "streamlit.exe"


def main() -> None:
    print(f"Testing Streamlit UI rendering for: {APP_PATH}")
    at = AppTest.from_file(str(APP_PATH), default_timeout=90)
    at.run()
    assert len(at.exception) == 0, f"Initial render failed: {at.exception}"

    pages = list(at.sidebar.radio[0].options)
    print(f"Discovered {len(pages)} pages:")
    for p in pages:
        at.sidebar.radio[0].set_value(p).run()
        if len(at.exception) > 0:
            print(f"  [FAIL] {p}: {at.exception}")
            sys.exit(1)
        print(f"  [PASS] {p} (0 exceptions)")

    # Start live server, probe health endpoint, and cleanly stop in the same process
    proc = subprocess.Popen(
        [
            str(STREAMLIT_EXE),
            "run",
            str(APP_PATH),
            "--server.port",
            "8511",
            "--server.headless",
            "true",
            "--server.address",
            "127.0.0.1",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        health = ""
        for _ in range(20):
            time.sleep(1.0)
            try:
                health = urllib.request.urlopen("http://127.0.0.1:8511/_stcore/health", timeout=5).read().decode().strip()
                if health == "ok":
                    break
            except Exception:
                continue
        print(f"Live HTTP Server Health Probe (127.0.0.1:8511/_stcore/health): {health!r}")
        assert health == "ok", f"Unexpected health response: {health!r}"
    finally:
        proc.terminate()
        proc.wait(timeout=10)

    print("ALL 8 STREAMLIT PAGES + LIVE HTTP SERVER VERIFIED!")


if __name__ == "__main__":
    main()
