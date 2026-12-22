"""Getting a paper from a link: how links are understood, and downloads against a fake local website."""

import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from paperglass import fetch
from paperglass.llm import LLMError

PDF = b"%PDF-1.5\n" + b"x" * 3000
PAGE = "<html><head><style>p{color:red}</style><script>var hidden=1;</script></head><body><nav>Menu</nav><h1>A Title</h1>" \
       + "".join("<p>Sentence number %d of the paper &amp; more.</p>" % i for i in range(120)) + "</body></html>"


class Site(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/moved":
            self.send_response(302)
            self.send_header("Location", "/paper.pdf")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body, ctype = (PDF, "application/pdf") if self.path == "/paper.pdf" else \
                      (PAGE.encode(), "text/html; charset=utf-8") if self.path == "/page" else \
                      (b"<html><body>Sign in</body></html>", "text/html") if self.path == "/short" else (b"\x00\x01\x02", "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class ResolveTest(unittest.TestCase):
    def test_arxiv_forms_all_lead_to_the_pdf(self):
        want = "https://arxiv.org/pdf/1707.06347"
        for typed in ("1707.06347", "arXiv:1707.06347", "https://arxiv.org/abs/1707.06347", "arxiv.org/abs/1707.06347",
                      "https://arxiv.org/pdf/1707.06347", "https://www.alphaxiv.org/abs/1707.06347", "https://huggingface.co/papers/1707.06347",
                      "https://arxiv.org/html/1707.06347"):
            self.assertEqual(fetch.resolve(typed)[0], want, typed)
        self.assertEqual(fetch.resolve("https://arxiv.org/abs/1707.06347v2")[0], want + "v2")
        self.assertEqual(fetch.resolve("https://arxiv.org/pdf/1707.06347v2.pdf")[0], want + "v2")
        self.assertEqual(fetch.resolve("https://arxiv.org/abs/hep-th/9901001")[0], "https://arxiv.org/pdf/hep-th/9901001")

    def test_openreview_forum_leads_to_the_pdf(self):
        self.assertEqual(fetch.resolve("https://openreview.net/forum?id=abc123XYZ")[0], "https://openreview.net/pdf?id=abc123XYZ")

    def test_other_links_are_kept(self):
        self.assertEqual(fetch.resolve("https://example.org/papers/thing.pdf"), ("https://example.org/papers/thing.pdf", "thing.pdf"))

    def test_nonsense_is_refused(self):
        for typed in ("", "two words", "ftp://example.org/x.pdf", "file:///C:/secret.txt", "localhost"):
            with self.assertRaises(LLMError, msg=typed):
                fetch.fetch(typed)


class FetchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.site = ThreadingHTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=cls.site.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.site.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.site.shutdown()
        cls.site.server_close()

    def test_this_computer_and_local_network_are_refused(self):
        for url in (self.base + "/paper.pdf", "http://192.168.1.1/x.pdf", "http://169.254.169.254/latest"):
            with self.assertRaises(LLMError) as caught:
                fetch.fetch(url)
            self.assertIn("public", caught.exception.message)

    def test_pdf(self):
        got = fetch.fetch(self.base + "/paper.pdf", allow_private=True)
        self.assertEqual((got["kind"], got["data"], got["name"]), ("pdf", PDF, "paper.pdf"))

    def test_redirect_is_followed(self):
        self.assertEqual(fetch.fetch(self.base + "/moved", allow_private=True)["kind"], "pdf")

    def test_web_page_becomes_text_without_scripts_or_menus(self):
        got = fetch.fetch(self.base + "/page", allow_private=True)
        self.assertEqual(got["kind"], "text")
        self.assertIn("Sentence number 7 of the paper & more.", got["text"])
        for hidden in ("var hidden", "color:red", "Menu"):
            self.assertNotIn(hidden, got["text"])

    def test_short_page_and_unknown_file_are_refused(self):
        for path in ("/short", "/blob"):
            with self.assertRaises(LLMError):
                fetch.fetch(self.base + path, allow_private=True)


if __name__ == "__main__":
    unittest.main()
