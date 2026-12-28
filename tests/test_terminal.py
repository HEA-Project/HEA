from __future__ import annotations

import unittest

from hea.core.terminal import sanitize_terminal_text


class TerminalSanitizerTests(unittest.TestCase):
    def test_escapes_ansi_escape_sequences(self):
        value = "\x1b[2J\x1b]8;;https://example.test\x07"
        sanitized = sanitize_terminal_text(value)
        self.assertEqual(sanitized, r"\x1b[2J\x1b]8;;https://example.test\x07")

    def test_escapes_carriage_return_null_and_c1_controls(self):
        self.assertEqual(
            sanitize_terminal_text("a\r\x00b\x9bc"),
            r"a\x0d\x00b\x9bc",
        )

    def test_escapes_bidirectional_override_controls(self):
        self.assertEqual(sanitize_terminal_text("abc\u202edef"), r"abc\u202edef")

    def test_preserves_normal_unicode_newlines_and_tabs(self):
        value = "Hola, café\n第二行\t✓"
        self.assertEqual(sanitize_terminal_text(value), value)

    def test_requires_a_string(self):
        with self.assertRaises(TypeError):
            sanitize_terminal_text(42)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
