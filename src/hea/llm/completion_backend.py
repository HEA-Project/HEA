"""Loopback-only raw-completion adapter for base causal language models."""

from __future__ import annotations

import asyncio
import json
import time

from .backend import LlamaCppBackend, LlamaCppConfig
from .types import GenerationRequest, GenerationResult, LLMProtocolError, TokenUsage


class LlamaCppCompletionBackend(LlamaCppBackend):
    """Use llama.cpp's /completion endpoint without imposing a chat template.

    This adapter deliberately accepts one system message and one user-context
    message. It serializes them using HEA-C4-BASE-PROMPT-V1, the same prompt
    protocol used by the Fine-C4 dataset builder.
    """

    def __init__(self, config: LlamaCppConfig | None = None) -> None:
        super().__init__(config)

    @staticmethod
    def serialize_prompt(request: GenerationRequest) -> str:
        if len(request.messages) != 2:
            raise LLMProtocolError("Base completion backend requires exactly one system and one user message")
        system, user = request.messages
        if system.role != "system" or user.role != "user":
            raise LLMProtocolError("Base completion backend requires messages in system,user order")
        return (
            "HEA-C4-BASE-PROMPT-V1\n"
            "SYSTEM\n" + system.content + "\n"
            "USER_CONTEXT_JSON\n" + user.content + "\n"
            "NEXT_DECISION_JSON:\n"
        )

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        if not isinstance(request, GenerationRequest):
            raise TypeError("generate expects a GenerationRequest")
        prompt = self.serialize_prompt(request)
        payload = {
            "prompt": prompt,
            "n_predict": request.max_tokens,
            "temperature": float(request.temperature),
            "top_p": float(request.top_p),
            "stream": False,
        }
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        started = time.perf_counter()
        _, body = await asyncio.to_thread(self._request, "/completion", data=encoded)
        elapsed = time.perf_counter() - started
        try:
            data = json.loads(body)
            content = data["content"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise LLMProtocolError("llama.cpp /completion returned an unexpected response") from exc
        if not isinstance(content, str):
            raise LLMProtocolError("llama.cpp completion content must be a string")
        if len(content.encode("utf-8")) > self.config.max_response_bytes:
            raise LLMProtocolError("llama.cpp completion exceeds the configured response size limit")
        prompt_tokens = _nonnegative_int(data.get("tokens_evaluated"))
        completion_tokens = _nonnegative_int(data.get("tokens_predicted"))
        total_tokens = prompt_tokens + completion_tokens if prompt_tokens is not None and completion_tokens is not None else None
        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
        )
        model = data.get("model") if isinstance(data.get("model"), str) else (request.model or self.config.model)
        stop_type = data.get("stop_type") if isinstance(data.get("stop_type"), str) else None
        result = GenerationResult(content, model, usage, stop_type, elapsed)
        if request.json_contract is not None:
            request.json_contract.validate_text(result.content)
        return result


def _nonnegative_int(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value
