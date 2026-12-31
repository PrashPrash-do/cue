"""Launch Cue: python -m cue"""

from __future__ import annotations

import argparse
import os
import re
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn


def _load_env_file(path: Path) -> None:
    """Read a simple KEY=VALUE .env file without overriding real environment variables."""
    if not path.exists():
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def main() -> None:
    _load_env_file(Path(__file__).resolve().parent.parent / ".env")

    parser = argparse.ArgumentParser(description="Cue — a local voice-first computer-use agent")
    parser.add_argument("--host", default=os.environ.get("CUE_HOST", "127.0.0.1"), help="Address to listen on")
    parser.add_argument("--port", type=int, default=int(os.environ.get("CUE_PORT", "3000")), help="Port to use")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the web browser")
    args = parser.parse_args()

    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{display_host}:{args.port}"
    no_browser = args.no_browser or os.environ.get("CUE_NO_BROWSER") == "1"

    if not no_browser:
        def _open() -> None:
            time.sleep(1.0)
            try:
                webbrowser.open(url)
            except Exception:
                pass

        threading.Thread(target=_open, daemon=True).start()

    print("")
    print("  Cue is starting.")
    print(f"  Open {url} in Chrome, Edge, or Safari.")
    print("  Press Ctrl+C in this terminal to quit Cue.")
    print("")
    uvicorn.run("cue.server:app", host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
