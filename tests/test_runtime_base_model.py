from __future__ import annotations

import asyncio
from dataclasses import replace
import json
import unittest

from hea.autonomy import AutonomyDecisionContext, AutonomyDecisionController
from hea.core.config import HEAConfig, SecurityConfig
from hea.llm import LlamaCppCompletionBackend, MockLLMBackend
from hea.runtime import HEARuntime


def config_without_audit():
    return replace(HEAConfig(), security=SecurityConfig(audit_log_path="unused-audit.jsonl", audit_required=False))


class RuntimeBaseModelTests(unittest.IsolatedAsyncioTestCase):
    async def test_base_model_factory_uses_completion_backend(self):
        runtime = HEARuntime.with_local_base_llm(config_without_audit())
        self.assertTrue(runtime.features.llm)
        self.assertIsInstance(runtime.llm_service._backend, LlamaCppCompletionBackend)

    async def test_decision_controller_can_use_runtime_llm_service(self):
        payload = {
            "decision": {
                "selected_goal_id": "inspect",
                "reason_codes": ["information_gain"],
                "uncertainty": 0.2,
                "decision_summary": "A bounded observation can reduce uncertainty."
            },
            "action": {"kind": "observe_sandbox", "target": "sandbox", "parameters": {"area": "north"}}
        }
        runtime = HEARuntime(config_without_audit(), llm_backend=MockLLMBackend([json.dumps(payload)]))
        controller = AutonomyDecisionController(runtime.llm_service)
        context = AutonomyDecisionContext({
            "scenario": {"scenario_id": "runtime-test", "domain": "sandbox_exploration"},
            "initial_state": {
                "goals": [{"goal_id": "inspect", "description": "Inspect a simulated area"}],
                "resource_budget": {"step_budget": 4, "action_budget": 2}
            },
            "history": [],
            "current_step": {"step_index": 0, "observations": [{"content": "Only the entrance is visible."}]},
            "remaining_budget": {"steps": 4, "actions": 2}
        })
        proposal = await controller.propose(context)
        self.assertEqual(proposal.selected_goal_id, "inspect")
        self.assertEqual(proposal.action_kind, "observe_sandbox")
        self.assertEqual(proposal.action_target, "sandbox")
        self.assertFalse(hasattr(proposal, "execute"))


if __name__ == "__main__":
    unittest.main()
