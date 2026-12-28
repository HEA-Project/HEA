"""Validated request/result types for replaceable language-model backends."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, runtime_checkable
from types import MappingProxyType
import json
import math


class LLMError(RuntimeError):
    """Base class for controlled LLM adapter failures."""


class LLMConfigurationError(LLMError, ValueError):
    """Raised for invalid or unsafe backend configuration."""


class LLMProtocolError(LLMError):
    """Raised when a backend returns malformed or unexpected data."""


class LLMUnavailableError(LLMError):
    """Raised when the configured local inference server is unavailable."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: str
    content: str

    def __post_init__(self) -> None:
        if not isinstance(self.role, str) or self.role not in {"system", "user", "assistant"}:
            raise ValueError("role must be system, user or assistant; tool roles are not supported")
        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("message content must be a non-empty string")
        if len(self.content.encode("utf-8")) > 262_144:
            raise ValueError("message content exceeds 256 KiB")


@dataclass(frozen=True, slots=True)
class JSONResponseContract:
    """A deliberately small top-level JSON object contract (not full JSON Schema)."""

    required_fields: Mapping[str, str] = field(default_factory=dict)
    optional_fields: Mapping[str, str] = field(default_factory=dict)
    allow_extra_fields: bool = False

    _TYPES = frozenset({"string", "integer", "number", "boolean", "object", "array", "null"})

    def __post_init__(self) -> None:
        if set(self.required_fields) & set(self.optional_fields):
            raise ValueError("A JSON field cannot be both required and optional")
        for name, expected in {**self.required_fields, **self.optional_fields}.items():
            if not isinstance(name, str) or not name:
                raise ValueError("JSON contract field names must be non-empty strings")
            if not isinstance(expected, str) or expected not in self._TYPES:
                raise ValueError(f"Unsupported JSON contract type for {name!r}: {expected!r}")
        object.__setattr__(self, "required_fields", MappingProxyType(dict(self.required_fields)))
        object.__setattr__(self, "optional_fields", MappingProxyType(dict(self.optional_fields)))

    def validate_text(self, content: str) -> dict[str, Any]:
        try:
            value = json.loads(content, parse_constant=_reject_json_constant)
        except (json.JSONDecodeError, ValueError) as exc:
            detail = exc.msg if isinstance(exc, json.JSONDecodeError) else str(exc)
            raise LLMProtocolError(f"Model response is not valid JSON: {detail}") from exc
        if not isinstance(value, dict):
            raise LLMProtocolError("JSON response must be an object")
        missing = set(self.required_fields) - set(value)
        if missing:
            raise LLMProtocolError(f"JSON response is missing fields: {', '.join(sorted(missing))}")
        allowed = set(self.required_fields) | set(self.optional_fields)
        extras = set(value) - allowed
        if extras and not self.allow_extra_fields:
            raise LLMProtocolError(f"JSON response contains unexpected fields: {', '.join(sorted(extras))}")
        for name, expected in {**self.required_fields, **self.optional_fields}.items():
            if name in value and not _json_type_matches(value[name], expected):
                raise LLMProtocolError(f"JSON field {name!r} must have type {expected}")
        return value


def _reject_json_constant(value: str):
    raise ValueError(f"Non-standard JSON constant is not allowed: {value}")


def _json_type_matches(value: Any, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    return value is None


@dataclass(frozen=True, slots=True)
class GenerationRequest:
    messages: tuple[ChatMessage, ...]
    model: str | None = None
    max_tokens: int = 256
    temperature: float = 0.2
    top_p: float = 0.95
    json_contract: JSONResponseContract | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.messages, tuple) or not self.messages:
            raise ValueError("messages must be a non-empty tuple of ChatMessage objects")
        if any(not isinstance(message, ChatMessage) for message in self.messages):
            raise ValueError("messages must contain only ChatMessage objects")
        if self.model is not None and (not isinstance(self.model, str) or not self.model.strip() or len(self.model) > 128):
            raise ValueError("model must be None or a non-empty string of at most 128 characters")
        if isinstance(self.max_tokens, bool) or not isinstance(self.max_tokens, int) or not 1 <= self.max_tokens <= 8192:
            raise ValueError("max_tokens must be an integer from 1 to 8192")
        if isinstance(self.temperature, bool) or not isinstance(self.temperature, (int, float)) or not 0.0 <= self.temperature <= 2.0:
            raise ValueError("temperature must be between 0 and 2")
        if isinstance(self.top_p, bool) or not isinstance(self.top_p, (int, float)) or not 0.0 < self.top_p <= 1.0:
            raise ValueError("top_p must be greater than 0 and at most 1")
        if self.json_contract is not None and not isinstance(self.json_contract, JSONResponseContract):
            raise ValueError("json_contract must be a JSONResponseContract or None")


@dataclass(frozen=True, slots=True)
class TokenUsage:
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None

    def __post_init__(self) -> None:
        for name in ("prompt_tokens", "completion_tokens", "total_tokens"):
            value = getattr(self, name)
            if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
                raise ValueError(f"{name} must be a non-negative integer or None")


@dataclass(frozen=True, slots=True)
class GenerationResult:
    content: str
    model: str
    usage: TokenUsage = TokenUsage()
    finish_reason: str | None = None
    latency_seconds: float | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.content, str):
            raise ValueError("content must be a string")
        if not isinstance(self.model, str) or not self.model:
            raise ValueError("model must be a non-empty string")
        if not isinstance(self.usage, TokenUsage):
            raise ValueError("usage must be TokenUsage")
        if self.latency_seconds is not None:
            if isinstance(self.latency_seconds, bool) or not isinstance(self.latency_seconds, (int, float)) or not math.isfinite(self.latency_seconds) or self.latency_seconds < 0:
                raise ValueError("latency_seconds must be a finite non-negative number or None")


@runtime_checkable
class LLMBackend(Protocol):
    async def generate(self, request: GenerationRequest) -> GenerationResult: ...
