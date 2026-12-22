"""Server tests. No network and no API keys: the model provider is replaced by a fake."""

import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

_home = tempfile.TemporaryDirectory()
os.environ["PAPERGLASS_HOME"] = _home.name
_shared = tempfile.TemporaryDirectory()
os.environ["PAPERGLASS_SHARE_DIR"] = _shared.name
for _name in ("PAPERGLASS_PROVIDER", "PAPERGLASS_MODEL", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ELEVENLABS_API_KEY"):
    os.environ.pop(_name, None)

from paperglass import config, llm  # noqa: E402
from paperglass.server import make_server  # noqa: E402


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.answer = "{}"
        cls._real = llm.complete
        llm.complete = lambda cfg, messages, tier="default": cls.answer

    @classmethod
    def tearDownClass(cls):
        llm.complete = cls._real
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None, token=True, host=None):
        headers = {}
        if token:
            headers["X-PG-Token"] = self.server.token
        if host:
            headers["Host"] = host
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.server.url.rstrip("/") + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_page_carries_the_token(self):
        status, body = self.call("GET", "/", token=False)
        self.assertEqual(status, 200)
        self.assertIn(self.server.token.encode(), body)
        self.assertNotIn(b"__PG_TOKEN__", body)

    def test_narrator_is_listed_and_not_set_up_in_a_fresh_home(self):
        status, body = self.call("GET", "/api/voices")
        self.assertEqual(status, 200)
        voices = json.loads(body)
        self.assertTrue(voices and all(v["id"].startswith("pg") and v["id"].isalnum() for v in voices))
        self.assertNotEqual(json.loads(self.call("GET", "/api/narrator")[1])["state"], "ready")  # GET never starts a download
        status, body = self.call("POST", "/api/tts", {"text": "Hello.", "voice": voices[0]["id"]})
        self.assertEqual(status, 409)

    def test_api_needs_the_token(self):
        self.assertEqual(self.call("GET", "/api/state", token=False)[0], 403)

    def test_foreign_host_header_is_refused(self):
        self.assertEqual(self.call("GET", "/", host="evil.example")[0], 403)

    def test_state_without_a_model(self):
        (config.home() / "config.json").unlink(missing_ok=True)
        status, body = self.call("GET", "/api/state")
        self.assertEqual(status, 200)
        self.assertFalse(json.loads(body)["has_llm"])

    def test_store_round_trip(self):
        self.assertFalse(json.loads(self.call("GET", "/api/store/c_1")[1])["exists"])
        self.assertEqual(self.call("PUT", "/api/store/c_1", {"title": "T", "n": [1, 2]})[0], 200)
        self.assertEqual(json.loads(self.call("GET", "/api/store/c_1")[1]), {"exists": True, "data": {"title": "T", "n": [1, 2]}})
        self.assertEqual(self.call("DELETE", "/api/store/c_1")[0], 200)
        self.assertFalse(json.loads(self.call("GET", "/api/store/c_1")[1])["exists"])

    def test_share_writes_one_file_and_cleans_the_name(self):
        page = "<!doctype html><html><body>café</body></html>"
        status, body = self.call("POST", "/api/share", {"name": "../../My course: v2/x", "html": page})
        self.assertEqual(status, 200)
        answer = json.loads(body)
        self.assertEqual(answer["name"], "My-course-v2-x.paperglass.html")
        self.assertTrue(os.path.samefile(os.path.dirname(answer["path"]), _shared.name))
        with open(answer["path"], encoding="utf-8") as f:
            self.assertEqual(f.read(), page)
        self.assertEqual(os.listdir(_shared.name), ["My-course-v2-x.paperglass.html"])

    def test_share_refuses_something_that_is_not_a_page(self):
        self.assertEqual(self.call("POST", "/api/share", {"name": "x", "html": "hello"})[0], 400)

    def test_fetch_paper_refuses_this_computer(self):
        status, body = self.call("POST", "/api/fetch-paper", {"url": self.server.url})
        self.assertEqual(status, 400)
        self.assertIn("public", json.loads(body)["message"])

    def test_store_rejects_path_tricks(self):
        self.assertEqual(self.call("GET", "/api/store/..%2Fconfig")[0], 400)

    def test_sample_text_and_json(self):
        type(self).answer = 'Here you go:\n```json\n{"latex": "\\pi_\\theta", "n": 3}\n```'
        status, body = self.call("POST", "/api/sample", {"input": "hi", "json": True})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["value"], {"latex": "\\pi_\\theta", "n": 3})
        status, body = self.call("POST", "/api/sample", {"input": [{"role": "user", "content": "hi"}]})
        self.assertIn("Here you go", json.loads(body)["text"])

    def test_sample_reports_bad_json(self):
        type(self).answer = "sorry, no json today"
        status, body = self.call("POST", "/api/sample", {"input": "hi", "json": True})
        self.assertEqual(status, 502)
        self.assertEqual(json.loads(body)["code"], "invalid_json")

    def test_secrets_never_come_back(self):
        status, body = self.call("POST", "/api/config", {"provider": "openai", "api_key": "sk-secret-123", "model": "m", "base_url": "http://localhost:1/v1"})
        self.assertEqual(status, 200)
        self.assertNotIn(b"sk-secret-123", body)
        self.assertTrue(json.loads(body)["has_key"])
        self.assertNotIn(b"sk-secret-123", self.call("GET", "/api/config")[1])
        # an empty key keeps the stored one
        self.call("POST", "/api/config", {"api_key": "", "model": "m2"})
        self.assertEqual(config.stored()["api_key"], "sk-secret-123")
        self.assertTrue(json.loads(self.call("GET", "/api/state")[1])["has_llm"])


class JsonTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(llm.extract_json('[1, {"a": 2}]'), [1, {"a": 2}])

    def test_prose_around(self):
        self.assertEqual(llm.extract_json('Sure! {"a": 1} Hope that helps.'), {"a": 1})

    def test_latex_backslashes(self):
        self.assertEqual(llm.extract_json('{"x": "\\frac{a}{b} and \\alpha"}'), {"x": "\\frac{a}{b} and \\alpha"})

    def test_nothing(self):
        with self.assertRaises(ValueError):
            llm.extract_json("no json")


if __name__ == "__main__":
    unittest.main()


class PhoneModeTest(unittest.TestCase):
    """Phone mode, with this computer's own requests treated as coming from another device."""

    @classmethod
    def setUpClass(cls):
        cls.server = make_server(0, phone=True, bind="127.0.0.1")
        if not cls.server.phone_key:  # no network on this machine: give the server a link by hand
            cls.server.phone_key = "testkey"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def call(self, method, path, body=None, token=True):
        headers = {"X-PG-Token": self.server.token} if token else {}
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.server.url.rstrip("/") + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_this_computer_sees_the_phone_link_and_keeps_full_access(self):
        self.server.local_addrs = {"127.0.0.1", "::1"}
        state = json.loads(self.call("GET", "/api/state")[1])
        self.assertFalse(state["remote"])
        if self.server.phone_url:
            self.assertIn("?k=" + self.server.phone_key, state["phone_url"])
        self.assertEqual(self.call("GET", "/", token=False)[0], 200)
        self.assertEqual(self.call("GET", "/api/config")[0], 200)

    def test_another_device_needs_the_key_and_cannot_touch_the_computer(self):
        self.server.local_addrs = set()
        try:
            self.assertEqual(self.call("GET", "/", token=False)[0], 403)
            self.assertEqual(self.call("GET", "/?k=wrong", token=False)[0], 403)
            status, page = self.call("GET", "/?k=" + self.server.phone_key, token=False)
            self.assertEqual(status, 200)
            self.assertIn(self.server.token.encode(), page)
            state = json.loads(self.call("GET", "/api/state")[1])
            self.assertTrue(state["remote"])
            self.assertNotIn("phone_url", state)
            self.assertEqual(self.call("GET", "/api/state", token=False)[0], 403)
            self.assertEqual(self.call("GET", "/api/config")[0], 403)
            self.assertEqual(self.call("POST", "/api/config", {"api_key": "x"})[0], 403)
            self.assertEqual(self.call("POST", "/api/share", {"name": "x", "html": "<html>"})[0], 403)
            self.assertEqual(self.call("POST", "/api/install-claude", {})[0], 403)
            self.assertEqual(self.call("PUT", "/api/store/c_phone", {"title": "T"})[0], 200)
        finally:
            self.server.local_addrs = {"127.0.0.1", "::1"}

    def test_without_phone_mode_another_device_gets_nothing(self):
        plain = make_server(0)
        threading.Thread(target=plain.serve_forever, daemon=True).start()
        plain.local_addrs = set()
        try:
            req = urllib.request.Request(plain.url + "?k=anything")
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(req, timeout=10)
            self.assertEqual(caught.exception.code, 403)
        finally:
            plain.shutdown()
            plain.server_close()
