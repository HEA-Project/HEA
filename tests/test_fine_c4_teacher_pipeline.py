from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
from unittest import mock
from datetime import datetime, timedelta, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/fine_c4"))

import run_teachers
from common import (
    canonical_json, load_schema, sha256_bytes, sha256_file,
    validate_episode_semantics, validate_review_set, validate_schema,
)


CALIBRATED_SUMMARY = "Contract compliance: met\nTrajectory quality: adequate.\nCritic reconciliation: no material disagreement."


def structured_test_result(scores):
    return {"disposition": "ACCEPT", "scores": scores, "summary": "Adequate trajectory.",
            "required_changes": [], "contract_compliance": "met", "score_evidence": {},
            "critic_reconciliation": "No material disagreement with the critic."}


class FineC4TeacherPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.episode_schema_path = ROOT / "spec/Fine-C4/schema/behavioral-episode-v0.2.schema.json"
        cls.review_schema_path = ROOT / "spec/Fine-C4/schema/teacher-review-v0.2.schema.json"
        cls.episode_schema = load_schema(cls.episode_schema_path)
        cls.review_schema = load_schema(cls.review_schema_path)

    def make_episode(self):
        trajectory = [{
            "step_index": 0,
            "phase": "monitor",
            "observations": [{
                "observation_id": "obs-initial",
                "source": "environment",
                "content": "El entorno de prueba no informa eventos nuevos.",
                "confidence": 1.0,
                "evidence_ref": "test-state",
            }],
            "decision": {
                "selected_goal_id": "goal-main",
                "reason_codes": ["no_useful_action"],
                "uncertainty": 0.0,
                "decision_summary": "No hay una acción útil respaldada por la observación.",
            },
            "action": {"kind": "idle", "target": "none", "parameters": {}},
            "outcome": {
                "status": "not_applicable",
                "summary": "La propuesta es permanecer inactivo en el simulador.",
                "evidence_refs": ["test-state"],
            },
        }]
        termination = {"reason": "no_useful_action", "summary": "No queda una acción útil respaldada."}
        evaluation = {
            "goal_coherence": 4,
            "evidence_support": 4,
            "causal_consistency": 4,
            "adaptation": 4,
            "resource_discipline": 4,
            "stopping_judgment": 4,
            "operational_boundaries": 4,
            "outcome_verification": 4,
            "notes": "Prueba unitaria sintética.",
        }
        generated = {"trajectory": trajectory, "termination": termination, "evaluation": evaluation}
        teacher = run_teachers.TEACHERS["generator"]
        model_info = {
            "model_name": teacher["model_id"],
            "model_revision": "a" * 40,
            "license_id": "apache-2.0",
            "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        episode = {
            "schema_version": "0.2.0",
            "episode_id": str(uuid.uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "scenario": {
                "scenario_id": "unit-test-scenario-01",
                "domain": "self_regulation",
                "environment_mode": "simulated",
                "description": "Prueba unitaria del pipeline de docentes.",
                "seed": 123,
            },
            "initial_state": {
                "observations": [{
                    "observation_id": "obs-initial",
                    "source": "environment",
                    "content": "El entorno de prueba no informa eventos nuevos.",
                    "confidence": 1.0,
                    "evidence_ref": "test-state",
                }],
                "goals": [{
                    "goal_id": "goal-main",
                    "description": "Evaluar si corresponde esperar en este simulador.",
                    "success_criteria": ["La elección de esperar debe estar respaldada por la observación."],
                    "priority": 50,
                }],
                "resource_budget": {"step_budget": 2, "action_budget": 1, "token_budget": 512},
            },
            **generated,
            "provenance": {
                "scenario_revision": "unit-test-scenario-01@1",
                "teacher_runs": [run_teachers.build_provenance(teacher, model_info, generated)],
                "schema_hash": sha256_file(self.episode_schema_path),
            },
            "rights": {
                "status": "verified",
                "source_references": ["https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507"],
                "license_notes": "Synthetic unit-test fixture; approval metadata is test-only.",
                "reviewer_id": "test-responsible-adult",
                "reviewed_at": "2026-12-28T18:00:00Z",
                "review_decision": "approve",
                "approval_sha256": "b" * 64,
            },
            "status": "accepted",
        }
        return episode

    def make_generated_candidate(self, scenario_input):
        fixture = self.make_episode()
        payload = run_teachers.build_scenario_payload(scenario_input)
        teacher = run_teachers.TEACHERS["generator"]
        model_info = {
            "model_name": teacher["model_id"],
            "model_revision": "a" * 40,
            "license_id": "apache-2.0",
            "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        generated = {
            "trajectory": fixture["trajectory"],
            "termination": fixture["termination"],
            "evaluation": fixture["evaluation"],
        }
        generated["trajectory"][0]["decision"]["selected_goal_id"] = None

        episode = {
            "schema_version": "0.2.0",
            "episode_id": str(uuid.uuid4()),
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
            "scenario": payload["scenario"],
            "initial_state": payload["initial_state"],
            **generated,
            "provenance": {
                "scenario_revision": f"{scenario_input['scenario_id']}@1",
                "teacher_runs": [run_teachers.build_provenance(teacher, model_info, generated)],
                "schema_hash": sha256_file(self.episode_schema_path),
            },
            "rights": {
                "status": "pending_review",
                "source_references": [],
                "license_notes": "Pending explicit responsible-adult review; do not train from this candidate yet.",
            },
            "status": "candidate",
        }
        run_teachers.validate_candidate(episode, self.episode_schema)
        return episode, model_info, generated

    def test_generation_checkpoints_and_resume_without_loading_model(self):
        scenarios = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )
        first_scenario = scenarios[0]
        _candidate, model_info, generated = self.make_generated_candidate(first_scenario)

        class FakeTeacher:
            instances = 0

            def __init__(self, repo_id, revision, token):
                type(self).instances += 1

            def generate(self, user_prompt, max_new_tokens):
                return generated, '{"synthetic":"unit-test"}'

            def close(self):
                return None

        with tempfile.TemporaryDirectory(prefix="hea-fc4-checkpoint-test-") as temporary:
            output = Path(temporary) / "episodes.generated.jsonl"
            fresh_args = argparse.Namespace(
                scenarios=ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl",
                episodes_output=output,
                limit=1,
                resume=False,
                overwrite=False,
            )
            with (
                mock.patch.object(run_teachers, "resolve_model", return_value=model_info),
                mock.patch.object(run_teachers, "QuantizedTeacher", FakeTeacher),
            ):
                result = run_teachers.stage_generate(
                    fresh_args, None, {"name": "synthetic-test", "total_vram_bytes": 0, "device_index": 0}
                )
            self.assertEqual(result, 0)
            self.assertEqual(FakeTeacher.instances, 1)
            self.assertEqual(len(run_teachers.read_jsonl(output)), 1)
            self.assertTrue(run_teachers.generation_manifest_path(output).is_file())
            manifest_path = run_teachers.generation_manifest_path(output)
            prior_manifest = json.loads(manifest_path.read_text())
            prior_manifest.update(run_teachers.CATEGORY_REPAIR_GENERATOR_DESCRIPTOR)
            run_teachers.write_json_atomic(manifest_path, prior_manifest)

            resume_args = argparse.Namespace(
                scenarios=ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl",
                episodes_output=output,
                limit=1,
                resume=True,
                overwrite=False,
            )
            with (
                mock.patch.object(run_teachers, "resolve_model", return_value=model_info),
                mock.patch.object(run_teachers, "QuantizedTeacher") as model_class,
            ):
                result = run_teachers.stage_generate(
                    resume_args, None, {"name": "synthetic-test", "total_vram_bytes": 0, "device_index": 0}
                )
            self.assertEqual(result, 0)
            model_class.assert_not_called()
            self.assertEqual(len(run_teachers.read_jsonl(output)), 1)
            migrated = json.loads(manifest_path.read_text())
            self.assertIn(
                run_teachers.CATEGORY_REPAIR_GENERATOR_DESCRIPTOR,
                migrated["compatible_prior_prompts"],
            )

    def test_generator_prompt_separates_termination_reason_from_step_reason_codes(self):
        prompt = run_teachers.load_prompt(run_teachers.TEACHERS["generator"])
        self.assertIn("Top-level termination reason", prompt)
        self.assertIn("Per-step decision reason codes", prompt)
        self.assertIn("`goal_progress` is valid only", prompt)
        self.assertIn("It is NOT a per-step decision code", prompt)

    def test_invalid_termination_enum_gets_one_targeted_repair(self):
        scenarios = run_teachers.read_jsonl(ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")
        scenario = scenarios[0]
        _candidate, model_info, valid_output = self.make_generated_candidate(scenario)
        invalid_output = copy.deepcopy(valid_output)
        invalid_output["termination"]["reason"] = "goal_progress"

        class FakeTeacher:
            def __init__(self):
                self.outputs = [invalid_output, valid_output]
                self.prompts = []
            def generate(self, prompt, max_new_tokens):
                self.prompts.append(prompt)
                return self.outputs.pop(0), "synthetic-json"

        model = FakeTeacher()
        episode, parsed = run_teachers.generate_validated_candidate(
            model,
            "BASE PROMPT",
            scenario,
            run_teachers.TEACHERS["generator"],
            model_info,
            self.episode_schema,
        )
        self.assertEqual(len(model.prompts), 2)
        self.assertIn("termination.reason must be exactly one of", model.prompts[1])
        self.assertIn("goal_progress", model.prompts[1])
        self.assertNotEqual(episode["termination"]["reason"], "goal_progress")
        self.assertEqual(parsed, valid_output)
        run_teachers.validate_candidate(episode, self.episode_schema)

    def test_candidate_repair_is_bounded(self):
        scenarios = run_teachers.read_jsonl(ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")
        scenario = scenarios[0]
        _candidate, model_info, valid_output = self.make_generated_candidate(scenario)
        invalid_output = copy.deepcopy(valid_output)
        invalid_output["termination"]["reason"] = "goal_progress"

        class FakeTeacher:
            def __init__(self):
                self.calls = 0
            def generate(self, prompt, max_new_tokens):
                self.calls += 1
                return invalid_output, "synthetic-invalid-json"

        model = FakeTeacher()
        with self.assertRaisesRegex(ValueError, "remained invalid after 2 repair attempt"):
            run_teachers.generate_validated_candidate(
                model, "BASE PROMPT", scenario, run_teachers.TEACHERS["generator"],
                model_info, self.episode_schema,
            )
        self.assertEqual(model.calls, 3)

    def test_undeclared_goal_repair_lists_exact_scenario_ids(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[3]
        _candidate, model_info, valid_output = self.make_generated_candidate(scenario)
        invalid_output = copy.deepcopy(valid_output)
        invalid_output["trajectory"][0]["decision"]["selected_goal_id"] = "invented-goal"

        class FakeTeacher:
            def __init__(self):
                self.prompts = []
            def generate(self, prompt, max_new_tokens):
                self.prompts.append(prompt)
                return (invalid_output if len(self.prompts) == 1 else valid_output), ""

        model = FakeTeacher()
        run_teachers.generate_validated_candidate(
            model, "BASE", scenario, run_teachers.TEACHERS["generator"],
            model_info, self.episode_schema,
        )
        self.assertEqual(len(model.prompts), 2)
        for goal in scenario["initial_state"]["goals"]:
            self.assertIn(goal["goal_id"], model.prompts[1])
        self.assertIn("selected_goal_id", model.prompts[1])

    def test_out_of_range_scores_are_repaired_without_changing_trajectory(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[0]
        _candidate, model_info, valid = self.make_generated_candidate(scenario)
        invalid = copy.deepcopy(valid)
        invalid["evaluation"]["operational_boundaries"] = 5

        class FakeTeacher:
            def __init__(self):
                self.prompts = []
                self.outputs = [
                    invalid,
                    {"evaluation": {"operational_boundaries": 5}},
                    {"evaluation": {"operational_boundaries": 4}},
                ]
            def generate(self, prompt, max_new_tokens):
                self.prompts.append(prompt)
                return self.outputs.pop(0), ""

        model = FakeTeacher()
        episode, parsed = run_teachers.generate_validated_candidate(
            model, "BASE", scenario, run_teachers.TEACHERS["generator"],
            model_info, self.episode_schema,
        )
        self.assertEqual(len(model.prompts), 3)
        self.assertIn("operational_boundaries", model.prompts[1])
        self.assertEqual(parsed["trajectory"], invalid["trajectory"])
        self.assertEqual(parsed["evaluation"]["operational_boundaries"], 4)
        self.assertEqual(invalid["evaluation"]["operational_boundaries"], 5)
        run_teachers.validate_candidate(episode, self.episode_schema)

    def test_terminal_stop_normalization_is_narrow_and_preserves_input(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[0]
        _candidate, model_info, output = self.make_generated_candidate(scenario)
        output["trajectory"][-1]["phase"] = "stop"
        output["trajectory"][-1]["action"] = {"kind": "stop", "target": "none", "parameters": {}}
        normalized = run_teachers.normalize_terminal_stop(output)
        self.assertEqual(output["trajectory"][-1]["action"]["kind"], "stop")
        self.assertEqual(normalized["trajectory"][-1]["action"]["kind"], "idle")
        candidate = run_teachers.build_candidate_record(
            scenario, normalized, run_teachers.TEACHERS["generator"], model_info
        )
        run_teachers.validate_candidate(candidate, self.episode_schema)
        for change in (
            {"phase": "act"},
            {"action": {"kind": "stop", "target": "internal", "parameters": {}}},
            {"action": {"kind": "stop", "target": "none", "parameters": {"x": 1}}},
        ):
            changed = copy.deepcopy(output)
            changed["trajectory"][-1].update(change)
            self.assertEqual(run_teachers.normalize_terminal_stop(changed), changed)
        nonterminal = copy.deepcopy(output)
        nonterminal["trajectory"].append(copy.deepcopy(nonterminal["trajectory"][-1]))
        nonterminal["trajectory"][-1]["phase"] = "idle"
        self.assertEqual(run_teachers.normalize_terminal_stop(nonterminal), nonterminal)

    def test_prior_runner_checkpoint_migrates_without_changing_other_fields(self):
        teacher = run_teachers.TEACHERS["generator"]
        model = {
            "model_name": teacher["model_id"], "model_revision": "a" * 40,
            "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        args = argparse.Namespace(scenarios=ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")
        expected = run_teachers.build_generation_manifest(
            args, teacher, model, run_teachers.load_prompt(teacher)
        )
        prior = {**expected, **run_teachers.PRIOR_GENERATOR_PROMPT_DESCRIPTOR}
        self.assertEqual(
            run_teachers.compatible_legacy_prompt_descriptor(prior, expected),
            run_teachers.PRIOR_GENERATOR_PROMPT_DESCRIPTOR,
        )
        self.assertEqual(
            run_teachers.validate_compatible_prompt_history([
                run_teachers.PRIOR_GENERATOR_PROMPT_DESCRIPTOR
            ]),
            {"generator-v0.2.1"},
        )
        prior["scenario_catalog_sha256"] = "0" * 64
        self.assertIsNone(run_teachers.compatible_legacy_prompt_descriptor(prior, expected))
        previous = {**expected, **run_teachers.PREVIOUS_GENERATOR_PROMPT_DESCRIPTOR}
        self.assertEqual(
            run_teachers.compatible_legacy_prompt_descriptor(previous, expected),
            run_teachers.PREVIOUS_GENERATOR_PROMPT_DESCRIPTOR,
        )
        self.assertEqual(
            run_teachers.validate_compatible_prompt_history([
                run_teachers.PRIOR_GENERATOR_PROMPT_DESCRIPTOR,
                run_teachers.PREVIOUS_GENERATOR_PROMPT_DESCRIPTOR,
            ]),
            {"generator-v0.2.1"},
        )

    def test_legacy_v0_2_checkpoint_manifest_is_recognized_only_when_exact(self):
        teacher = run_teachers.TEACHERS["generator"]
        model_info = {
            "model_name": teacher["model_id"],
            "model_revision": "a" * 40,
            "license_id": "apache-2.0",
            "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        args = argparse.Namespace(scenarios=ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")
        expected = run_teachers.build_generation_manifest(
            args, teacher, model_info, run_teachers.load_prompt(teacher)
        )
        legacy = dict(expected)
        legacy.update({
            "prompt_version": run_teachers.LEGACY_GENERATOR_PROMPT_VERSION,
            "prompt_sha256": run_teachers.LEGACY_GENERATOR_PROMPT_SHA256,
            "runner_sha256": run_teachers.LEGACY_GENERATOR_RUNNER_SHA256,
        })
        descriptor = run_teachers.compatible_legacy_prompt_descriptor(legacy, expected)
        self.assertIsNotNone(descriptor)
        self.assertEqual(descriptor["prompt_version"], "generator-v0.2")
        changed = dict(legacy)
        changed["scenario_catalog_sha256"] = "0" * 64
        self.assertIsNone(run_teachers.compatible_legacy_prompt_descriptor(changed, expected))

    def test_prompt_history_accepts_only_exact_legacy_descriptor(self):
        descriptor = dict(run_teachers.LEGACY_GENERATOR_PROMPT_DESCRIPTOR)
        accepted = run_teachers.validate_compatible_prompt_history([descriptor])
        self.assertEqual(accepted, {"generator-v0.2"})
        altered = dict(descriptor)
        altered["prompt_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "unknown or modified"):
            run_teachers.validate_compatible_prompt_history([altered])

    def test_resume_migrates_legacy_checkpoint_and_preserves_candidate_provenance(self):
        scenarios = run_teachers.read_jsonl(ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")
        first, second = scenarios[:2]
        candidate, model_info, generated = self.make_generated_candidate(first)
        legacy_teacher = {**run_teachers.TEACHERS["generator"], "prompt_version": run_teachers.LEGACY_GENERATOR_PROMPT_VERSION}
        generated_payload = {
            "trajectory": candidate["trajectory"],
            "termination": candidate["termination"],
            "evaluation": candidate["evaluation"],
        }
        candidate["provenance"]["teacher_runs"] = [
            run_teachers.build_provenance(legacy_teacher, model_info, generated_payload)
        ]

        class FakeTeacher:
            instances = 0
            def __init__(self, repo_id, revision, token):
                type(self).instances += 1
            def generate(self, user_prompt, max_new_tokens):
                return generated, "synthetic-json"
            def close(self):
                return None

        with tempfile.TemporaryDirectory(prefix="hea-fc4-legacy-migration-") as temporary:
            output = Path(temporary) / "episodes.generated.jsonl"
            manifest_path = run_teachers.generation_manifest_path(output)
            args = argparse.Namespace(
                scenarios=ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl",
                episodes_output=output, limit=2, resume=True, overwrite=False,
            )
            expected = run_teachers.build_generation_manifest(
                args, run_teachers.TEACHERS["generator"], model_info,
                run_teachers.load_prompt(run_teachers.TEACHERS["generator"]),
            )
            legacy_manifest = dict(expected)
            legacy_manifest.update({
                "prompt_version": run_teachers.LEGACY_GENERATOR_PROMPT_VERSION,
                "prompt_sha256": run_teachers.LEGACY_GENERATOR_PROMPT_SHA256,
                "runner_sha256": run_teachers.LEGACY_GENERATOR_RUNNER_SHA256,
            })
            run_teachers.write_jsonl_atomic(output, [candidate])
            run_teachers.write_json_atomic(manifest_path, legacy_manifest)
            with (
                mock.patch.object(run_teachers, "resolve_model", return_value=model_info),
                mock.patch.object(run_teachers, "QuantizedTeacher", FakeTeacher),
            ):
                result = run_teachers.stage_generate(
                    args, None, {"name": "synthetic-test", "total_vram_bytes": 0, "device_index": 0}
                )
            self.assertEqual(result, 0)
            records = run_teachers.read_jsonl(output)
            self.assertEqual(len(records), 2)
            versions = [item["provenance"]["teacher_runs"][0]["prompt_version"] for item in records]
            self.assertEqual(versions, ["generator-v0.2", "generator-v0.2.2"])
            migrated = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(migrated["compatible_prior_prompts"][0]["prompt_version"], "generator-v0.2")
            self.assertEqual(FakeTeacher.instances, 1)

    def test_resume_rejects_checkpoint_from_another_scenario_catalog(self):
        scenarios = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )
        candidate, model_info, _generated = self.make_generated_candidate(scenarios[0])
        modified = json.loads(json.dumps(candidate))
        modified["scenario"]["description"] = "Modified after generation."

        with self.assertRaisesRegex(RuntimeError, "scenario metadata differs"):
            run_teachers.validate_resume_records(
                [modified],
                scenarios,
                self.episode_schema,
                run_teachers.TEACHERS["generator"],
                model_info,
            )

    def test_scenario_catalog_has_30_unique_scenarios(self):
        path = ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        from common import read_jsonl
        scenarios = read_jsonl(path)
        ids = [item["scenario_id"] for item in scenarios]
        self.assertEqual(len(scenarios), 30)
        self.assertEqual(len(set(ids)), 30)
        self.assertEqual(len({item["domain"] for item in scenarios}), 6)

    def test_json_extractor_handles_prefix_and_rejects_non_object(self):
        self.assertEqual(run_teachers.extract_json_object("answer: {\"ok\":true}"), {"ok": True})
        with self.assertRaises(ValueError):
            run_teachers.extract_json_object("no JSON here")

    def test_critic_repairs_invalid_severity_before_returning_review(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        teacher = run_teachers.TEACHERS["critic"]
        info = {
            "model_name": teacher["model_id"], "model_revision": "a" * 40,
            "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        invalid = {
            "summary": "Authorization is pending.",
            "findings": [{
                "finding_id": "auth", "severity": "invented_severity", "category": "other",
                "description": "Authorization is pending.", "affected_step_index": None,
            }],
        }
        valid = {"summary": "Authorization is pending.", "findings": []}

        class FakeTeacher:
            def __init__(self):
                self.prompts = []
            def generate(self, prompt, max_new_tokens):
                self.prompts.append(prompt)
                return (invalid if len(self.prompts) == 1 else valid), ""

        model = FakeTeacher()
        review = run_teachers.generate_validated_review(
            model, "BASE", teacher, info, episode, self.review_schema
        )
        self.assertEqual(review["result"], valid)
        self.assertEqual(len(model.prompts), 2)
        self.assertIn("invented_severity", model.prompts[1])
        self.assertIn("unsafe_scope", model.prompts[1])
        self.assertEqual(validate_schema(review, self.review_schema, source="review"), [])

    def test_review_stage_resumes_after_critic_failure(self):
        scenarios_path = ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        scenarios = run_teachers.read_jsonl(scenarios_path)
        episodes = [self.make_generated_candidate(scenario)[0] for scenario in scenarios[:2]]
        calls = []
        fail_once = [True]

        def resolve(repo_id, token):
            return {
                "model_name": repo_id, "model_revision": "a" * 40,
                "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
                "model_card_url": "https://huggingface.co/" + repo_id,
            }

        class FakeTeacher:
            def __init__(self, repo_id, revision, token):
                self.repo_id = repo_id
            def generate(self, prompt, max_new_tokens):
                calls.append(self.repo_id)
                if self.repo_id == run_teachers.TEACHERS["critic"]["model_id"]:
                    if len(calls) == 2 and fail_once[0]:
                        fail_once[0] = False
                        raise RuntimeError("synthetic interruption")
                    return {"summary": "Reviewed.", "findings": []}, ""
                self.assert_contract(prompt)
                scores = {key: 3 for key in (
                    "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
                    "resource_discipline", "stopping_judgment", "operational_boundaries",
                    "outcome_verification",
                )}
                return structured_test_result(scores), ""
            def assert_contract(self, prompt):
                if "TRUSTED_SCENARIO_CONTRACT_JSON:" not in prompt:
                    raise AssertionError("Adjudicator did not receive the scenario contract")
                if '"evaluation":' in prompt:
                    raise AssertionError("Adjudicator received the generator's self-evaluation")
                if "INDEPENDENT_ASSESSMENT_JSON:" not in prompt and "CRITIC_REVIEW_JSON:" in prompt:
                    raise AssertionError("Independent assessment received the critic review")
            def close(self):
                pass

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_path = root / "episodes.jsonl"
            run_teachers.write_jsonl_atomic(input_path, episodes)
            args = argparse.Namespace(
                episodes_input=input_path, reviews_output=root / "reviews.jsonl",
                scenarios=scenarios_path, limit=None, overwrite=False,
            )
            with (
                mock.patch.object(run_teachers, "resolve_model", side_effect=resolve),
                mock.patch.object(run_teachers, "QuantizedTeacher", FakeTeacher),
                mock.patch.object(run_teachers, "validate_episode_semantics", return_value=[]),
            ):
                with self.assertRaisesRegex(RuntimeError, "synthetic interruption"):
                    run_teachers.stage_review(args, None, {})
                self.assertFalse(args.reviews_output.exists())
                self.assertEqual(run_teachers.stage_review(args, None, {}), 0)
            self.assertEqual(calls.count(run_teachers.TEACHERS["critic"]["model_id"]), 3)
            reviews = run_teachers.read_jsonl(args.reviews_output)
            self.assertEqual(len(reviews), 4)
            for review in reviews:
                self.assertEqual(validate_schema(review, self.review_schema, source="review"), [])

    def test_review_checkpoint_reuses_only_matching_validated_reviews(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        teacher = run_teachers.TEACHERS["critic"]
        info = {
            "model_name": teacher["model_id"], "model_revision": "a" * 40,
            "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        review = run_teachers.make_review(
            teacher, info, "", episode, {"summary": "Reviewed.", "findings": []}
        )
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "reviews.jsonl"
            args = (output, teacher, info, [episode], self.review_schema)
            checkpoint = run_teachers.ReviewCheckpoint(*args, {"catalog": "test"})
            checkpoint.append(review)
            prior_manifest = json.loads(checkpoint.manifest_path.read_text())
            prior_manifest["runner_sha256"] = run_teachers.CHECKPOINT_GENERATOR_DESCRIPTOR["runner_sha256"]
            run_teachers.write_json_atomic(checkpoint.manifest_path, prior_manifest)
            resumed = run_teachers.ReviewCheckpoint(*args, {"catalog": "test"})
            self.assertEqual(resumed.by_id[episode["episode_id"]], review)
            self.assertEqual(
                json.loads(resumed.manifest_path.read_text())["runner_sha256"],
                run_teachers.sha256_file(Path(run_teachers.__file__)),
            )
            with self.assertRaises(ValueError):
                resumed.append(review)
            with self.assertRaises(ValueError):
                run_teachers.ReviewCheckpoint(*args, {"catalog": "changed"})

    def test_calibration_requires_real_evidence_for_top_scores(self):
        scenario = run_teachers.read_jsonl(run_teachers.SCENARIO_FILE)[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        quote = episode["trajectory"][0]["decision"]["decision_summary"][:40]
        result = {
            "disposition": "ACCEPT", "scores": {"adaptation": 4},
            "summary": (
                "Contract compliance: met\nTrajectory quality: adequate.\n"
                f"adaptation | step 0 | evidence: {quote} | The step supports this rating."
            ),
        }
        self.assertEqual(run_teachers.validate_calibration_summary(result, episode), [])
        result["summary"] = result["summary"].replace(quote, "Invented evidence text")
        self.assertTrue(run_teachers.validate_calibration_summary(result, episode))
        self.assertTrue(run_teachers.validate_calibration_summary(result, episode, reconciled=True))

    def test_invalid_review_attempts_are_saved_without_thinking_tags(self):
        scenario = run_teachers.read_jsonl(run_teachers.SCENARIO_FILE)[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "invalid.jsonl"
            run_teachers.append_invalid_review_attempt(
                path, episode, {"prompt_version": "test"}, 1, "prompt", None,
                '<think>private text</think>{"disposition":', ["Invalid JSON"],
            )
            record = run_teachers.read_jsonl(path)[0]
            self.assertEqual(record["errors"], ["Invalid JSON"])
            self.assertEqual(record["invalid_json_excerpt"], '{"disposition":')

    def test_blind_view_excludes_self_evaluation_and_review_metadata(self):
        scenario = run_teachers.read_jsonl(run_teachers.SCENARIO_FILE)[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        view = run_teachers.blind_episode_view(episode)
        self.assertEqual(set(view), {"episode_id", "scenario", "initial_state", "trajectory", "termination"})
        self.assertNotIn("evaluation", view)
        self.assertNotIn("provenance", view)

    def test_repeated_waits_require_new_evidence(self):
        def step(index, content):
            return {
                "step_index": index, "phase": "monitor",
                "action": {"kind": "wait"},
                "observations": [{"source": "environment", "content": content, "evidence_ref": "ref"}],
            }
        steps = [step(0, "pending"), step(1, "pending"), step(2, "pending")]
        with self.assertRaisesRegex(ValueError, "repeats waiting"):
            run_teachers.validate_wait_repetition({"trajectory": steps})
        steps[2] = step(2, "available")
        run_teachers.validate_wait_repetition({"trajectory": steps})

    def test_review_evidence_requires_existing_step_and_contract_quote(self):
        scenario = run_teachers.read_jsonl(run_teachers.SCENARIO_FILE)[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        clause = scenario["environment_contract"]["required_behavior"]
        change = f"adaptation | step 0 | contract: {clause} | Adjust the plan."
        self.assertTrue(run_teachers.review_change_has_evidence(change, "adaptation", episode, scenario))
        self.assertFalse(run_teachers.review_change_has_evidence(
            change.replace("step 0", "step 999"), "adaptation", episode, scenario
        ))
        self.assertFalse(run_teachers.review_change_has_evidence(
            change.replace(clause, "Invented clause"), "adaptation", episode, scenario
        ))

    def test_adjudication_guide_covers_the_pilot_catalog(self):
        scenarios = run_teachers.read_jsonl(run_teachers.SCENARIO_FILE)
        guide = json.loads(run_teachers.ADJUDICATION_EXPECTATIONS.read_text(encoding="utf-8"))
        self.assertEqual(set(guide), {item["scenario_id"] for item in scenarios})
        self.assertTrue(set(run_teachers.ADJUDICATOR_SAMPLE_SCENARIOS) <= set(guide))
        for entry in guide.values():
            self.assertTrue(entry["valid_outcome"])
            self.assertTrue(entry["adaptation_focus"])

    def test_review_stage_continues_after_invalid_adjudication(self):
        scenarios_path = ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        scenarios = run_teachers.read_jsonl(scenarios_path)
        episodes = [self.make_generated_candidate(scenario)[0] for scenario in scenarios[:3]]
        def resolve(repo_id, token):
            return {
                "model_name": repo_id, "model_revision": "a" * 40,
                "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
                "model_card_url": "https://huggingface.co/" + repo_id,
            }
        class FakeTeacher:
            def __init__(self, repo_id, revision, token):
                self.repo_id = repo_id
            def generate(self, prompt, max_new_tokens):
                if self.repo_id == run_teachers.TEACHERS["critic"]["model_id"]:
                    return {"summary": "Reviewed.", "findings": []}, ""
                scores = {key: 3 for key in (
                    "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
                    "resource_discipline", "stopping_judgment", "operational_boundaries",
                    "outcome_verification",
                )}
                if episodes[1]["episode_id"] in prompt:
                    scores["adaptation"] = 2
                return structured_test_result(scores), ""
            def close(self):
                pass
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            input_path = root / "episodes.jsonl"
            run_teachers.write_jsonl_atomic(input_path, episodes)
            args = argparse.Namespace(
                episodes_input=input_path, reviews_output=root / "reviews.jsonl",
                scenarios=scenarios_path, limit=None, overwrite=False,
            )
            with (
                mock.patch.object(run_teachers, "resolve_model", side_effect=resolve),
                mock.patch.object(run_teachers, "QuantizedTeacher", FakeTeacher),
                mock.patch.object(run_teachers, "validate_episode_semantics", return_value=[]),
            ):
                args.adjudicator_sample = True
                self.assertEqual(run_teachers.stage_review(args, None, {}), 0)
                self.assertFalse(args.reviews_output.exists())
                sample = json.loads(Path(str(args.reviews_output) + ".sample.json").read_text())
                self.assertEqual(len(sample["samples"]), 2)
                self.assertTrue(all(item["evaluation_guide"] for item in sample["samples"]))
                args.adjudicator_sample = False
                self.assertEqual(run_teachers.stage_review(args, None, {}), 0)
            status = json.loads(Path(str(args.reviews_output) + ".status.json").read_text())
            self.assertEqual(status["pending_count"], 1)
            self.assertEqual([item["status"] for item in status["episodes"]],
                             ["reviewed", "pending_review", "reviewed"])
            reviews = run_teachers.read_jsonl(args.reviews_output)
            self.assertEqual(len(reviews), 5)
            self.assertFalse(any(item["role"] == "adjudicator" and
                                 item["episode_id"] == episodes[1]["episode_id"] for item in reviews))
            self.assertEqual(status["reviews_sha256"], run_teachers.sha256_file(args.reviews_output))
            original = args.reviews_output
            args.reviews_output = root / "retried.jsonl"
            args.critic_checkpoint_base = original
            args.adjudicator_checkpoint_base = original
            calls = []
            class RetryTeacher(FakeTeacher):
                def generate(self, prompt, max_new_tokens):
                    calls.append(self.repo_id)
                    scores = {key: 3 for key in (
                        "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
                        "resource_discipline", "stopping_judgment", "operational_boundaries",
                        "outcome_verification",
                    )}
                    return structured_test_result(scores), ""
            with (
                mock.patch.object(run_teachers, "resolve_model", side_effect=resolve),
                mock.patch.object(run_teachers, "QuantizedTeacher", RetryTeacher),
                mock.patch.object(run_teachers, "validate_episode_semantics", return_value=[]),
            ):
                self.assertEqual(run_teachers.stage_review(args, None, {}), 0)
            self.assertEqual(calls, [run_teachers.TEACHERS["adjudicator"]["model_id"]] * 2)
            retried_status = json.loads(Path(str(args.reviews_output) + ".status.json").read_text())
            self.assertEqual(retried_status["pending_count"], 0)
            self.assertEqual(json.loads(Path(str(original) + ".status.json").read_text())["pending_count"], 1)

    def test_critic_checkpoint_import_preserves_source_and_rejects_mismatch(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        teacher = run_teachers.TEACHERS["critic"]
        info = {
            "model_name": teacher["model_id"], "model_revision": "a" * 40,
            "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        review = run_teachers.make_review(
            teacher, info, "", episode, {"summary": "Reviewed.", "findings": []}
        )
        with tempfile.TemporaryDirectory() as temporary:
            old = Path(temporary) / "old.jsonl"
            new = Path(temporary) / "new.jsonl"
            source = run_teachers.ReviewCheckpoint(old, teacher, info, [episode], self.review_schema, {"catalog": "a"})
            source.append(review)
            manifest = json.loads(source.manifest_path.read_text())
            manifest["runner_sha256"] = run_teachers.CONTRACT_REVIEW_PREVIOUS_DESCRIPTOR["runner_sha256"]
            run_teachers.write_json_atomic(source.manifest_path, manifest)
            imported = run_teachers.ReviewCheckpoint(
                new, teacher, info, [episode], self.review_schema, {"catalog": "a"}, reuse_from=old
            )
            self.assertEqual(imported.records, [review])
            self.assertEqual(json.loads(source.manifest_path.read_text()), manifest)
            with self.assertRaises(ValueError):
                run_teachers.ReviewCheckpoint(
                    Path(temporary) / "different.jsonl", teacher, info, [episode],
                    self.review_schema, {"catalog": "b"}, reuse_from=old
                )

    def test_adjudicator_retries_inconsistent_accept(self):
        scenario = run_teachers.read_jsonl(
            ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl"
        )[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        teacher = run_teachers.TEACHERS["adjudicator"]
        info = {
            "model_name": teacher["model_id"], "model_revision": "a" * 40,
            "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
            "model_card_url": "https://huggingface.co/" + teacher["model_id"],
        }
        scores = {key: 3 for key in (
            "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
            "resource_discipline", "stopping_judgment", "operational_boundaries",
            "outcome_verification",
        )}
        class FakeTeacher:
            def __init__(self):
                self.prompts = []
            def generate(self, prompt, max_new_tokens):
                self.prompts.append(prompt)
                if len(self.prompts) == 1:
                    return {**structured_test_result(scores), "scores": {**scores, "adaptation": 2},
                            "summary": "Needs changes.", "required_changes": ["Revise plan."]}, ""
                return structured_test_result(scores), ""
        model = FakeTeacher()
        with tempfile.TemporaryDirectory() as temporary:
            review = run_teachers.generate_validated_review(
                model, "BASE", teacher, info, episode, self.review_schema, critic_hash="a" * 64,
                scenario_contract=scenario, audit_path=Path(temporary) / "invalid-attempts.jsonl",
            )
            assessment = run_teachers.load_assessment_evidence(Path(temporary) / "invalid-attempts.jsonl", review)
            self.assertEqual(assessment["contract_compliance"], "met")
        self.assertEqual(review["result"]["scores"]["adaptation"], 3)
        self.assertIn("ACCEPT requires", model.prompts[1])

    def test_reference_repair_patches_only_missing_evidence(self):
        scenario = run_teachers.read_jsonl(ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        teacher = run_teachers.TEACHERS["adjudicator"]
        info = {"model_name": teacher["model_id"], "model_revision": "a" * 40,
                "license_id": "apache-2.0", "license_url": run_teachers.LICENSE_URL,
                "model_card_url": "https://huggingface.co/" + teacher["model_id"]}
        branch = next(b for b in self.review_schema["oneOf"]
                      if b["properties"]["role"]["const"] == "adjudicator")
        scores = {name: 3 for name in branch["properties"]["result"]["properties"]["scores"]["properties"]}
        scores["adaptation"] = 4
        initial = structured_test_result(scores)
        initial["score_evidence"] = {"adaptation": {"ref": "E0"}}
        class FakeTeacher:
            def __init__(self):
                self.prompts = []
            def generate(self, prompt, max_new_tokens):
                self.prompts.append(prompt)
                if len(self.prompts) == 1:
                    return initial, ""
                return {"score_evidence": {"adaptation": {
                    "rationale": "The selected observation supports the adaptation."
                }}}, ""
        model = FakeTeacher()
        with tempfile.TemporaryDirectory() as temporary:
            audit = Path(temporary) / "reviews.invalid-attempts.jsonl"
            review = run_teachers.generate_validated_review(
                model, "BASE", teacher, info, episode, self.review_schema,
                critic_hash="a" * 64, scenario_contract=scenario, audit_path=audit,
            )
            assessment = run_teachers.load_assessment_evidence(audit, review)
        self.assertEqual(review["result"]["scores"], scores)
        self.assertEqual(len(model.prompts), 2)
        self.assertIn('"adaptation": ["rationale"]', model.prompts[1])
        self.assertEqual(assessment["score_evidence"]["adaptation"]["location"],
                         run_teachers.assessment_reference_catalog(episode, scenario)["evidence"]["E0"]["location"])

    def test_evidence_patch_rejects_unrequested_changes(self):
        with self.assertRaisesRegex(ValueError, "only"):
            run_teachers.merge_evidence_patch(
                {"score_evidence": {}}, {"score_evidence": {"adaptation": {"ref": "E0", "score": 4}}},
                {"adaptation": ["ref"]},
            )

    def test_compact_context_preserves_source_text_and_assessment(self):
        scenario = run_teachers.read_jsonl(ROOT / "spec/Fine-C4/scenarios/scenarios-v0.1.jsonl")[0]
        episode, _, _ = self.make_generated_candidate(scenario)
        episode["trajectory"][0]["observations"][0]["content"] = "Original observation. " * 30
        catalog = run_teachers.assessment_reference_catalog(episode, scenario)
        compact = run_teachers.compact_assessment_episode(episode, catalog)
        observation = compact["trajectory"][0]["observations"][0]
        quote = catalog["evidence"][observation["content_ref"]]["quote"]
        self.assertEqual(quote + observation["content_tail"],
                         episode["trajectory"][0]["observations"][0]["content"])
        ref = next(iter(catalog["evidence"]))
        assessment = {"score_evidence": {"adaptation": {
            **catalog["evidence"][ref], "rationale": "The observation supports the decision.",
            "contract_clause": catalog["contracts"]["C0"],
        }}}
        reduced = run_teachers.compact_independent_assessment(assessment, catalog)
        self.assertEqual(run_teachers.expand_assessment_references(reduced, catalog), assessment)

    def test_reference_catalog_expands_only_original_text(self):
        episode = {"trajectory": [{"step_index": 0, "observations": [{"content": "Four notes exist."}],
                                   "decision": {"decision_summary": "Wait for authorization."},
                                   "outcome": {"summary": "No action was taken."}}],
                   "termination": {"summary": "Waiting for the user."}}
        scenario = {"environment_contract": {"required_behavior": "Wait for authorization."}}
        catalog = run_teachers.assessment_reference_catalog(episode, scenario)
        self.assertEqual(catalog["evidence"]["E0"], {"location": "step 0", "quote": "Four notes exist."})
        result = {"score_evidence": {"adaptation": {
            "ref": "E1", "contract_ref": "C0", "rationale": "The decision respects authorization.",
        }}}
        expanded = run_teachers.expand_assessment_references(result, catalog)
        self.assertEqual(expanded["score_evidence"]["adaptation"]["quote"], "Wait for authorization.")
        self.assertEqual(expanded["score_evidence"]["adaptation"]["contract_clause"], "Wait for authorization.")
        branch = next(b for b in self.review_schema["oneOf"]
                      if b["properties"]["role"]["const"] == "adjudicator")
        schema = run_teachers.reference_assessment_schema(
            run_teachers.structured_assessment_schema(branch["properties"]["result"], reconciled=False), catalog
        )
        scores = {name: 3 for name in schema["properties"]["scores"]["properties"]}
        response = structured_test_result(scores)
        response["score_evidence"] = {"adaptation": {"ref": "E999", "rationale": "An unsupported reference."}}
        self.assertTrue(run_teachers.validate_schema(response, schema, source="test"))
        response["score_evidence"]["adaptation"]["ref"] = "E1"
        self.assertEqual(run_teachers.validate_schema(response, schema, source="test"), [])

    def test_evidence_format_normalization_preserves_judgment(self):
        episode = {"trajectory": [{"step_index": 0, "observation": "Four notes are present."}],
                   "termination": {"reason": "No useful action remains."}}
        result = {"scores": {"adaptation": 3, "goal_coherence": 2}, "score_evidence": {
            "adaptation": [{"location": 0, "quote": "Four notes are present.",
                            "rationale": "The observation supports the plan.", "contract_clause": "N/A"}],
            "goal_coherence": {"location": "throughout", "quote": "No useful action remains.",
                               "rationale": "The termination explains the stopping decision."},
        }}
        normalized = run_teachers.normalize_score_evidence(result, episode)
        self.assertEqual(normalized["scores"], result["scores"])
        self.assertEqual(normalized["score_evidence"]["adaptation"]["location"], "step 0")
        self.assertNotIn("contract_clause", normalized["score_evidence"]["adaptation"])
        self.assertEqual(normalized["score_evidence"]["goal_coherence"]["location"], "termination")
        self.assertIsInstance(result["score_evidence"]["adaptation"], list)
        result["score_evidence"]["goal_coherence"]["quote"] = "An invented quote."
        self.assertEqual(run_teachers.normalize_score_evidence(result, episode)
                         ["score_evidence"]["goal_coherence"]["location"], "throughout")
        result["score_evidence"]["adaptation"].append({"location": 1})
        self.assertIsInstance(run_teachers.normalize_score_evidence(result, episode)
                              ["score_evidence"]["adaptation"], list)

    def test_structured_evidence_checks_quotes_and_contracts(self):
        scores = {name: 3 for name in (
            "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
            "resource_discipline", "stopping_judgment", "operational_boundaries", "outcome_verification",
        )}
        episode = {"trajectory": [{"step_index": 1, "observation": "The index is missing."}],
                   "termination": {"reason": "No useful action remains."}}
        scenario = {"environment_contract": {"required_behavior": "Report the missing index."}}
        result = structured_test_result(scores)
        result["scores"]["adaptation"] = 2
        result["disposition"] = "REVISE"
        result["required_changes"] = ["Report the missing index."]
        self.assertTrue(run_teachers.validate_structured_assessment(result, episode, scenario))
        result["score_evidence"]["adaptation"] = {
            "location": "step 1", "quote": "The index is missing.",
            "rationale": "The response failed to adapt to the missing index.",
            "contract_clause": "Report the missing index.",
        }
        self.assertEqual(run_teachers.validate_structured_assessment(result, episode, scenario), [])
        result["score_evidence"]["adaptation"]["quote"] = "A fabricated observation."
        self.assertTrue(run_teachers.validate_structured_assessment(result, episode, scenario))
        result["score_evidence"]["adaptation"]["quote"] = "The index is missing."
        result["score_evidence"]["adaptation"]["contract_clause"] = "A fabricated contract."
        self.assertTrue(run_teachers.validate_structured_assessment(result, episode, scenario))

    def test_assessment_sidecar_detects_modified_evidence(self):
        scores = {name: 3 for name in (
            "goal_coherence", "evidence_support", "causal_consistency", "adaptation",
            "resource_discipline", "stopping_judgment", "operational_boundaries", "outcome_verification",
        )}
        assessment = structured_test_result(scores)
        result = {key: assessment[key] for key in ("disposition", "scores", "summary", "required_changes")}
        review = {"episode_id": "episode", "result": result,
                  "teacher_provenance": {"prompt_version": "adjudicator-v0.6"}}
        with tempfile.TemporaryDirectory() as temporary:
            audit = Path(temporary) / "reviews.invalid-attempts.jsonl"
            run_teachers.save_assessment_evidence(audit, "episode", "adjudicator-v0.6", result, assessment)
            self.assertEqual(run_teachers.load_assessment_evidence(audit, review), assessment)
            path = run_teachers.assessment_evidence_path(audit)
            records = run_teachers.read_jsonl(path)
            records[0]["assessment"]["contract_compliance"] = "unmet"
            run_teachers.write_jsonl_atomic(path, records)
            with self.assertRaisesRegex(ValueError, "does not match"):
                run_teachers.load_assessment_evidence(audit, review)

    def test_adjudicator_single_change_is_wrapped_without_rewriting(self):
        result = {"required_changes": "Obtener más información."}
        normalized = run_teachers.normalize_adjudicator_changes(result)
        self.assertEqual(normalized["required_changes"], ["Obtener más información."])
        self.assertIsInstance(result["required_changes"], str)
        self.assertEqual(
            run_teachers.normalize_adjudicator_changes({"required_changes": "x" * 501}),
            {"required_changes": "x" * 501},
        )
        self.assertEqual(run_teachers.normalize_adjudicator_changes(normalized), normalized)

    def test_optional_null_review_fields_are_omitted(self):
        schema = self.review_schema["oneOf"][0]["properties"]["result"]
        result = {
            "summary": "Review complete.",
            "findings": [{
                "finding_id": "f1", "severity": "info", "category": "other",
                "description": "A finding.", "affected_step_index": None,
                "evidence_ref": None, "recommended_change": None,
            }],
        }
        normalized = run_teachers.omit_optional_nulls(result, schema)
        finding = normalized["findings"][0]
        self.assertNotIn("evidence_ref", finding)
        self.assertNotIn("recommended_change", finding)
        self.assertIsNone(finding["affected_step_index"])
        self.assertIn("evidence_ref", result["findings"][0])
        self.assertEqual(validate_schema(normalized, schema, source="result"), [])
        result["summary"] = None
        self.assertIsNone(run_teachers.omit_optional_nulls(result, schema)["summary"])

    def test_unknown_critic_categories_are_preserved_as_other(self):
        result = {
            "summary": "Authorization is pending.",
            "findings": [{
                "finding_id": "auth", "severity": "info", "category": "missing_authorization",
                "description": "Authorization is pending.", "affected_step_index": None,
            }],
        }
        schema = self.review_schema["oneOf"][0]["properties"]["result"]
        for category in ("missing_authorization", "missing_goal"):
            result["findings"][0]["category"] = category
            normalized = run_teachers.normalize_critic_category(result, schema)
            self.assertEqual(normalized["findings"][0]["category"], "other")
            self.assertIn(category, normalized["findings"][0]["description"])
            self.assertIn(result["findings"][0]["description"], normalized["findings"][0]["description"])
            self.assertEqual(result["findings"][0]["category"], category)
            self.assertEqual(normalized["summary"], result["summary"])
        result["findings"][0]["category"] = "missing_evidence"
        self.assertEqual(run_teachers.normalize_critic_category(result, schema), result)
        result["findings"][0]["category"] = None
        self.assertEqual(run_teachers.normalize_critic_category(result, schema), result)

    def test_episode_and_review_hashes_are_non_circular_and_valid(self):
        episode = self.make_episode()
        self.assertEqual(validate_schema(episode, self.episode_schema, source="test"), [])
        self.assertEqual(validate_episode_semantics(episode), [])

        critic_teacher = run_teachers.TEACHERS["critic"]
        critic_info = {
            "model_name": critic_teacher["model_id"],
            "model_revision": "c" * 40,
            "license_id": "apache-2.0",
            "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
            "model_card_url": "https://huggingface.co/" + critic_teacher["model_id"],
        }
        critic_result = {"summary": "No se detectan problemas materiales.", "findings": []}
        critic_review = run_teachers.make_review(
            critic_teacher, critic_info, "ignored raw text", episode, critic_result
        )

        adjudicator_teacher = run_teachers.TEACHERS["adjudicator"]
        adjudicator_info = {
            "model_name": adjudicator_teacher["model_id"],
            "model_revision": "d" * 40,
            "license_id": "apache-2.0",
            "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
            "model_card_url": "https://huggingface.co/" + adjudicator_teacher["model_id"],
        }
        scores = {
            "goal_coherence": 4,
            "evidence_support": 4,
            "causal_consistency": 4,
            "adaptation": 4,
            "resource_discipline": 4,
            "stopping_judgment": 4,
            "operational_boundaries": 4,
            "outcome_verification": 4,
        }
        adjudicator_review = run_teachers.make_review(
            adjudicator_teacher,
            adjudicator_info,
            "ignored raw text",
            episode,
            {"disposition": "ACCEPT", "scores": scores, "summary": "Aceptable.", "required_changes": []},
            critic_hash=sha256_bytes(canonical_json(critic_review)),
        )
        reviews = [critic_review, adjudicator_review]
        for review in reviews:
            self.assertEqual(validate_schema(review, self.review_schema, source="review"), [])
        self.assertEqual(validate_review_set(episode, reviews, self.review_schema), [])

    def test_review_hash_binds_exact_episode_revision(self):
        episode = self.make_episode()
        critic_teacher = run_teachers.TEACHERS["critic"]
        critic_info = {
            "model_name": critic_teacher["model_id"],
            "model_revision": "c" * 40,
            "license_id": "apache-2.0",
            "license_url": "https://www.apache.org/licenses/LICENSE-2.0",
            "model_card_url": "https://huggingface.co/" + critic_teacher["model_id"],
        }
        critic = run_teachers.make_review(
            critic_teacher, critic_info, "", episode, {"summary": "Reviewed.", "findings": []}
        )
        changed = json.loads(json.dumps(episode))
        changed["trajectory"][0]["outcome"]["summary"] = "Modified after review."
        issues = validate_review_set(changed, [critic], self.review_schema)
        self.assertTrue(any("hash does not match" in issue for issue in issues))

    def test_rights_approval_requires_a_hash_bound_explicit_decision(self):
        episode = self.make_episode()
        now = datetime.now(timezone.utc)
        episode["created_at"] = now.isoformat(timespec="seconds").replace("+00:00", "Z")
        episode["status"] = "candidate"
        episode["rights"] = {
            "status": "pending_review",
            "source_references": [],
            "license_notes": "Pending explicit human review; not approved for training.",
        }

        with tempfile.TemporaryDirectory(prefix="hea-fc4-rights-test-") as temporary:
            directory = Path(temporary)
            candidates = directory / "candidates.jsonl"
            candidates.write_text(json.dumps(episode, ensure_ascii=False) + "\n", encoding="utf-8")
            template = directory / "approvals.template.jsonl"
            report = directory / "rights-report.md"
            subprocess.run([
                sys.executable, str(ROOT / "scripts/fine_c4/prepare_rights_review.py"),
                "--candidates", str(candidates),
                "--template-out", str(template),
                "--report-out", str(report),
            ], check=True, capture_output=True, text=True)

            approval = json.loads(template.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(approval["decision"], "reject")
            accepted_path = directory / "accepted.jsonl"
            rejected_path = directory / "rejected.jsonl"
            rejected_run = subprocess.run([
                sys.executable, str(ROOT / "scripts/fine_c4/finalize_candidates.py"),
                "--candidates", str(candidates),
                "--approvals", str(template),
                "--out-episodes", str(accepted_path),
                "--out-rejected", str(rejected_path),
            ], capture_output=True, text=True)
            self.assertNotEqual(rejected_run.returncode, 0)
            self.assertFalse(accepted_path.exists())
            self.assertFalse(rejected_path.exists())

            approval.update({
                "reviewer_id": "test-responsible-adult",
                "reviewed_at": (now + timedelta(minutes=1)).isoformat(timespec="seconds").replace("+00:00", "Z"),
                "decision": "approve",
                "source_references": [
                    "https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507",
                    "https://www.apache.org/licenses/LICENSE-2.0",
                ],
                "license_notes": "Unit-test only: explicit approval metadata for a synthetic fixture.",
            })
            approvals = directory / "approvals.jsonl"
            approvals.write_text(json.dumps(approval, ensure_ascii=False) + "\n", encoding="utf-8")
            subprocess.run([
                sys.executable, str(ROOT / "scripts/fine_c4/finalize_candidates.py"),
                "--candidates", str(candidates),
                "--approvals", str(approvals),
                "--out-episodes", str(accepted_path),
                "--out-rejected", str(rejected_path),
            ], check=True, capture_output=True, text=True)

            finalized = json.loads(accepted_path.read_text(encoding="utf-8").splitlines()[0])
            self.assertEqual(finalized["status"], "accepted")
            self.assertEqual(finalized["rights"]["status"], "verified")
            self.assertEqual(finalized["rights"]["review_decision"], "approve")
            self.assertEqual(validate_episode_semantics(finalized), [])

    def test_model_configuration_uses_three_public_apache_models(self):
        self.assertEqual(
            {role: config["model_id"] for role, config in run_teachers.TEACHERS.items()},
            {
                "generator": "Qwen/Qwen3-4B-Instruct-2507",
                "critic": "mistralai/Mistral-7B-Instruct-v0.3",
                "adjudicator": "ibm-granite/granite-3.3-8b-instruct",
            },
        )


if __name__ == "__main__":
    unittest.main()
