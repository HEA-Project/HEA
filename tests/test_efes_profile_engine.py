"""Unit tests for EFES I2 deterministic emotion-profile matching."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    EmotionProfileEngine as PublicEmotionProfileEngine,
    ProfileEngineCompatibilityError as PublicCompatibilityError,
    ProfileEngineInputError as PublicInputError,
)
from hea.efes.core.contracts import (
    AppraisalDimension,
    AppraisalProfile,
    EvidenceStatus,
    NumericScale,
)
from hea.efes.core.profile_engine import (
    PROFILE_ENGINE_ALGORITHM_VERSION,
    EmotionProfileEngine,
    ProfileEngineCompatibilityError,
    ProfileEngineInputError,
)
from hea.efes.core.profiles import (
    ConditionResultStatus,
    EvidencePolicy,
    ProfileCondition,
    ProfileConditionOperator,
    ProfileDefinition,
    ProfileMatch,
    ProfileMatchStatus,
)


NOW = datetime(2026, 12, 28, 14, 0, tzinfo=timezone.utc)
SCALE = NumericScale(0.0, 1.0)


def numeric_dimension(
    name: str = "goal_relevance",
    value: float = 0.8,
    *,
    status: EvidenceStatus = EvidenceStatus.DERIVED,
    refs: tuple[str, ...] = ("event:001", "source:evaluator"),
    scale: NumericScale = SCALE,
) -> AppraisalDimension:
    return AppraisalDimension(
        name=name,
        value=value,
        status=status,
        confidence=0.8 if status is not EvidenceStatus.UNKNOWN else None,
        provenance=refs,
        scale=scale,
    )


def categorical_dimension(
    name: str = "novelty",
    value: str = "medium",
    *,
    status: EvidenceStatus = EvidenceStatus.DERIVED,
    refs: tuple[str, ...] = ("event:001", "source:evaluator"),
) -> AppraisalDimension:
    return AppraisalDimension(
        name=name,
        value=value,
        status=status,
        confidence=0.8 if status is not EvidenceStatus.UNKNOWN else None,
        provenance=refs,
    )


def unknown_dimension(name: str = "goal_relevance") -> AppraisalDimension:
    return AppraisalDimension(
        name=name,
        value=None,
        status=EvidenceStatus.UNKNOWN,
        confidence=None,
        provenance=(),
    )


def make_appraisal(
    dimensions: dict[str, AppraisalDimension] | None = None,
    *,
    event_id: str = "event:001",
    profile_id: str = "appraisal:001",
    created_at: datetime = NOW,
    schema_version: int = 1,
) -> AppraisalProfile:
    if dimensions is None:
        dimensions = {
            "goal_relevance": numeric_dimension(),
            "novelty": categorical_dimension(),
        }
    return AppraisalProfile(
        event_id=event_id,
        evaluator_id="appraisal.test",
        algorithm_version="appraisal-test-v1",
        dimensions=dimensions,
        profile_id=profile_id,
        created_at=created_at,
        schema_version=schema_version,
    )


def make_profile(**overrides) -> ProfileDefinition:
    values = {
        "profile_id": "experimental.goal-progress",
        "name": "Experimental goal progress",
        "version": "1.0.0",
        "description": "Synthetic profile for deterministic engine tests.",
        "required_dimensions": ("goal_relevance",),
        "optional_dimensions": ("novelty",),
        "conditions": (
            ProfileCondition(
                condition_id="condition:goal",
                dimension="goal_relevance",
                operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                expected=0.5,
                required=True,
                scale=SCALE,
            ),
            ProfileCondition(
                condition_id="condition:novelty",
                dimension="novelty",
                operator=ProfileConditionOperator.IN,
                expected=("low", "medium"),
                required=False,
            ),
        ),
        "valid_event_types": ("task.progress",),
        "component_template": {"components": {"kind": "test"}},
        "created_by": "hea.tests",
        "evidence_policy": EvidencePolicy(
            allowed_statuses=(EvidenceStatus.OBSERVED, EvidenceStatus.DERIVED),
            minimum_provenance_refs=1,
        ),
        "enabled": True,
        "created_at": NOW,
    }
    values.update(overrides)
    return ProfileDefinition(**values)


class PublicAPITests(unittest.TestCase):
    def test_engine_and_errors_are_publicly_exported(self):
        self.assertIs(PublicEmotionProfileEngine, EmotionProfileEngine)
        self.assertIs(PublicCompatibilityError, ProfileEngineCompatibilityError)
        self.assertIs(PublicInputError, ProfileEngineInputError)

    def test_algorithm_version_is_explicit(self):
        self.assertEqual(PROFILE_ENGINE_ALGORITHM_VERSION, "efes-profile-engine-v1")


class EngineMatchingTests(unittest.TestCase):
    def test_satisfied_required_condition_produces_match(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal(), event_type="task.progress"
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)
        self.assertEqual(result.evidence_status, EvidenceStatus.DERIVED)
        self.assertEqual(result.coverage, 1.0)
        self.assertEqual(result.unknown_required_dimensions, ())

    def test_numeric_boundary_is_inclusive(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({"goal_relevance": numeric_dimension(value=0.5)}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)

    def test_failed_required_condition_produces_no_match(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({"goal_relevance": numeric_dimension(value=0.49)}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.NO_MATCH)
        self.assertEqual(result.evidence_status, EvidenceStatus.DERIVED)
        self.assertEqual(result.coverage, 1.0)

    def test_missing_required_dimension_is_indeterminate(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({"novelty": categorical_dimension()}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)
        self.assertEqual(result.evidence_status, EvidenceStatus.UNKNOWN)
        self.assertEqual(result.unknown_required_dimensions, ("goal_relevance",))
        self.assertEqual(result.coverage, 0.0)
        self.assertIn("dimension_missing", result.diagnostics)

    def test_unknown_required_dimension_is_not_treated_as_no_match(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({"goal_relevance": unknown_dimension()}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)
        self.assertIn("evidence_unknown", result.diagnostics)

    def test_inferred_evidence_is_indeterminate_when_policy_disallows_it(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({
                "goal_relevance": numeric_dimension(status=EvidenceStatus.INFERRED)
            }),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)
        self.assertEqual(result.evidence_status, EvidenceStatus.UNKNOWN)
        self.assertIn("evidence_status_not_allowed", result.diagnostics)

    def test_inferred_evidence_is_preserved_when_policy_allows_it(self):
        profile = make_profile(
            evidence_policy=EvidencePolicy(
                allowed_statuses=(EvidenceStatus.INFERRED,),
                minimum_provenance_refs=1,
            )
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal({
                "goal_relevance": numeric_dimension(status=EvidenceStatus.INFERRED)
            }),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)
        self.assertEqual(result.evidence_status, EvidenceStatus.INFERRED)

    def test_insufficient_provenance_is_indeterminate(self):
        profile = make_profile(
            evidence_policy=EvidencePolicy(
                allowed_statuses=(EvidenceStatus.DERIVED,),
                minimum_provenance_refs=2,
            )
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal({
                "goal_relevance": numeric_dimension(refs=("source:only",))
            }),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)
        self.assertIn("provenance_insufficient", result.diagnostics)

    def test_unknown_optional_dimension_does_not_block_match(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({
                "goal_relevance": numeric_dimension(),
                "novelty": unknown_dimension("novelty"),
            }),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)
        optional = next(
            item for item in result.condition_results
            if item.condition_id == "condition:novelty"
        )
        self.assertFalse(optional.required)
        self.assertEqual(optional.result, ConditionResultStatus.INDETERMINATE)

    def test_optional_condition_failure_does_not_change_required_match(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({
                "goal_relevance": numeric_dimension(),
                "novelty": categorical_dimension(value="high"),
            }),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)
        optional = next(
            item for item in result.condition_results
            if item.condition_id == "condition:novelty"
        )
        self.assertEqual(optional.result, ConditionResultStatus.NOT_SATISFIED)

    def test_two_compatible_profiles_can_match_simultaneously(self):
        first = make_profile(profile_id="experimental.profile-a")
        second = make_profile(profile_id="experimental.profile-b")
        results = EmotionProfileEngine([second, first]).evaluate(
            make_appraisal(), event_type="task.progress"
        )
        self.assertEqual(len(results), 2)
        self.assertEqual(
            {item.match_status for item in results},
            {ProfileMatchStatus.MATCH},
        )
        self.assertEqual(
            [item.profile_id for item in results],
            ["experimental.profile-a", "experimental.profile-b"],
        )

    def test_conflicting_profiles_are_reported_without_winner_selection(self):
        accepting = make_profile(profile_id="experimental.accepting")
        rejecting = make_profile(
            profile_id="experimental.rejecting",
            conditions=(
                ProfileCondition(
                    condition_id="condition:goal",
                    dimension="goal_relevance",
                    operator=ProfileConditionOperator.LESS_THAN,
                    expected=0.5,
                    required=True,
                    scale=SCALE,
                ),
            ),
            optional_dimensions=(),
        )
        results = EmotionProfileEngine([accepting, rejecting]).evaluate(
            make_appraisal({"goal_relevance": numeric_dimension(value=0.8)}),
            event_type="task.progress",
        )
        states = {item.profile_id: item.match_status for item in results}
        self.assertEqual(states["experimental.accepting"], ProfileMatchStatus.MATCH)
        self.assertEqual(states["experimental.rejecting"], ProfileMatchStatus.NO_MATCH)

    def test_disabled_profile_is_skipped(self):
        result = EmotionProfileEngine([make_profile(enabled=False)]).evaluate(
            make_appraisal(), event_type="task.progress"
        )
        self.assertEqual(result, ())

    def test_profile_for_another_event_type_is_skipped(self):
        result = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal(), event_type="system.health"
        )
        self.assertEqual(result, ())

    def test_multiple_required_conditions_must_all_be_satisfied(self):
        profile = make_profile(
            required_dimensions=("goal_relevance", "novelty"),
            optional_dimensions=(),
            conditions=(
                ProfileCondition(
                    condition_id="condition:goal",
                    dimension="goal_relevance",
                    operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                    expected=0.5,
                    scale=SCALE,
                ),
                ProfileCondition(
                    condition_id="condition:novelty",
                    dimension="novelty",
                    operator=ProfileConditionOperator.EQUALS,
                    expected="medium",
                ),
            ),
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal(), event_type="task.progress"
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)
        self.assertEqual(result.coverage, 1.0)

    def test_unknown_condition_takes_precedence_over_another_failed_condition(self):
        profile = make_profile(
            required_dimensions=("goal_relevance", "novelty"),
            optional_dimensions=(),
            conditions=(
                ProfileCondition(
                    condition_id="condition:goal",
                    dimension="goal_relevance",
                    operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                    expected=0.5,
                    scale=SCALE,
                ),
                ProfileCondition(
                    condition_id="condition:novelty",
                    dimension="novelty",
                    operator=ProfileConditionOperator.EQUALS,
                    expected="low",
                ),
            ),
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal({
                "goal_relevance": unknown_dimension("goal_relevance"),
                "novelty": categorical_dimension(value="medium"),
            }),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)
        self.assertEqual(result.unknown_required_dimensions, ("goal_relevance",))
        self.assertEqual(result.coverage, 0.5)

    def test_coverage_counts_dimensions_not_conditions(self):
        profile = make_profile(
            conditions=(
                ProfileCondition(
                    condition_id="condition:goal-a",
                    dimension="goal_relevance",
                    operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                    expected=0.5,
                    scale=SCALE,
                ),
                ProfileCondition(
                    condition_id="condition:goal-b",
                    dimension="goal_relevance",
                    operator=ProfileConditionOperator.LESS_OR_EQUAL,
                    expected=0.9,
                    scale=SCALE,
                ),
            ),
            optional_dimensions=(),
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal({"goal_relevance": numeric_dimension()}),
            event_type="task.progress",
        )
        self.assertEqual(result.coverage, 1.0)
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)

    def test_all_numeric_operators_are_evaluated(self):
        cases = (
            (ProfileConditionOperator.GREATER_THAN, 0.7, True),
            (ProfileConditionOperator.GREATER_OR_EQUAL, 0.8, True),
            (ProfileConditionOperator.LESS_THAN, 0.9, True),
            (ProfileConditionOperator.LESS_OR_EQUAL, 0.8, True),
            (ProfileConditionOperator.EQUALS, 0.8, True),
            (ProfileConditionOperator.NOT_EQUALS, 0.7, True),
            (ProfileConditionOperator.IN, (0.2, 0.8), True),
        )
        for operator, expected, wanted in cases:
            with self.subTest(operator=operator):
                condition = ProfileCondition(
                    condition_id="condition:goal",
                    dimension="goal_relevance",
                    operator=operator,
                    expected=expected,
                    scale=SCALE,
                )
                result, = EmotionProfileEngine([
                    make_profile(conditions=(condition,), optional_dimensions=())
                ]).evaluate(
                    make_appraisal({"goal_relevance": numeric_dimension()}),
                    event_type="task.progress",
                )
                self.assertEqual(
                    result.match_status is ProfileMatchStatus.MATCH, wanted
                )

    def test_categorical_in_operator(self):
        profile = make_profile(
            conditions=(
                ProfileCondition(
                    condition_id="condition:novelty",
                    dimension="novelty",
                    operator=ProfileConditionOperator.IN,
                    expected=("low", "medium"),
                ),
            ),
            required_dimensions=("novelty",),
            optional_dimensions=(),
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal({"novelty": categorical_dimension(value="medium")}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)

    def test_structured_equality_operator(self):
        profile = make_profile(
            conditions=(
                ProfileCondition(
                    condition_id="condition:context",
                    dimension="context",
                    operator=ProfileConditionOperator.EQUALS,
                    expected={"kind": "progress", "flags": ["verified"]},
                ),
            ),
            required_dimensions=("context",),
            optional_dimensions=(),
        )
        structured = AppraisalDimension(
            name="context",
            value={"kind": "progress", "flags": ["verified"]},
            status=EvidenceStatus.OBSERVED,
            confidence=0.9,
            provenance=("event:001", "source:context"),
        )
        result, = EmotionProfileEngine([profile]).evaluate(
            make_appraisal({"context": structured}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.MATCH)


class EngineIdentityAndValidationTests(unittest.TestCase):
    def test_repeated_evaluation_is_deterministic(self):
        engine = EmotionProfileEngine([make_profile()])
        appraisal = make_appraisal()
        first, = engine.evaluate(appraisal, event_type="task.progress")
        second, = engine.evaluate(appraisal, event_type="task.progress")
        self.assertEqual(first, second)

    def test_match_id_is_stable_when_evaluation_timestamp_changes(self):
        engine = EmotionProfileEngine([make_profile()])
        appraisal = make_appraisal()
        first, = engine.evaluate(appraisal, event_type="task.progress")
        second, = engine.evaluate(
            appraisal,
            event_type="task.progress",
            evaluated_at=NOW + timedelta(minutes=5),
        )
        self.assertEqual(first.match_id, second.match_id)
        self.assertNotEqual(first.evaluated_at, second.evaluated_at)

    def test_custom_correlation_id_is_preserved(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal(),
            event_type="task.progress",
            correlation_id="correlation:custom",
        )
        self.assertEqual(result.correlation_id, "correlation:custom")

    def test_source_references_include_event_and_appraisal_profile(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal(), event_type="task.progress"
        )
        self.assertIn(result.event_id, result.source_refs)
        self.assertIn(result.appraisal_profile_id, result.source_refs)
        self.assertTrue(
            set(result.provenance.evidence_refs).issubset(result.source_refs)
        )

    def test_profile_match_round_trip_serialization(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal(), event_type="task.progress"
        )
        self.assertEqual(ProfileMatch.from_dict(result.to_dict()), result)

    def test_input_appraisal_is_not_mutated(self):
        appraisal = make_appraisal()
        before = appraisal.to_dict()
        EmotionProfileEngine([make_profile()]).evaluate(
            appraisal, event_type="task.progress"
        )
        self.assertEqual(appraisal.to_dict(), before)

    def test_catalog_is_sorted_independently_of_input_order(self):
        first = make_profile(profile_id="experimental.a")
        second = make_profile(profile_id="experimental.b")
        engine = EmotionProfileEngine([second, first])
        self.assertEqual(
            [item.profile_id for item in engine.profiles],
            ["experimental.a", "experimental.b"],
        )

    def test_known_dimension_scale_mismatch_is_rejected(self):
        other_scale = NumericScale(-1.0, 1.0)
        with self.assertRaises(ProfileEngineCompatibilityError):
            EmotionProfileEngine([make_profile()]).evaluate(
                make_appraisal({
                    "goal_relevance": numeric_dimension(scale=other_scale)
                }),
                event_type="task.progress",
            )

    def test_missing_scale_does_not_fail_before_unknown_is_handled(self):
        result, = EmotionProfileEngine([make_profile()]).evaluate(
            make_appraisal({"goal_relevance": unknown_dimension()}),
            event_type="task.progress",
        )
        self.assertEqual(result.match_status, ProfileMatchStatus.INDETERMINATE)

    def test_unsupported_appraisal_schema_version_is_rejected(self):
        appraisal = make_appraisal(schema_version=2)
        with self.assertRaises(ProfileEngineCompatibilityError):
            EmotionProfileEngine([make_profile()]).evaluate(
                appraisal, event_type="task.progress"
            )

    def test_invalid_event_type_is_rejected(self):
        with self.assertRaises(ProfileEngineInputError):
            EmotionProfileEngine([make_profile()]).evaluate(
                make_appraisal(), event_type="not a safe type"
            )

    def test_invalid_evaluation_timestamp_is_rejected(self):
        with self.assertRaises(ProfileEngineInputError):
            EmotionProfileEngine([make_profile()]).evaluate(
                make_appraisal(),
                event_type="task.progress",
                evaluated_at=datetime(2026, 12, 28, 14, 0),
            )

    def test_invalid_correlation_id_is_rejected(self):
        with self.assertRaises(ProfileEngineInputError):
            EmotionProfileEngine([make_profile()]).evaluate(
                make_appraisal(),
                event_type="task.progress",
                correlation_id="contains whitespace",
            )

    def test_too_many_source_refs_are_rejected_instead_of_truncated(self):
        refs = tuple(f"source:{index}" for index in range(127))
        appraisal = make_appraisal({
            "goal_relevance": numeric_dimension(refs=refs)
        })
        with self.assertRaises(ProfileEngineInputError):
            EmotionProfileEngine([make_profile()]).evaluate(
                appraisal, event_type="task.progress"
            )

    def test_too_many_refs_on_one_dimension_are_rejected_explicitly(self):
        refs = tuple(f"source:{index}" for index in range(129))
        appraisal = make_appraisal({
            "goal_relevance": numeric_dimension(refs=refs)
        })
        with self.assertRaises(ProfileEngineInputError):
            EmotionProfileEngine([make_profile()]).evaluate(
                appraisal, event_type="task.progress"
            )

    def test_wrong_appraisal_input_type_is_rejected(self):
        with self.assertRaises(TypeError):
            EmotionProfileEngine([make_profile()]).evaluate(
                {"event_id": "event:001"}, event_type="task.progress"
            )


if __name__ == "__main__":
    unittest.main()
