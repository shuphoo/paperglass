"""The local server behind the Paperglass window. Standard library only; listens on 127.0.0.1."""

from __future__ import annotations

import hmac
import importlib
import json
import os
import subprocess
import sys
import re
import secrets
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__, config, fetch, llm, narrator, voice
from .llm import LLMError

MAX_BODY = 8 * 1024 * 1024
DOC_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _page() -> str:
    return resources.files("paperglass").joinpath("static/index.html").read_text(encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    server_version = "Paperglass/" + __version__
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep the terminal quiet
        pass

    # ---- plumbing ----
    def _send(self, status: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status: int = 200) -> None:
        self._send(status, json.dumps(obj).encode("utf-8"))

    def _fail(self, err: LLMError) -> None:
        self._json({"code": err.code, "message": err.message}, err.status)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            raise LLMError("local", "Request is empty or too large.", 413)
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except ValueError:
            raise LLMError("local", "Request is not JSON.", 400)
        if not isinstance(data, dict):
            raise LLMError("local", "Request is not an object.", 400)
        return data

    def _remote(self) -> bool:
        """True for a request from another device (possible only in phone mode)."""
        return self.client_address[0] not in self.server.local_addrs

    # What another device may never do, even with the phone link: change keys, install software, write files on this computer.
    LOCAL_ONLY = ("/api/config", "/api/install-claude", "/api/share")

    def _guard(self, path: str) -> bool:
        """Only this machine's own window may talk to the server; in phone mode, also a device that has the phone link."""
        if self.headers.get("Host", "") not in self.server.hosts:
            self._send(403, b"Forbidden", "text/plain")
            return False
        if self._remote():
            key = parse_qs(urlsplit(self.path).query).get("k", [""])[0]
            if not self.server.phone_key or path in self.LOCAL_ONLY:
                self._send(403, b"Forbidden", "text/plain")
                return False
            if not path.startswith("/api/") and not hmac.compare_digest(key, self.server.phone_key):
                self._send(403, "Open Paperglass with the link or QR code shown on the computer.".encode("utf-8"), "text/plain; charset=utf-8")
                return False
        if path.startswith("/api/"):
            token = self.headers.get("X-PG-Token", "")
            if not hmac.compare_digest(token, self.server.token):
                self._send(403, b"Forbidden", "text/plain")
                return False
        return True

    def _route(self, method: str) -> None:
        path = urlsplit(self.path).path
        if not self._guard(path):
            return
        try:
            if method == "GET" and path in ("/", "/index.html"):
                html = _page().replace("__PG_TOKEN__", self.server.token)
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
            elif path == "/api/ping" and method == "GET":
                self.server.last_seen = time.time()
                self._json({"ok": True})
            elif path == "/api/state" and method == "GET":
                cfg = config.load()
                state = {"version": __version__, "provider": cfg["provider"], "model": cfg["model"],
                         "has_llm": config.has_llm(cfg), "has_voice": True, "remote": self._remote()}
                if self.server.phone_url and not self._remote():
                    state["phone_url"] = self.server.phone_url  # shown as a QR code in the computer's own window
                self._json(state)
            elif path == "/api/config" and method == "GET":
                self._json(config.public(config.load()))
            elif path == "/api/config" and method == "POST":
                config.save(self._body())
                self._json(config.public(config.load()))
            elif path == "/api/install-claude" and method == "POST":
                self._install_claude()
            elif path == "/api/sample" and method == "POST":
                self._sample(self._body())
            elif path == "/api/voices" and method == "GET":
                cfg = config.load()
                narrator.warm()
                # A voice the user set up themselves comes first; the built-in narrator is always there.
                self._json((voice.voices(cfg)[:6] if config.has_voice(cfg) else []) + narrator.voices())
            elif path == "/api/voice-check" and method == "GET":
                cfg = config.load()
                self._json({"message": voice.check(cfg) if config.has_voice(cfg) else ""})
            elif path == "/api/narrator" and method in ("GET", "POST"):
                self._json(narrator.prepare() if method == "POST" else narrator.status())
            elif path == "/api/tts" and method == "POST":
                body = self._body()
                cfg = config.load()
                if narrator.is_narrator(str(body.get("voice", ""))):
                    self._send(200, narrator.speak(str(body.get("text", "")), str(body["voice"])), "audio/wav")
                elif not config.has_voice(cfg):
                    raise LLMError("local", "No voice key is set. Add one in Settings.", 400)
                else:
                    self._send(200, voice.speak(cfg, str(body.get("text", "")), str(body.get("voice", ""))), "audio/mpeg")
            elif path == "/api/fetch-paper" and method == "POST":
                got = fetch.fetch(str(self._body().get("url", "")))
                if got["kind"] == "pdf":
                    self._send(200, got["data"], "application/pdf")
                else:
                    self._json(got)
            elif path == "/api/share" and method == "POST":
                self._share(self._body())
            elif path.startswith("/api/store/"):
                self._store(method, path[len("/api/store/"):])
            else:
                self._send(404, b"Not found", "text/plain")
        except LLMError as err:
            self._fail(err)
        except ConnectionError:
            pass  # the window went away mid-answer
        except Exception as err:  # never take the server down for one bad request
            self._fail(LLMError("local", f"Paperglass hit an internal error: {type(err).__name__}: {err}", 500))

    def _install_claude(self) -> None:
        """Add Anthropic's library with pip, so choosing Claude needs no terminal."""
        if not config.claude_sdk_installed():
            try:
                done = subprocess.run([sys.executable, "-m", "pip", "install", "anthropic"],
                                      capture_output=True, text=True, timeout=900)
            except (OSError, subprocess.TimeoutExpired) as err:
                raise LLMError("local", f"pip could not be run ({err}).", 500)
            importlib.invalidate_caches()
            if done.returncode != 0 or not config.claude_sdk_installed():
                tail = (done.stderr or done.stdout or "").strip().splitlines()[-3:]
                raise LLMError("local", "The install failed: " + " ".join(tail)[:400], 500)
        self._json({"ok": True})

    def _sample(self, body: dict) -> None:
        cfg = config.load()
        tier = body.get("tier") if body.get("tier") in ("quick", "default", "complex") else "default"
        text = llm.complete(cfg, llm.normalise(body.get("input")), tier)
        if not body.get("json"):
            self._json({"text": text})
            return
        try:
            value = llm.extract_json(text)
        except ValueError:
            self._json({"code": "invalid_json", "message": "The model's answer was not valid JSON.", "text": text[:2000]}, 502)
            return
        self._json({"text": text, "value": value})

    def _store(self, method: str, doc_id: str) -> None:
        if not DOC_ID.match(doc_id):
            raise LLMError("local", "Bad document name.", 400)
        folder = config.home() / "courses"
        folder.mkdir(exist_ok=True)
        path = folder / (doc_id + ".json")
        if method == "GET":
            if not path.exists():
                self._json({"exists": False})
            else:
                self._json({"exists": True, "data": json.loads(path.read_text(encoding="utf-8"))})
        elif method == "PUT":
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._body()), encoding="utf-8")
            tmp.replace(path)
            self._json({"ok": True})
        elif method == "DELETE":
            if path.exists():
                path.unlink()
            self._json({"ok": True})
        else:
            self._send(405, b"Method not allowed", "text/plain")

    def _share(self, body: dict) -> None:
        """Write a shared course file to the Downloads folder and show it in the file manager.

        The window cannot do this itself: browsers hold back downloaded HTML files until the user confirms them.
        """
        html = body.get("html")
        if not isinstance(html, str) or "<html" not in html[:400]:
            raise LLMError("local", "There is no course to save.", 400)
        stem = re.sub(r"[^A-Za-z0-9_-]+", "-", str(body.get("name", ""))).strip("-")[:80] or "course"
        fixed = os.environ.get("PAPERGLASS_SHARE_DIR")
        folder = Path(fixed) if fixed else Path.home() / "Downloads"
        if not folder.is_dir():
            folder = config.home() / "shared"
            folder.mkdir(parents=True, exist_ok=True)
        path = folder / (stem + ".paperglass.html")
        path.write_bytes(html.encode("utf-8"))
        if not fixed:
            try:
                if sys.platform == "win32":
                    subprocess.Popen(["explorer", "/select,", str(path)])
                elif sys.platform == "darwin":
                    subprocess.Popen(["open", "-R", str(path)])
            except OSError:
                pass  # showing the file is a convenience; the path is in the answer either way
        self._json({"ok": True, "name": path.name, "path": str(path)})

    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def do_PUT(self):
        self._route("PUT")

    def do_DELETE(self):
        self._route("DELETE")


class _Server(ThreadingHTTPServer):
    # On Windows, address reuse lets a second copy bind a port that is already in use,
    # and the two copies then steal each other's requests.
    allow_reuse_address = False


def lan_address() -> str:
    """This computer's address on the local network, or "" when it has none. Sends nothing."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))  # a UDP "connect" only picks the outgoing interface
        found = probe.getsockname()[0]
    except OSError:
        return ""
    finally:
        probe.close()
    return "" if found.startswith("127.") or found == "0.0.0.0" else found


def make_server(port: int = 8737, phone: bool = False, bind: str | None = None) -> ThreadingHTTPServer:
    """Bind to 127.0.0.1 on `port`, or on any free port if that one is taken.

    With `phone`, listen on the local network too, so a phone on the same Wi-Fi can open the app
    with a link that carries a secret key. `bind` overrides the listening address (used by the tests).
    """
    address = lan_address() if phone else ""
    listen = bind or ("0.0.0.0" if phone and address else "127.0.0.1")
    try:
        server = _Server((listen, port), Handler)
    except OSError:
        server = _Server((listen, 0), Handler)
    server.daemon_threads = True
    actual = server.server_address[1]
    server.last_seen = 0.0  # last heartbeat from an open window
    server.token = secrets.token_urlsafe(24)
    server.hosts = {f"127.0.0.1:{actual}", f"localhost:{actual}"}
    server.url = f"http://127.0.0.1:{actual}/"
    server.local_addrs = {"127.0.0.1", "::1"}
    server.phone_key = server.phone_url = ""
    if phone and address:
        server.phone_key = secrets.token_urlsafe(12)
        server.hosts.add(f"{address}:{actual}")
        server.phone_url = f"http://{address}:{actual}/?k={server.phone_key}"
    return server
