"""Local llama.cpp adapter and deterministic mock backend.

The HTTP adapter intentionally accepts loopback endpoints only. It disables
ambient HTTP proxies and exposes no tool/function calling interface.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import socket
import time
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from .types import (
    GenerationRequest, GenerationResult, LLMConfigurationError, LLMProtocolError,
    LLMUnavailableError, TokenUsage,
)


@dataclass(frozen=True, slots=True)
class LlamaCppConfig:
    base_url: str = "http://127.0.0.1:9931"
    model: str = "local-model"
    timeout_seconds: float = 60.0
    max_response_bytes: int = 1_048_576
    api_key: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        _validate_loopback_url(self.base_url)
        if not isinstance(self.model, str) or not self.model.strip() or len(self.model) > 128:
            raise LLMConfigurationError("model must be a non-empty string of at most 128 characters")
        if isinstance(self.timeout_seconds, bool) or not isinstance(self.timeout_seconds, (int, float)) or not 0.1 <= self.timeout_seconds <= 600:
            raise LLMConfigurationError("timeout_seconds must be between 0.1 and 600")
        if isinstance(self.max_response_bytes, bool) or not isinstance(self.max_response_bytes, int) or not 1024 <= self.max_response_bytes <= 16_777_216:
            raise LLMConfigurationError("max_response_bytes must be between 1024 and 16777216")
        if self.api_key is not None and (not isinstance(self.api_key, str) or not self.api_key or len(self.api_key) > 4096):
            raise LLMConfigurationError("api_key must be a non-empty string when provided")


def _validate_loopback_url(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise LLMConfigurationError("base_url must be a non-empty URL")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise LLMConfigurationError("base_url has invalid host or port") from exc
    if parsed.scheme != "http" or parsed.username or parsed.password:
        raise LLMConfigurationError("Only plain HTTP loopback URLs without user information are allowed")
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise LLMConfigurationError("LLM backend must use localhost, 127.0.0.1 or ::1")
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise LLMConfigurationError("base_url must not contain a path, query or fragment")
    if port is not None and not 1 <= port <= 65535:
        raise LLMConfigurationError("base_url port is outside the valid range")
    if parsed.hostname == "localhost":
        try:
            addresses = socket.getaddrinfo("localhost", port or 80, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise LLMConfigurationError("Could not resolve localhost safely") from exc
        if not addresses or any(not address[4][0].startswith(("127.", "::1")) for address in addresses):
            raise LLMConfigurationError("localhost did not resolve exclusively to loopback addresses")
    normalized = urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))
    return normalized.rstrip("/")


class _NoRedirect(HTTPRedirectHandler):
    """Never follow redirects: loopback-only policy must survive redirects."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LlamaCppBackend:
    """Async client for a local llama.cpp server (non-streaming chat only)."""

    def __init__(self, config: LlamaCppConfig | None = None) -> None:
        self.config = config or LlamaCppConfig()
        # Prevent HTTP_PROXY/HTTPS_PROXY environment variables from routing local calls.
        self._opener = build_opener(ProxyHandler({}), _NoRedirect())

    def _request(self, path: str, *, data: bytes | None = None) -> tuple[int, bytes]:
        url = f"{self.config.base_url}{path}"
        headers = {"Accept": "application/json"}
        method = "GET" if data is None else "POST"
        if data is not None:
            headers["Content-Type"] = "application/json"
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with self._opener.open(request, timeout=float(self.config.timeout_seconds)) as response:
                body = response.read(self.config.max_response_bytes + 1)
                if len(body) > self.config.max_response_bytes:
                    raise LLMProtocolError("Local LLM response exceeds configured size limit")
                return response.status, body
        except HTTPError as exc:
            try:
                detail = exc.read(1024).decode("utf-8", errors="replace")
            except OSError:
                detail = ""
            raise LLMUnavailableError(f"llama.cpp returned HTTP {exc.code}: {detail[:300]}", status_code=exc.code) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise LLMUnavailableError(f"Could not reach local llama.cpp server: {exc.__class__.__name__}") from exc

    async def health(self) -> bool:
        try:
            status, body = await asyncio.to_thread(self._request, "/health")
        except LLMUnavailableError as exc:
            # llama.cpp intentionally reports 503 while it is loading weights.
            if exc.status_code == 503:
                return False
            raise
        if status != 200:
            return False
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise LLMProtocolError("llama.cpp health endpoint returned invalid JSON") from exc
        return isinstance(payload, dict) and payload.get("status") == "ok"

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        if not isinstance(request, GenerationRequest):
            raise TypeError("generate expects a GenerationRequest")
        model_name = request.model or self.config.model
        payload = {
            "model": model_name,
            "messages": [{"role": item.role, "content": item.content} for item in request.messages],
            "max_tokens": request.max_tokens,
            "temperature": float(request.temperature),
            "top_p": float(request.top_p),
            "stream": False,
        }
        if request.json_contract is not None:
            payload["response_format"] = {"type": "json_object"}
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        started = time.perf_counter()
        _, body = await asyncio.to_thread(self._request, "/v1/chat/completions", data=encoded)
        elapsed = time.perf_counter() - started
        try:
            data = json.loads(body)
            choices = data["choices"]
            message = choices[0]["message"]
            content = message["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise LLMProtocolError("llama.cpp returned an unexpected chat-completion response") from exc
        if not isinstance(content, str):
            raise LLMProtocolError("llama.cpp response message.content must be a string")
        if len(content.encode("utf-8")) > self.config.max_response_bytes:
            raise LLMProtocolError("Generated content exceeds configured response size limit")
        usage_raw = data.get("usage", {})
        if not isinstance(usage_raw, dict):
            usage_raw = {}
        usage = TokenUsage(
            prompt_tokens=_optional_nonnegative_int(usage_raw.get("prompt_tokens")),
            completion_tokens=_optional_nonnegative_int(usage_raw.get("completion_tokens")),
            total_tokens=_optional_nonnegative_int(usage_raw.get("total_tokens")),
        )
        model = data.get("model") if isinstance(data.get("model"), str) else model_name
        finish_reason = choices[0].get("finish_reason") if isinstance(choices[0], dict) else None
        if finish_reason is not None and not isinstance(finish_reason, str):
            finish_reason = None
        result = GenerationResult(content, model, usage, finish_reason, elapsed)
        if request.json_contract is not None:
            request.json_contract.validate_text(result.content)
        return result


def _optional_nonnegative_int(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


class MockLLMBackend:
    """Deterministic backend for unit and integration tests; never calls a model."""

    def __init__(self, responses: Iterable[str] = ("mock response",), *, model: str = "mock-model") -> None:
        self._responses = iter(responses)
        self._model = model
        self.calls = 0
        self._lock = asyncio.Lock()

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        async with self._lock:
            self.calls += 1
            try:
                content = next(self._responses)
            except StopIteration as exc:
                raise LLMUnavailableError("Mock backend has no remaining responses") from exc
        result = GenerationResult(content=content, model=self._model)
        if request.json_contract is not None:
            request.json_contract.validate_text(result.content)
        return result
