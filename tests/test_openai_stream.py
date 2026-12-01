"""The OpenAI-compatible route against a fake local server: streamed, one-piece, and failing answers."""

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from paperglass.llm import LLMError
from paperglass.providers import openai_compat


class Fake(BaseHTTPRequestHandler):
    mode = "stream"
    seen = None

    def log_message(self, *args):
        pass

    def do_POST(self):
        Fake.seen = json.loads(self.rfile.read(int(self.headers["Content-Length"])).decode("utf-8"))
        if Fake.mode == "plain":
            body = json.dumps({"choices": [{"message": {"content": "one piece"}}]}).encode("utf-8")
            ctype = "application/json"
        else:
            events = [": keep-alive", 'data: {"choices":[{"delta":{"role":"assistant"}}]}']
            events += ['data: ' + json.dumps({"choices": [{"delta": {"content": p}}]}) for p in ("Hel", "lo ", "wörld")]
            if Fake.mode == "blocks":
                events.append('data: ' + json.dumps({"choices": [{"delta": {"content": [{"type": "text", "text": "!"}]}}]}))
            if Fake.mode == "error":
                events.append('data: {"error":{"message":"upstream gave up"}}')
            events += ['data: {"choices":[]}', "data: [DONE]"]
            body = ("\n\n".join(events) + "\n\n").encode("utf-8")
            ctype = "text/event-stream; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class StreamTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.cfg = {"model": "m", "api_key": "", "base_url": "http://127.0.0.1:%d/v1" % cls.server.server_address[1]}

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def ask(self, mode):
        Fake.mode = mode
        return openai_compat.complete(self.cfg, [{"role": "user", "content": "hi"}])

    def test_streamed_pieces_are_joined(self):
        self.assertEqual(self.ask("stream"), "Hello wörld")
        self.assertIs(Fake.seen.get("stream"), True)

    def test_block_content_is_joined(self):
        self.assertEqual(self.ask("blocks"), "Hello wörld!")

    def test_one_piece_answer_still_works(self):
        self.assertEqual(self.ask("plain"), "one piece")

    def test_error_inside_the_stream_is_reported(self):
        with self.assertRaises(LLMError) as caught:
            self.ask("error")
        self.assertIn("upstream gave up", caught.exception.message)


if __name__ == "__main__":
    unittest.main()
