"""Tests for the isolated local LLM integration."""

from __future__ import annotations
import asyncio
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import unittest

from hea.llm import (
    ChatMessage, GenerationRequest, GenerationResult, JSONResponseContract,
    LlamaCppBackend, LlamaCppConfig, LLMConfigurationError, LLMProtocolError,
    LLMService, LLMUnavailableError, MockLLMBackend,
)


class _Handler(BaseHTTPRequestHandler):
    response_status = 200
    response_body = {"status": "ok"}
    received_payload = None
    received_auth = None
    redirect_followed = False

    def do_GET(self):
        if self.path == "/health" and type(self).response_status == 302:
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_port}/redirected")
            self.end_headers()
            return
        if self.path == "/redirected":
            type(self).redirect_followed = True
        body = json.dumps(self.response_body).encode()
        self.send_response(self.response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", "0")))
        type(self).received_payload = json.loads(raw)
        type(self).received_auth = self.headers.get("Authorization")
        body = json.dumps(type(self).response_body).encode()
        self.send_response(type(self).response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        return


class LLMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        _Handler.response_status = 200
        _Handler.response_body = {"status": "ok"}
        _Handler.received_payload = None
        _Handler.received_auth = None
        _Handler.redirect_followed = False

    def test_chat_message_rejects_tool_role(self):
        with self.assertRaises(ValueError):
            ChatMessage("tool", "do something")

    def test_chat_message_rejects_empty_content(self):
        with self.assertRaises(ValueError):
            ChatMessage("user", " ")

    def test_request_rejects_bad_token_limit(self):
        with self.assertRaises(ValueError):
            GenerationRequest((ChatMessage("user", "hi"),), max_tokens=0)

    def test_request_rejects_bad_temperature(self):
        with self.assertRaises(ValueError):
            GenerationRequest((ChatMessage("user", "hi"),), temperature=2.1)

    def test_request_requires_tuple(self):
        with self.assertRaises(ValueError):
            GenerationRequest([ChatMessage("user", "hi")])

    def test_json_contract_accepts_well_typed_object(self):
        contract = JSONResponseContract(required_fields={"ok": "boolean", "count": "integer"})
        self.assertEqual(contract.validate_text('{"ok":true,"count":3}'), {"ok": True, "count": 3})

    def test_json_contract_rejects_boolean_as_integer(self):
        contract = JSONResponseContract(required_fields={"count": "integer"})
        with self.assertRaises(LLMProtocolError):
            contract.validate_text('{"count":true}')

    def test_json_contract_rejects_extra_fields(self):
        contract = JSONResponseContract(required_fields={"ok": "boolean"})
        with self.assertRaises(LLMProtocolError):
            contract.validate_text('{"ok":true,"extra":1}')

    def test_json_contract_requires_object(self):
        contract = JSONResponseContract()
        with self.assertRaises(LLMProtocolError):
            contract.validate_text('[1,2]')

    def test_json_contract_rejects_invalid_json(self):
        with self.assertRaises(LLMProtocolError):
            JSONResponseContract().validate_text('{bad')

    def test_json_contract_rejects_nonstandard_nan(self):
        contract = JSONResponseContract(required_fields={"value": "number"})
        with self.assertRaises(LLMProtocolError):
            contract.validate_text('{"value":NaN}')

    def test_json_contract_is_immutable(self):
        fields = {"ok": "boolean"}
        contract = JSONResponseContract(required_fields=fields)
        fields["extra"] = "string"
        self.assertEqual(set(contract.required_fields), {"ok"})
        with self.assertRaises(TypeError):
            contract.required_fields["extra"] = "string"

    def test_backend_rejects_remote_host(self):
        with self.assertRaises(LLMConfigurationError):
            LlamaCppConfig(base_url="http://example.com:9931")

    def test_backend_rejects_https_and_userinfo(self):
        with self.assertRaises(LLMConfigurationError):
            LlamaCppConfig(base_url="https://127.0.0.1:9931")
        with self.assertRaises(LLMConfigurationError):
            LlamaCppConfig(base_url="http://user:pass@127.0.0.1:9931")

    def test_backend_rejects_boolean_timeout(self):
        with self.assertRaises(LLMConfigurationError):
            LlamaCppConfig(timeout_seconds=True)

    def test_backend_health_ok(self):
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        self.assertTrue(asyncio.run(backend.health()))

    def test_backend_health_not_ready(self):
        _Handler.response_status = 503
        _Handler.response_body = {"error": "loading"}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        self.assertFalse(asyncio.run(backend.health()))

    def test_backend_health_server_error_is_not_silently_hidden(self):
        _Handler.response_status = 500
        _Handler.response_body = {"error": "server error"}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        with self.assertRaises(LLMUnavailableError):
            asyncio.run(backend.health())

    def test_backend_does_not_follow_redirects(self):
        _Handler.response_status = 302
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        with self.assertRaises(LLMUnavailableError):
            asyncio.run(backend.health())
        self.assertFalse(_Handler.redirect_followed)

    def test_backend_generate_parses_response(self):
        _Handler.response_body = {
            "model": "tiny-test", "choices": [{"message": {"content": "Hola"}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 4, "completion_tokens": 2, "total_tokens": 6},
        }
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        request = GenerationRequest((ChatMessage("user", "Saluda"),), model="tiny-test")
        result = asyncio.run(backend.generate(request))
        self.assertEqual(result.content, "Hola")
        self.assertEqual(result.usage.total_tokens, 6)
        self.assertEqual(result.model, "tiny-test")

    def test_backend_payload_has_no_tools_or_streaming(self):
        _Handler.response_body = {"choices": [{"message": {"content": "OK"}}]}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        request = GenerationRequest((ChatMessage("user", "test"),))
        asyncio.run(backend.generate(request))
        self.assertIs(_Handler.received_payload["stream"], False)
        self.assertNotIn("tools", _Handler.received_payload)
        self.assertNotIn("functions", _Handler.received_payload)

    def test_backend_sends_optional_bearer_key(self):
        _Handler.response_body = {"choices": [{"message": {"content": "OK"}}]}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url, api_key="test-secret"))
        asyncio.run(backend.generate(GenerationRequest((ChatMessage("user", "test"),))))
        self.assertEqual(_Handler.received_auth, "Bearer test-secret")
        self.assertNotIn("test-secret", repr(backend.config))

    def test_backend_rejects_malformed_response(self):
        _Handler.response_body = {"unexpected": True}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        with self.assertRaises(LLMProtocolError):
            asyncio.run(backend.generate(GenerationRequest((ChatMessage("user", "test"),))))

    def test_backend_rejects_non_string_content(self):
        _Handler.response_body = {"choices": [{"message": {"content": {"x": 1}}}]}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url))
        with self.assertRaises(LLMProtocolError):
            asyncio.run(backend.generate(GenerationRequest((ChatMessage("user", "test"),))))

    def test_backend_rejects_oversized_response(self):
        _Handler.response_body = {"choices": [{"message": {"content": "x" * 3000}}]}
        backend = LlamaCppBackend(LlamaCppConfig(base_url=self.base_url, max_response_bytes=1024))
        with self.assertRaises(LLMProtocolError):
            asyncio.run(backend.generate(GenerationRequest((ChatMessage("user", "test"),))))

    def test_service_uses_mock_backend(self):
        service = LLMService(MockLLMBackend(["ready"]))
        result = asyncio.run(service.generate(GenerationRequest((ChatMessage("user", "ping"),))))
        self.assertEqual(result.content, "ready")

    def test_service_validates_json_contract(self):
        contract = JSONResponseContract(required_fields={"ok": "boolean"})
        service = LLMService(MockLLMBackend(['{"ok":true}']))
        result = asyncio.run(service.generate(GenerationRequest((ChatMessage("user", "json"),), json_contract=contract)))
        self.assertEqual(result.content, '{"ok":true}')

    def test_service_rejects_oversized_output(self):
        service = LLMService(MockLLMBackend(["x" * 2048]), max_output_bytes=1024)
        with self.assertRaises(LLMProtocolError):
            asyncio.run(service.generate(GenerationRequest((ChatMessage("user", "test"),))))

    def test_service_rejects_bad_backend_result(self):
        class BadBackend:
            async def generate(self, request):
                return "not a GenerationResult"
        service = LLMService(BadBackend())
        with self.assertRaises(LLMProtocolError):
            asyncio.run(service.generate(GenerationRequest((ChatMessage("user", "test"),))))

    def test_service_rejects_boolean_timeout(self):
        with self.assertRaises(ValueError):
            LLMService(MockLLMBackend(), timeout_seconds=True)


if __name__ == "__main__":
    unittest.main()
