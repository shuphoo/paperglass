"""Get a paper from a web address: an arXiv or OpenReview link, a bare arXiv number, or a direct link to a PDF.

The window cannot do this itself, because browsers do not let a page read files from other websites.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.request
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .llm import LLMError

MAX_BYTES = 40 * 1024 * 1024
ARXIV_ID = r"(\d{4}\.\d{4,5}(?:v\d+)?|[a-z-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)"


def resolve(text: str) -> tuple[str, str]:
    """Turn what the user typed into (address of the paper itself, a short name for it)."""
    text = str(text or "").strip()
    if not text or len(text) > 2000 or re.search(r"\s", text):
        raise LLMError("local", "Paste one link, for example https://arxiv.org/abs/1707.06347", 400)
    bare = re.fullmatch(r"(?:arxiv:)?" + ARXIV_ID, text, re.I)
    if bare:
        return "https://arxiv.org/pdf/" + bare.group(1), "arXiv " + bare.group(1)
    if not re.match(r"^https?://", text, re.I):
        text = "https://" + text
    parts = urlsplit(text)
    host = (parts.hostname or "").lower()
    if parts.scheme.lower() not in ("http", "https") or "." not in host:
        raise LLMError("local", "That does not look like a web address.", 400)
    if host.startswith("www."):
        host = host[4:]
    path = parts.path
    if host in ("arxiv.org", "export.arxiv.org", "alphaxiv.org", "huggingface.co", "ar5iv.org", "ar5iv.labs.arxiv.org"):
        found = re.search(r"/(?:abs|pdf|html|papers)/" + ARXIV_ID, path)
        if found:
            return "https://arxiv.org/pdf/" + found.group(1), "arXiv " + found.group(1)
    if host == "openreview.net" and path.rstrip("/") in ("/forum", "/pdf"):
        paper = parse_qs(parts.query).get("id", [""])[0]
        if re.fullmatch(r"[A-Za-z0-9_-]{4,40}", paper):
            return "https://openreview.net/pdf?id=" + paper, "OpenReview " + paper
    name = path.rstrip("/").rsplit("/", 1)[-1] or host
    return text, re.sub(r"[^A-Za-z0-9._ -]+", "-", name)[:80] or host


def _public(host: str) -> bool:
    """True when the name leads only to addresses on the public internet (not this computer or its local network)."""
    try:
        found = socket.getaddrinfo(host, None)
    except OSError:
        # Behind a company proxy this computer often cannot look names up itself; the proxy does it.
        if urllib.request.getproxies() and not urllib.request.proxy_bypass(host):
            return True
        raise LLMError("local", "That website could not be found. Check the link and your internet connection.", 502)
    for item in found:
        address = ipaddress.ip_address(item[4][0].split("%")[0])
        if not address.is_global:
            return False
    return bool(found)


def _check(url: str, allow_private: bool) -> None:
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        raise LLMError("local", "That does not look like a web address.", 400)
    if not allow_private and not _public(parts.hostname):
        raise LLMError("local", "Only links to public websites can be opened.", 400)


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "header", "footer", "svg", "form", "button"}
    BREAK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "section", "article", "figcaption", "blockquote", "pre", "table"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1
        elif tag in self.BREAK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.depth:
            self.out.append(data)


def page_text(html: str) -> str:
    reader = _Text()
    reader.feed(html)
    text = "".join(reader.out)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    return re.sub(r"\n\s*\n\s*", "\n\n", text).strip()


def fetch(text: str, allow_private: bool = False) -> dict:
    """Returns {"kind": "pdf", "data": bytes, "name": str} or {"kind": "text", "text": str, "name": str}."""
    url, name = resolve(text)
    _check(url, allow_private)

    class Redirects(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            _check(newurl, allow_private)  # a public page must not forward us to a private address
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(Redirects())
    request = urllib.request.Request(url, headers={
        "User-Agent": "paperglass/" + __version__, "Accept": "application/pdf,text/html;q=0.8,*/*;q=0.5"})
    try:
        with opener.open(request, timeout=60) as response:
            ctype = (response.headers.get("Content-Type") or "").lower()
            data = response.read(MAX_BYTES + 1)
    except LLMError:
        raise
    except urllib.error.HTTPError as err:
        hint = " The paper may not exist under that number." if err.code == 404 else " The website refused the request." if err.code in (401, 403, 429) else ""
        raise LLMError("local", f"The website answered with error {err.code}.{hint}", 502)
    except (urllib.error.URLError, OSError, ValueError):
        raise LLMError("local", "The paper could not be downloaded. Check the link and your internet connection. "
                                "On a company network, downloads may be blocked: save the PDF yourself and drop it here.", 502)
    if len(data) > MAX_BYTES:
        raise LLMError("local", "That file is larger than 40 MB.", 413)
    if data[:1024].lstrip().startswith(b"%PDF"):
        return {"kind": "pdf", "data": data, "name": name if name.lower().endswith(".pdf") else name + ".pdf"}
    if "html" in ctype or "text/plain" in ctype or data[:200].lstrip()[:1] == b"<":
        raw = data.decode("utf-8", "replace")
        body = raw if "text/plain" in ctype else page_text(raw)
        if len(body) < 1500:
            raise LLMError("local", "That link leads to a web page with very little text, not to a paper. Use the link to the PDF itself.", 422)
        return {"kind": "text", "text": body, "name": name}
    raise LLMError("local", "That link does not lead to a PDF or a readable page.", 422)
