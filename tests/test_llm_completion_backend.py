from __future__ import annotations

import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest

from hea.llm import ChatMessage, GenerationRequest, JSONResponseContract, LlamaCppCompletionBackend, LlamaCppConfig, LLMProtocolError


class _Handler(BaseHTTPRequestHandler):
    payload = None
    response = {}
    status = 200

    def do_POST(self):
        type(self).payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        body = json.dumps(type(self).response).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return


class CompletionBackendTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        _Handler.payload = None
        _Handler.status = 200
        _Handler.response = {
            "content": json.dumps({"decision": {}, "action": {}}),
            "tokens_evaluated": 11,
            "tokens_predicted": 7,
            "model": "test-base",
        }

    def test_uses_raw_completion_protocol_not_chat_endpoint(self):
        backend = LlamaCppCompletionBackend(LlamaCppConfig(base_url=self.url))
        request = GenerationRequest((ChatMessage("system", "system rules"), ChatMessage("user", '{"state":1}')))
        result = asyncio.run(backend.generate(request))
        self.assertIn("HEA-C4-BASE-PROMPT-V1\nSYSTEM\nsystem rules", _Handler.payload["prompt"])
        self.assertTrue(_Handler.payload["prompt"].endswith("NEXT_DECISION_JSON:\n"))
        self.assertEqual(result.model, "test-base")
        self.assertEqual(result.usage.total_tokens, 18)
        self.assertNotIn("messages", _Handler.payload)
        self.assertEqual(_Handler.payload["n_predict"], 256)

    def test_validates_json_contract(self):
        _Handler.response = {"content": json.dumps({"ok": True})}
        backend = LlamaCppCompletionBackend(LlamaCppConfig(base_url=self.url))
        contract = JSONResponseContract(required_fields={"ok": "boolean"})
        result = asyncio.run(backend.generate(GenerationRequest((ChatMessage("system", "s"), ChatMessage("user", "u")), json_contract=contract)))
        self.assertEqual(json.loads(result.content), {"ok": True})

    def test_rejects_non_system_user_message_layout(self):
        backend = LlamaCppCompletionBackend(LlamaCppConfig(base_url=self.url))
        request = GenerationRequest((ChatMessage("user", "only user"),))
        with self.assertRaises(LLMProtocolError):
            asyncio.run(backend.generate(request))

    def test_rejects_malformed_completion_response(self):
        _Handler.response = {"unexpected": "value"}
        backend = LlamaCppCompletionBackend(LlamaCppConfig(base_url=self.url))
        request = GenerationRequest((ChatMessage("system", "s"), ChatMessage("user", "u")))
        with self.assertRaises(LLMProtocolError):
            asyncio.run(backend.generate(request))


if __name__ == "__main__":
    unittest.main()
