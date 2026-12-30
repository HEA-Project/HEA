from .affective_style import AffectiveStyle, AffectiveStyleAdapter
"""Privacy-preserving in-memory text chat."""

from .engine import (
    ChatEngine, ChatError, ChatInputError, ChatMemoryError, ChatReply,
    ChatSession, ChatSettings, ChatTurn,
)

__all__ = [
    "ChatEngine", "ChatError", "ChatInputError", "ChatMemoryError",
    "AffectiveStyle", "AffectiveStyleAdapter", "ChatReply", "ChatSession", "ChatSettings", "ChatTurn",
]
