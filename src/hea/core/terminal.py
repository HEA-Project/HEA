"""Safe rendering of untrusted text in interactive terminals."""

from __future__ import annotations

import unicodedata


_BIDI_CONTROLS = frozenset({
    "\u061c", "\u200e", "\u200f",
    "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
    "\u2066", "\u2067", "\u2068", "\u2069",
})


def sanitize_terminal_text(value: str) -> str:
    """Escape terminal control and bidirectional override characters.

    Normal Unicode text, line feeds and tabs are retained. Escape sequences
    cannot be interpreted by the terminal after this transformation.
    """
    if not isinstance(value, str):
        raise TypeError("terminal text must be a string")

    safe: list[str] = []
    for char in value:
        if char in {"\n", "\t"}:
            safe.append(char)
            continue
        codepoint = ord(char)
        category = unicodedata.category(char)
        if char in _BIDI_CONTROLS or category in {"Cc", "Cs"}:
            if codepoint <= 0xFF:
                safe.append(f"\\x{codepoint:02x}")
            elif codepoint <= 0xFFFF:
                safe.append(f"\\u{codepoint:04x}")
            else:
                safe.append(f"\\U{codepoint:08x}")
        else:
            safe.append(char)
    return "".join(safe)
