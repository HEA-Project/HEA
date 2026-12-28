"""Replaceable and privilege-free language-model interfaces."""

from .backend import LlamaCppBackend, LlamaCppConfig, MockLLMBackend
from .completion_backend import LlamaCppCompletionBackend
from .service import LLMService
from .types import (
    ChatMessage, GenerationRequest, GenerationResult, JSONResponseContract,
    LLMBackend, LLMConfigurationError, LLMError, LLMProtocolError,
    LLMUnavailableError, TokenUsage,
)

__all__ = [
    "ChatMessage", "GenerationRequest", "GenerationResult", "JSONResponseContract",
    "LLMBackend", "LLMConfigurationError", "LLMError", "LLMProtocolError",
    "LLMService", "LLMUnavailableError", "LlamaCppBackend", "LlamaCppCompletionBackend",
    "LlamaCppConfig", "MockLLMBackend", "TokenUsage",
]
