"""Host-facing LLM service. It validates requests and never exposes tools."""

from __future__ import annotations

import asyncio
import math
from .types import GenerationRequest, GenerationResult, LLMBackend, LLMProtocolError


class LLMService:
    def __init__(self, backend: LLMBackend, *, timeout_seconds: float = 90.0, max_output_bytes: int = 1_048_576) -> None:
        if not hasattr(backend, "generate") or not callable(backend.generate):
            raise TypeError("backend must implement async generate(request)")
        if isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float)) or not math.isfinite(timeout_seconds) or not 0.1 <= timeout_seconds <= 600:
            raise ValueError("timeout_seconds must be a finite number between 0.1 and 600")
        if not 1024 <= max_output_bytes <= 16_777_216:
            raise ValueError("max_output_bytes must be between 1024 and 16777216")
        self._backend = backend
        self._timeout = timeout_seconds
        self._max_output_bytes = max_output_bytes

    async def generate(self, request: GenerationRequest) -> GenerationResult:
        if not isinstance(request, GenerationRequest):
            raise TypeError("request must be a GenerationRequest")
        result = await asyncio.wait_for(self._backend.generate(request), timeout=self._timeout)
        if not isinstance(result, GenerationResult):
            raise LLMProtocolError("LLM backend returned an invalid result object")
        if len(result.content.encode("utf-8")) > self._max_output_bytes:
            raise LLMProtocolError("LLM output exceeds service size limit")
        if request.json_contract is not None:
            request.json_contract.validate_text(result.content)
        return result
