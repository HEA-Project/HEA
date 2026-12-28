"""Unit tests for EFES I1 profile contracts; synthetic data only."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import os
import subprocess
import sys
import unittest

from hea.efes import (
    ConditionEvaluation as PublicConditionEvaluation,
    ConditionOperator as PublicConditionOperator,
    EmotionProfile as PublicEmotionProfile,
    EvidencePolicy as PublicEvidencePolicy,
    ProfileDefinition as PublicProfileDefinition,
    ProfileMatch as PublicProfileMatch,
    ProfileConditionOperator as PublicProfileConditionOperator,
)
from hea.efes.core.motivation import ConditionOperator as MotivationConditionOperator
from hea.efes.core.contracts import (
    EFESContractError,
    EvidenceStatus,
    EventProvenance,
    NumericScale,
)
from hea.efes.core.profiles import (
    MAX_PROFILE_CATALOG_SIZE,
    ConditionEvaluation,
    ProfileConditionOperator as ConditionOperator,
    ConditionResultStatus,
    EmotionProfile,
    EvidencePolicy,
    ProfileCondition,
    ProfileContractError,
    ProfileDefinition,
    ProfileMatch,
    ProfileMatchStatus,
    validate_profile_catalog,
    validate_profile_definition,
    validate_profile_match,
)


NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)
SCALE = NumericScale(0.0, 1.0)


def make_condition(**overrides):
    values = {
        "condition_id": "condition:goal",
        "dimension": "goal_relevance",
        "operator": ConditionOperator.GREATER_OR_EQUAL,
        "expected": 0.5,
        "required": True,
        "scale": SCALE,
    }
    values.update(overrides)
    return ProfileCondition(**values)


def make_definition(**overrides):
    values = {
        "profile_id": "experimental.goal-progress",
        "name": "Experimental goal progress",
        "version": "1.0.0",
        "description": "Synthetic profile for contract verification.",
        "required_dimensions": ("goal_relevance",),
        "optional_dimensions": ("novelty",),
        "conditions": (
            make_condition(),
            make_condition(
                condition_id="condition:novelty",
                dimension="novelty",
                operator=ConditionOperator.IN,
                expected=("low", "medium"),
                required=False,
                scale=None,
            ),
        ),
        "valid_event_types": ("task.progress",),
        "component_template": {
            "components": {
                "kind": "appraisal-pattern",
                "label": "goal-progress",
            }
        },
        "created_by": "hea.tests",
        "evidence_policy": EvidencePolicy(
            allowed_statuses=(
                EvidenceStatus.OBSERVED,
                EvidenceStatus.DERIVED,
                EvidenceStatus.INFERRED,
            ),
            minimum_provenance_refs=1,
        ),
        "enabled": True,
        "reviewed_by": "hea.review",
        "foundation_refs": ("source:synthetic-spec",),
        "created_at": NOW,
    }
    values.update(overrides)
    return ProfileDefinition(**values)


def make_evaluation(**overrides):
    values = {
        "condition_id": "condition:goal",
        "dimension": "goal_relevance",
        "result": ConditionResultStatus.SATISFIED,
        "evidence_status": EvidenceStatus.DERIVED,
        "required": True,
        "source_refs": ("event:001", "appraisal:001"),
    }
    values.update(overrides)
    return ConditionEvaluation(**values)


def make_match(**overrides):
    values = {
        "match_id": "match:001",
        "profile_id": "experimental.goal-progress",
        "profile_version": "1.0.0",
        "event_id": "event:001",
        "appraisal_profile_id": "appraisal:001",
        "evaluated_at": NOW,
        "required_dimensions": ("goal_relevance",),
        "optional_dimensions": ("novelty",),
        "unknown_required_dimensions": (),
        "condition_results": (
            make_evaluation(),
            ConditionEvaluation(
                condition_id="condition:novelty",
                dimension="novelty",
                result=ConditionResultStatus.INDETERMINATE,
                evidence_status=EvidenceStatus.UNKNOWN,
                required=False,
            ),
        ),
        "coverage": 1.0,
        "match_status": ProfileMatchStatus.MATCH,
        "evidence_status": EvidenceStatus.DERIVED,
        "source_refs": ("event:001", "appraisal:001", "profile:001"),
        "provenance": EventProvenance(
            "efes.profile", "profile_match", ("event:001", "appraisal:001")
        ),
        "correlation_id": "correlation:001",
    }
    values.update(overrides)
    return ProfileMatch(**values)


class PublicAPITests(unittest.TestCase):
    def test_contracts_are_exported(self):
        self.assertIs(PublicProfileDefinition, ProfileDefinition)
        self.assertIs(PublicEmotionProfile, EmotionProfile)
        self.assertIs(PublicEmotionProfile, ProfileDefinition)
        self.assertIs(PublicEvidencePolicy, EvidencePolicy)
        self.assertIs(PublicConditionOperator, MotivationConditionOperator)
        self.assertIs(PublicProfileConditionOperator, ConditionOperator)
        self.assertIs(PublicConditionEvaluation, ConditionEvaluation)
        self.assertIs(PublicProfileMatch, ProfileMatch)

    def test_contract_import_does_not_load_legacy_engine(self):
        script = (
            "import importlib, sys; "
            "from hea.efes import ProfileDefinition; "
            "package = importlib.import_module('hea.efes'); "
            "assert ProfileDefinition is not None; "
            "assert 'hea.efes.engine' not in sys.modules"
        )
        completed = subprocess.run(
            [sys.executable, "-c", script],
            env=os.environ.copy(),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)


class ProfileConditionTests(unittest.TestCase):
    def test_numeric_condition_requires_declared_scale(self):
        with self.assertRaises(ProfileContractError):
            make_condition(scale=None)

    def test_numeric_condition_must_fit_scale(self):
        with self.assertRaises(ProfileContractError):
            make_condition(expected=1.1)

    def test_boolean_is_not_numeric(self):
        with self.assertRaises(ProfileContractError):
            make_condition(expected=True)

    def test_non_finite_numeric_value_is_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_condition(expected=math.nan)

    def test_ordering_operator_rejects_text(self):
        with self.assertRaises(ProfileContractError):
            make_condition(expected="high", scale=None)

    def test_equality_supports_categorical_values(self):
        condition = make_condition(
            operator=ConditionOperator.EQUALS,
            expected="environment",
            scale=None,
        )
        self.assertEqual(condition.expected, "environment")

    def test_equality_supports_bounded_structured_values(self):
        condition = make_condition(
            operator=ConditionOperator.EQUALS,
            expected={"kind": "progress", "flags": ["verified"]},
            scale=None,
        )
        with self.assertRaises(TypeError):
            condition.expected["new"] = "blocked"
        with self.assertRaises(AttributeError):
            condition.expected["flags"].append("blocked")

    def test_in_operator_supports_scalar_candidates(self):
        condition = make_condition(
            operator=ConditionOperator.IN,
            expected=("low", "medium"),
            scale=None,
        )
        self.assertEqual(condition.expected, ("low", "medium"))
        self.assertEqual(
            ProfileCondition.from_dict(condition.to_dict()),
            condition,
        )

    def test_in_operator_rejects_mixed_candidate_types(self):
        with self.assertRaises(ProfileContractError):
            make_condition(
                operator=ConditionOperator.IN,
                expected=("low", 1),
                scale=None,
            )

    def test_in_operator_rejects_empty_candidates(self):
        with self.assertRaises(ProfileContractError):
            make_condition(
                operator=ConditionOperator.IN,
                expected=(),
                scale=None,
            )

    def test_in_operator_numeric_candidates_require_scale(self):
        with self.assertRaises(ProfileContractError):
            make_condition(
                operator=ConditionOperator.IN,
                expected=(0.1, 0.5),
                scale=None,
            )

    def test_in_operator_numeric_candidates_must_fit_scale(self):
        with self.assertRaises(ProfileContractError):
            make_condition(
                operator=ConditionOperator.IN,
                expected=(0.1, 1.5),
                scale=SCALE,
            )

    def test_unknown_operator_is_rejected_during_deserialization(self):
        payload = make_condition().to_dict()
        payload["operator"] = "python_eval"
        with self.assertRaises(ProfileContractError):
            ProfileCondition.from_dict(payload)

    def test_unexpected_serialized_fields_are_rejected(self):
        payload = make_condition().to_dict()
        payload["callable"] = "builtins.eval"
        with self.assertRaises(ProfileContractError):
            ProfileCondition.from_dict(payload)


class EvidencePolicyTests(unittest.TestCase):
    def test_policy_rejects_unknown_status(self):
        with self.assertRaises(ProfileContractError):
            EvidencePolicy(allowed_statuses=(EvidenceStatus.UNKNOWN,))

    def test_policy_requires_at_least_one_status(self):
        with self.assertRaises(ProfileContractError):
            EvidencePolicy(allowed_statuses=())

    def test_policy_rejects_duplicate_statuses(self):
        with self.assertRaises(ProfileContractError):
            EvidencePolicy(
                allowed_statuses=(
                    EvidenceStatus.OBSERVED,
                    EvidenceStatus.OBSERVED,
                )
            )

    def test_policy_requires_positive_provenance_count(self):
        with self.assertRaises(ProfileContractError):
            EvidencePolicy(minimum_provenance_refs=0)

    def test_policy_round_trip(self):
        policy = EvidencePolicy()
        self.assertEqual(EvidencePolicy.from_dict(policy.to_dict()), policy)


class ProfileDefinitionTests(unittest.TestCase):
    def test_valid_definition_is_constructed(self):
        profile = make_definition()
        self.assertEqual(profile.profile_id, "experimental.goal-progress")
        self.assertEqual(len(profile.conditions), 2)
        self.assertEqual(profile.created_at, NOW)

    def test_emotion_profile_alias_is_same_contract(self):
        self.assertIs(EmotionProfile, ProfileDefinition)
        self.assertIsInstance(make_definition(), EmotionProfile)

    def test_definition_round_trip(self):
        profile = make_definition()
        restored = ProfileDefinition.from_dict(profile.to_dict())
        self.assertEqual(restored, profile)

    def test_definition_is_immutable(self):
        source = {"components": {"labels": ["goal", "progress"]}}
        profile = make_definition(component_template=source)
        source["components"]["labels"].append("changed")
        self.assertEqual(
            profile.component_template["components"]["labels"],
            ("goal", "progress"),
        )
        with self.assertRaises(TypeError):
            profile.component_template["components"]["new"] = "blocked"

    def test_empty_required_dimensions_are_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_definition(required_dimensions=())

    def test_required_and_optional_dimensions_must_be_disjoint(self):
        with self.assertRaises(ProfileContractError):
            make_definition(optional_dimensions=("goal_relevance",))

    def test_condition_must_reference_declared_dimension(self):
        with self.assertRaises(ProfileContractError):
            make_definition(
                conditions=(make_condition(dimension="unlisted_dimension"),)
            )

    def test_required_condition_must_target_required_dimension(self):
        with self.assertRaises(ProfileContractError):
            make_definition(
                required_dimensions=("goal_relevance",),
                optional_dimensions=("novelty",),
                conditions=(make_condition(dimension="novelty", required=True),),
            )

    def test_optional_condition_must_target_optional_dimension(self):
        with self.assertRaises(ProfileContractError):
            make_definition(
                conditions=(make_condition(required=False),)
            )

    def test_duplicate_condition_ids_are_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_definition(
                conditions=(make_condition(), make_condition())
            )

    def test_profile_requires_at_least_one_required_condition(self):
        with self.assertRaises(ProfileContractError):
            make_definition(
                conditions=(
                    make_condition(
                        dimension="novelty",
                        required=False,
                        operator=ConditionOperator.IN,
                        expected=("low", "medium"),
                        scale=None,
                    ),
                )
            )

    def test_empty_valid_event_types_are_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_definition(valid_event_types=())

    def test_component_template_must_be_non_empty_mapping(self):
        with self.assertRaises(ProfileContractError):
            make_definition(component_template={})

    def test_component_template_size_is_bounded(self):
        with self.assertRaises(ProfileContractError):
            make_definition(
                component_template={"text": "x" * 5_000}
            )

    def test_untrusted_template_keys_are_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_definition(component_template={"bad key": "value"})

    def test_enabled_must_be_boolean(self):
        with self.assertRaises(ProfileContractError):
            make_definition(enabled=1)

    def test_naive_creation_time_is_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_definition(created_at=datetime(2026, 12, 27, 12, 0))

    def test_unsupported_schema_version_is_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_definition(schema_version=2)

    def test_serialization_rejects_unknown_fields(self):
        payload = make_definition().to_dict()
        payload["dynamic_expression"] = "__import__('os').system('true')"
        with self.assertRaises(ProfileContractError):
            ProfileDefinition.from_dict(payload)

    def test_validator_accepts_object_and_serialized_mapping(self):
        profile = make_definition()
        self.assertIs(validate_profile_definition(profile), profile)
        self.assertEqual(validate_profile_definition(profile.to_dict()), profile)

    def test_validator_rejects_unrelated_objects(self):
        with self.assertRaises(ProfileContractError):
            validate_profile_definition(object())


class ConditionEvaluationTests(unittest.TestCase):
    def test_determinate_evaluation_requires_provenance(self):
        with self.assertRaises(ProfileContractError):
            make_evaluation(source_refs=())

    def test_indeterminate_evaluation_requires_unknown_status(self):
        with self.assertRaises(ProfileContractError):
            make_evaluation(
                result=ConditionResultStatus.INDETERMINATE,
                evidence_status=EvidenceStatus.DERIVED,
            )

    def test_unknown_status_cannot_be_determinate(self):
        with self.assertRaises(ProfileContractError):
            make_evaluation(evidence_status=EvidenceStatus.UNKNOWN)

    def test_round_trip(self):
        value = make_evaluation()
        self.assertEqual(ConditionEvaluation.from_dict(value.to_dict()), value)


class ProfileMatchTests(unittest.TestCase):
    def test_valid_match_is_constructed(self):
        match = make_match()
        self.assertEqual(match.match_status, ProfileMatchStatus.MATCH)
        self.assertEqual(match.coverage, 1.0)

    def test_match_round_trip(self):
        match = make_match()
        self.assertEqual(ProfileMatch.from_dict(match.to_dict()), match)

    def test_match_serialization_rejects_unexpected_fields(self):
        payload = make_match().to_dict()
        payload["raw_prompt"] = "must not be retained"
        with self.assertRaises(ProfileContractError):
            ProfileMatch.from_dict(payload)

    def test_unknown_required_dimension_forces_indeterminate(self):
        unknown_eval = ConditionEvaluation(
            condition_id="condition:goal",
            dimension="goal_relevance",
            result=ConditionResultStatus.INDETERMINATE,
            evidence_status=EvidenceStatus.UNKNOWN,
            required=True,
        )
        with self.assertRaises(ProfileContractError):
            make_match(
                unknown_required_dimensions=("goal_relevance",),
                condition_results=(unknown_eval,),
                coverage=0.0,
                match_status=ProfileMatchStatus.MATCH,
                evidence_status=EvidenceStatus.DERIVED,
            )

        result = make_match(
            unknown_required_dimensions=("goal_relevance",),
            condition_results=(unknown_eval,),
            coverage=0.0,
            match_status=ProfileMatchStatus.INDETERMINATE,
            evidence_status=EvidenceStatus.UNKNOWN,
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)

    def test_coverage_must_match_required_dimension_completeness(self):
        with self.assertRaises(ProfileContractError):
            make_match(coverage=0.5)

    def test_no_match_requires_a_failed_required_condition(self):
        with self.assertRaises(ProfileContractError):
            make_match(match_status=ProfileMatchStatus.NO_MATCH)

    def test_no_match_is_valid_for_failed_required_condition(self):
        result = make_match(
            condition_results=(
                make_evaluation(result=ConditionResultStatus.NOT_SATISFIED),
            ),
            match_status=ProfileMatchStatus.NO_MATCH,
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.NO_MATCH)

    def test_unknown_optional_condition_does_not_block_match(self):
        result = make_match()
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)
        self.assertEqual(result.evidence_status, EvidenceStatus.DERIVED)

    def test_mixed_unknown_and_failed_required_conditions_are_indeterminate(self):
        failure = make_evaluation(
            condition_id="condition:goal",
            result=ConditionResultStatus.NOT_SATISFIED,
        )
        unknown = ConditionEvaluation(
            condition_id="condition:novelty-required",
            dimension="novelty",
            result=ConditionResultStatus.INDETERMINATE,
            evidence_status=EvidenceStatus.UNKNOWN,
            required=True,
        )
        with self.assertRaises(ProfileContractError):
            make_match(
                required_dimensions=("goal_relevance", "novelty"),
                optional_dimensions=(),
                unknown_required_dimensions=("novelty",),
                condition_results=(failure, unknown),
                coverage=0.5,
                match_status=ProfileMatchStatus.NO_MATCH,
                evidence_status=EvidenceStatus.UNKNOWN,
            )

        result = make_match(
            required_dimensions=("goal_relevance", "novelty"),
            optional_dimensions=(),
            unknown_required_dimensions=("novelty",),
            condition_results=(failure, unknown),
            coverage=0.5,
            match_status=ProfileMatchStatus.INDETERMINATE,
            evidence_status=EvidenceStatus.UNKNOWN,
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)

    def test_evidence_status_preserves_least_certain_required_source(self):
        second = make_evaluation(
            condition_id="condition:novelty",
            dimension="novelty",
            evidence_status=EvidenceStatus.INFERRED,
        )
        with self.assertRaises(ProfileContractError):
            make_match(
                required_dimensions=("goal_relevance", "novelty"),
                optional_dimensions=(),
                condition_results=(make_evaluation(), second),
                evidence_status=EvidenceStatus.DERIVED,
            )
        result = make_match(
            required_dimensions=("goal_relevance", "novelty"),
            optional_dimensions=(),
            condition_results=(make_evaluation(), second),
            evidence_status=EvidenceStatus.INFERRED,
        )
        self.assertEqual(result.evidence_status, EvidenceStatus.INFERRED)

    def test_provenance_must_be_in_source_refs(self):
        with self.assertRaises(ProfileContractError):
            make_match(
                source_refs=("profile:001",),
                provenance=EventProvenance(
                    "efes.profile", "profile_match", ("missing:001",)
                ),
            )

    def test_provenance_must_be_typed(self):
        with self.assertRaises(ProfileContractError):
            make_match(provenance={"origin": "fake"})

    def test_duplicate_condition_results_are_rejected(self):
        with self.assertRaises(ProfileContractError):
            make_match(
                condition_results=(make_evaluation(), make_evaluation())
            )

    def test_confidence_is_optional_but_bounded(self):
        self.assertIsNone(make_match().confidence)
        self.assertEqual(make_match(confidence=0.4).confidence, 0.4)
        with self.assertRaises(ProfileContractError):
            make_match(confidence=1.1)

    def test_timestamp_must_be_timezone_aware(self):
        with self.assertRaises(ProfileContractError):
            make_match(evaluated_at=datetime(2026, 12, 27, 12, 0))

    def test_validator_accepts_object_and_serialized_mapping(self):
        match = make_match()
        self.assertIs(validate_profile_match(match), match)
        self.assertEqual(validate_profile_match(match.to_dict()), match)

    def test_validator_rejects_unrelated_objects(self):
        with self.assertRaises(ProfileContractError):
            validate_profile_match(object())


class CatalogTests(unittest.TestCase):
    def test_catalog_accepts_distinct_profile_versions(self):
        catalog = validate_profile_catalog(
            (
                make_definition(version="1.0.0"),
                make_definition(version="2.0.0"),
            )
        )
        self.assertEqual(len(catalog), 2)
        self.assertIsInstance(catalog, tuple)

    def test_catalog_rejects_duplicate_profile_id_and_version(self):
        profile = make_definition()
        with self.assertRaises(ProfileContractError):
            validate_profile_catalog((profile, profile))

    def test_catalog_rejects_non_profile_entries(self):
        with self.assertRaises(ProfileContractError):
            validate_profile_catalog((object(),))

    def test_catalog_has_a_hard_size_limit(self):
        catalog = [
            make_definition(
                profile_id=f"experimental.profile-{index}",
                version="1.0.0",
            )
            for index in range(MAX_PROFILE_CATALOG_SIZE + 1)
        ]
        with self.assertRaises(ProfileContractError):
            validate_profile_catalog(catalog)

    def test_catalog_rejects_non_sequence(self):
        with self.assertRaises(ProfileContractError):
            validate_profile_catalog("not-a-sequence")


if __name__ == "__main__":
    unittest.main()
