from __future__ import annotations

import contextlib
import io
import unittest

from hea.efes.demo import run_demo


class EFESDemoTests(unittest.TestCase):
    def test_demo_displays_event_appraisal_state_and_response_preview(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(run_demo(), 0)
        rendered = output.getvalue()
        for stage in ("1. EVENT", "2. APPRAISAL", "3. AFFECTIVE STATE",
                      "4. STYLE ADAPTER", "5. MODEL INSTRUCTION", "6. RESPONSE PREVIEW"):
            self.assertIn(stage, rendered)
        self.assertIn("No permissions, tools, actions", rendered)


if __name__ == "__main__":
    unittest.main()
