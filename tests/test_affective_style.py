from __future__ import annotations

import unittest

from hea.chat.affective_style import AffectiveStyleAdapter
from hea.efes.engine import AffectVector


class AffectiveStyleTests(unittest.TestCase):
    def setUp(self):
        self.adapter = AffectiveStyleAdapter()

    def test_distinct_efes_states_produce_distinct_model_instructions(self):
        calm = self.adapter.adapt(AffectVector(valence=0.1, arousal=0.15, dominance=0.0))
        activated = self.adapter.adapt(AffectVector(valence=-0.4, arousal=0.9, dominance=-0.2))
        self.assertNotEqual(calm.to_instruction(), activated.to_instruction())
        self.assertEqual(calm.detail, "expanded")
        self.assertEqual(activated.detail, "concise")

    def test_instruction_explicitly_limits_influence_to_presentation(self):
        instruction = self.adapter.adapt(AffectVector()).to_instruction().casefold()
        for boundary in ("permissions", "safety requirements", "authorization", "action"):
            self.assertIn(boundary, instruction)

    def test_adapter_rejects_untyped_state(self):
        with self.assertRaises(TypeError):
            self.adapter.adapt({"valence": 0.5})


if __name__ == "__main__":
    unittest.main()
