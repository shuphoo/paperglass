"""`paperglass` command: start the local server and open it in a small app window."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from . import __version__, config
from .server import make_server


QUIET_SECONDS = 150


def _browsers() -> list[str]:
    """Chromium-family browsers that can open a chromeless app window."""
    found: list[str] = []
    if sys.platform == "win32":
        roots = [os.environ.get(k, "") for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        for root in filter(None, roots):
            for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe",
                        r"BraveSoftware\Brave-Browser\Application\brave.exe"):
                found.append(str(Path(root) / rel))
    elif sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium"):
            found.append(f"/Applications/{app}.app/Contents/MacOS/{app}")
    else:
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
            path = shutil.which(name)
            if path:
                found.append(path)
    return [p for p in found if Path(p).exists()]


def open_window(url: str, width: int, height: int):
    """Open `url` in its own window with no tabs or address bar. Returns the process, or None."""
    for exe in _browsers():
        profile = config.home() / "window"
        args = [exe, f"--app={url}", f"--window-size={width},{height}", f"--user-data-dir={profile}",
                "--no-first-run", "--no-default-browser-check"]
        try:
            return subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            continue
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="paperglass", description="Turn a research paper into an interactive, narrated course.")
    parser.add_argument("--port", type=int, default=8737, help="local port (default 8737; a free one is used if it is taken)")
    parser.add_argument("--size", default="1180x800", help="window size as WIDTHxHEIGHT (default 1180x800)")
    parser.add_argument("--browser", action="store_true", help="open in a normal browser tab instead of an app window")
    parser.add_argument("--no-open", action="store_true", help="only start the server and print its address")
    parser.add_argument("--phone", action="store_true", help="also let a phone on the same Wi-Fi open the app, with a link shown as a QR code")
    parser.add_argument("--version", action="version", version="paperglass " + __version__)
    args = parser.parse_args(argv)
    try:
        width, height = (max(480, int(x)) for x in args.size.lower().split("x"))
    except ValueError:
        parser.error("--size must look like 1180x800")

    server = make_server(args.port, phone=args.phone)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Paperglass {__version__} is running at {server.url}")
    print(f"Courses and settings live in {config.home()}")
    if args.phone and server.phone_url:
        print(f"On your phone (same Wi-Fi), open: {server.phone_url}")
        print("The window's Phone button shows this link as a QR code. Anyone who has the link can use the app until you quit.")
    elif args.phone:
        print("Phone mode needs a Wi-Fi or network connection, and this computer has none. Running for this computer only.")

    window = None
    if not args.no_open:
        if not args.browser:
            window = open_window(server.url, width, height)
        if window is None:
            webbrowser.open(server.url)
    try:
        if window is None:
            print("Press Ctrl+C to stop.")
            while True:
                time.sleep(3600)
        # The open window sends a heartbeat. Browsers slow timers in hidden windows to about
        # one a minute, so wait well past that before deciding the window is gone.
        print("Close the window to quit.")
        while True:
            time.sleep(5)
            seen = server.last_seen
            if seen and time.time() - seen > QUIET_SECONDS:
                print("Window closed. Bye.")
                return 0
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.shutdown()
    return 0
