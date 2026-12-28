from __future__ import annotations

import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/fine_c4"))

from build_sft_dataset import SYSTEM_TEXT, render_prompt
from hea.autonomy.decision import AutonomyDecisionContext, SYSTEM_PROMPT
from hea.llm import ChatMessage, GenerationRequest, LlamaCppCompletionBackend


class FineC4PromptProtocolTests(unittest.TestCase):
    def test_training_and_runtime_system_prompts_are_identical(self):
        self.assertEqual(SYSTEM_TEXT, SYSTEM_PROMPT)

    def test_training_prompt_equals_runtime_base_completion_prompt(self):
        state = {
            "episode_id": "prompt-contract-test",
            "scenario": {"scenario_id": "scenario-prompt-01", "domain": "sandbox_exploration"},
            "initial_state": {
                "goals": [{"goal_id": "inspect", "description": "Inspect bounded sandbox"}],
                "resource_budget": {"step_budget": 4, "action_budget": 2},
            },
            "history": [],
            "current_step": {"step_index": 0, "phase": "observe", "observations": [{"content": "Entry visible"}]},
            "remaining_budget": {"steps": 4, "actions": 2, "tokens": None},
        }
        context = AutonomyDecisionContext(state)
        training_prompt = render_prompt(state)
        runtime_prompt = LlamaCppCompletionBackend.serialize_prompt(GenerationRequest((
            ChatMessage("system", SYSTEM_PROMPT),
            ChatMessage("user", context.serialized),
        )))
        self.assertEqual(training_prompt, runtime_prompt)


if __name__ == "__main__":
    unittest.main()
