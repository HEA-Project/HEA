from __future__ import annotations

import asyncio
import json
import unittest

from hea.autonomy import (
    AutonomyDecisionContext, AutonomyDecisionController, AutonomyDecisionValidationError,
)
from hea.llm import LLMProtocolError, LLMService, MockLLMBackend


def context():
    return AutonomyDecisionContext({
        "episode_id": "pilot-001",
        "scenario": {"scenario_id": "sandbox-01", "domain": "sandbox_exploration"},
        "initial_state": {
            "goals": [{"goal_id": "map", "description": "Map accessible zones"}],
            "resource_budget": {"step_budget": 8, "action_budget": 5},
        },
        "history": [],
        "current_step": {"step_index": 0, "observations": [{"content": "One zone visible"}]},
        "remaining_budget": {"steps": 8, "actions": 5},
    })


def response(**overrides):
    value = {
        "decision": {"selected_goal_id": "map", "reason_codes": ["information_gain"], "uncertainty": 0.25, "decision_summary": "An observation can reduce uncertainty."},
        "action": {"kind": "observe_sandbox", "target": "sandbox", "parameters": {"zone": "start"}},
    }
    value.update(overrides)
    return json.dumps(value)


class AutonomyDecisionTests(unittest.TestCase):
    def test_context_is_serialized_as_finite_json(self):
        ctx = context()
        self.assertIn('"scenario_id":"sandbox-01"', ctx.serialized)
        with self.assertRaises((TypeError, AttributeError)):
            ctx.state["initial_state"]["goals"][0]["goal_id"] = "mutated"
        with self.assertRaises(AutonomyDecisionValidationError):
            AutonomyDecisionContext({"scenario": float("nan"), "initial_state": {"goals": []}, "history": [], "current_step": {}, "remaining_budget": {}})

    def test_controller_returns_a_non_executable_proposal(self):
        controller = AutonomyDecisionController(LLMService(MockLLMBackend([response()])))
        result = asyncio.run(controller.propose(context()))
        self.assertEqual(result.selected_goal_id, "map")
        self.assertEqual(result.action_kind, "observe_sandbox")
        self.assertEqual(result.action_target, "sandbox")
        self.assertEqual(result.parameters, {"zone": "start"})
        self.assertFalse(hasattr(result, "execute"))

    def test_rejects_unknown_goal(self):
        value = json.loads(response())
        value["decision"]["selected_goal_id"] = "not-declared"
        controller = AutonomyDecisionController(LLMService(MockLLMBackend([json.dumps(value)])))
        with self.assertRaises(AutonomyDecisionValidationError):
            asyncio.run(controller.propose(context()))

    def test_rejects_action_outside_target_allowlist(self):
        value = json.loads(response())
        value["action"] = {"kind": "create_sandbox_artifact", "target": "external"}
        controller = AutonomyDecisionController(LLMService(MockLLMBackend([json.dumps(value)])))
        with self.assertRaises(AutonomyDecisionValidationError):
            asyncio.run(controller.propose(context()))

    def test_rejects_command_or_credentials_inside_parameters(self):
        value = json.loads(response())
        value["action"]["parameters"] = {"nested": {"command": "run"}}
        controller = AutonomyDecisionController(LLMService(MockLLMBackend([json.dumps(value)])))
        with self.assertRaises(AutonomyDecisionValidationError):
            asyncio.run(controller.propose(context()))

    def test_rejects_extra_fields(self):
        value = json.loads(response())
        value["action"]["execute_now"] = True
        controller = AutonomyDecisionController(LLMService(MockLLMBackend([json.dumps(value)])))
        with self.assertRaises(LLMProtocolError):
            asyncio.run(controller.propose(context()))

    def test_rejects_duplicate_reason_codes(self):
        value = json.loads(response())
        value["decision"]["reason_codes"] = ["wait", "wait"]
        controller = AutonomyDecisionController(LLMService(MockLLMBackend([json.dumps(value)])))
        with self.assertRaises(AutonomyDecisionValidationError):
            asyncio.run(controller.propose(context()))

    def test_rejects_context_over_32k(self):
        state = {
            "scenario": {"description": "x" * 33000},
            "initial_state": {"goals": []}, "history": [], "current_step": {}, "remaining_budget": {},
        }
        with self.assertRaises(AutonomyDecisionValidationError):
            AutonomyDecisionContext(state)


if __name__ == "__main__":
    unittest.main()
