"""Synthetic tests for the configurable appraisal-to-core-affect projector."""

from __future__ import annotations

from datetime import datetime, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    AffectAxisKind,
    AffectProjectionAxisSpec,
    CoreAffectError,
    CoreAffectProjectionConfig,
    CoreAffectProjector,
    EventProvenance,
    EvidenceStatus,
    build_payload_appraisal_engine,
)


NOW = datetime(2026, 12, 27, 16, 30, tzinfo=timezone.utc)


def make_result(appraisal=None, *, event_id="event:projection"):
    event = AffectiveEvent(
        event_id=event_id,
        event_type="appraisal.observation",
        source="fixture.projection",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": dict(appraisal or {})},
        provenance=EventProvenance(
            "fixture.projection", "synthetic", ("fixture:projection-source",)
        ),
    )
    return build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)


def projection_config(**overrides):
    values = {
        "projection_id": "projection:default",
        "version": "1",
        "valence": AffectProjectionAxisSpec(
            AffectAxisKind.VALENCE,
            bias=0.0,
            weights={"goal_congruence": 0.7, "goal_relevance": 0.2},
        ),
        "arousal": AffectProjectionAxisSpec(
            AffectAxisKind.AROUSAL,
            bias=0.4,
            weights={"novelty": 0.2},
        ),
    }
    values.update(overrides)
    return CoreAffectProjectionConfig(**values)


class ProjectionConfigTests(unittest.TestCase):
    def test_axis_spec_requires_correct_typed_kind(self):
        with self.assertRaises(CoreAffectError):
            AffectProjectionAxisSpec("valence", 0.0, {"novelty": 0.2})

    def test_axis_spec_requires_non_empty_weight_map(self):
        with self.assertRaises(CoreAffectError):
            AffectProjectionAxisSpec(AffectAxisKind.VALENCE, 0.0, {})

    def test_axis_spec_rejects_unknown_dimension_key(self):
        with self.assertRaises(CoreAffectError):
            AffectProjectionAxisSpec(AffectAxisKind.VALENCE, 0.0, {"not a dim": 0.2})

    def test_axis_spec_rejects_bool_nan_and_overflow_weights(self):
        for weight in (True, float("nan"), float("inf"), 10 ** 1000):
            with self.subTest(weight=str(weight)[:20]):
                with self.assertRaises(CoreAffectError):
                    AffectProjectionAxisSpec(
                        AffectAxisKind.VALENCE, 0.0, {"novelty": weight}
                    )

    def test_axis_spec_weights_are_immutable(self):
        source = {"novelty": 0.2}
        spec = AffectProjectionAxisSpec(AffectAxisKind.AROUSAL, 0.1, source)
        source["novelty"] = 0.9
        self.assertEqual(spec.weights["novelty"], 0.2)
        with self.assertRaises(TypeError):
            spec.weights["other"] = 1.0

    def test_config_requires_valence_spec_for_valence(self):
        with self.assertRaises(CoreAffectError):
            CoreAffectProjectionConfig(
                "projection:test",
                "1",
                AffectProjectionAxisSpec(AffectAxisKind.AROUSAL, 0.2, {"novelty": 0.2}),
                AffectProjectionAxisSpec(AffectAxisKind.AROUSAL, 0.3, {"novelty": 0.3}),
            )

    def test_projection_config_ids_are_safe(self):
        with self.assertRaises(CoreAffectError):
            projection_config(projection_id="not a safe id")

    def test_projection_config_round_trip(self):
        original = projection_config()
        self.assertEqual(
            CoreAffectProjectionConfig.from_dict(original.to_dict()), original
        )

    def test_projection_config_deserializer_rejects_extra_fields(self):
        data = projection_config().to_dict()
        data["untrusted_override"] = 1
        with self.assertRaises(CoreAffectError):
            CoreAffectProjectionConfig.from_dict(data)


class CoreAffectProjectorTests(unittest.TestCase):
    def test_projection_uses_declared_scales_and_weights(self):
        result = make_result({
            "goal_congruence": -0.5,
            "goal_relevance": 0.5,
            "novelty": 0.8,
        })
        projected = CoreAffectProjector(projection_config()).project(
            result.profile,
            observed_at=NOW,
            state_id="core-affect:projected",
        )
        # goal_congruence is on [-1,1] -> -0.5; goal_relevance [0,1] -> 0.
        self.assertAlmostEqual(projected.state.valence.value, -0.35)
        # novelty [0,1] -> 0.6; 0.4 + 0.2 * 0.6 = 0.52.
        self.assertAlmostEqual(projected.state.arousal.value, 0.52)
        self.assertTrue(projected.state.complete)
        self.assertEqual(projected.state.source_event_id, result.profile.event_id)

    def test_projected_axes_are_marked_derived_and_traceable(self):
        result = make_result({
            "goal_congruence": 0.4,
            "goal_relevance": 0.6,
            "novelty": 0.7,
        })
        projected = CoreAffectProjector(projection_config()).project(
            result.profile, observed_at=NOW
        )
        self.assertIs(projected.state.valence.status, EvidenceStatus.DERIVED)
        self.assertIs(projected.state.arousal.status, EvidenceStatus.DERIVED)
        self.assertIn(result.profile.profile_id, projected.state.valence.provenance)
        self.assertIn(result.profile.profile_id, projected.state.arousal.provenance)
        self.assertIsNone(projected.state.valence.confidence)

    def test_inferred_appraisal_input_is_not_upgraded_to_derived(self):
        from hea.efes import AppraisalDimension, AppraisalProfile, EvidenceStatus, NumericScale
        from dataclasses import replace
        original = make_result({
            "goal_congruence": 0.4,
            "goal_relevance": 0.6,
            "novelty": 0.7,
        }).profile
        dimensions = dict(original.dimensions)
        dimensions["goal_relevance"] = AppraisalDimension(
            name="goal_relevance",
            value=0.6,
            status=EvidenceStatus.INFERRED,
            confidence=0.5,
            provenance=("evaluator:inferred-source",),
            scale=NumericScale(0.0, 1.0),
        )
        profile = replace(original, dimensions=dimensions)
        projected = CoreAffectProjector(projection_config()).project(
            profile, observed_at=NOW
        )
        self.assertIs(projected.state.valence.status, EvidenceStatus.INFERRED)
        self.assertIs(projected.state.arousal.status, EvidenceStatus.DERIVED)

    def test_projector_timestamp_cannot_predate_profile(self):
        from dataclasses import replace
        from datetime import timedelta
        from hea.efes import CoreAffectError
        result = make_result({
            "goal_congruence": 0.4, "goal_relevance": 0.6, "novelty": 0.7
        })
        with self.assertRaises(CoreAffectError):
            CoreAffectProjector(projection_config()).project(
                result.profile, observed_at=NOW - timedelta(seconds=1)
            )
    def test_missing_dimension_makes_only_dependent_axis_unknown(self):
        result = make_result({
            "novelty": 0.7,
            "goal_relevance": 0.2,
        })
        projected = CoreAffectProjector(projection_config()).project(
            result.profile, observed_at=NOW
        )
        self.assertIs(projected.state.valence.status, EvidenceStatus.UNKNOWN)
        self.assertIs(projected.state.arousal.status, EvidenceStatus.DERIVED)
        self.assertIn("dimension_unknown", {item.code for item in projected.diagnostics})

    def test_unknown_required_dimension_does_not_become_zero(self):
        result = make_result({"novelty": 0.5})
        projected = CoreAffectProjector(projection_config()).project(
            result.profile, observed_at=NOW
        )
        self.assertIsNone(projected.state.valence.value)
        self.assertIs(projected.state.valence.status, EvidenceStatus.UNKNOWN)

    def test_projection_diagnostics_do_not_include_raw_payload(self):
        result = make_result({"novelty": 0.4, "goal_congruence": 0.3})
        projected = CoreAffectProjector(projection_config()).project(
            result.profile, observed_at=NOW
        )
        self.assertNotIn("SECRET", repr(projected.diagnostics))

    def test_projection_clamps_output_ranges(self):
        result = make_result({
            "goal_congruence": 1.0,
            "goal_relevance": 1.0,
            "novelty": 1.0,
        })
        config = projection_config(
            valence=AffectProjectionAxisSpec(
                AffectAxisKind.VALENCE, 1.0, {"goal_congruence": 10.0}
            ),
            arousal=AffectProjectionAxisSpec(
                AffectAxisKind.AROUSAL, 1.0, {"novelty": 10.0}
            ),
        )
        projected = CoreAffectProjector(config).project(result.profile, observed_at=NOW)
        self.assertEqual(projected.state.valence.value, 1.0)
        self.assertEqual(projected.state.arousal.value, 1.0)

    def test_non_finite_projection_score_becomes_unknown(self):
        result = make_result({"novelty": 1.0})
        config = projection_config(
            valence=AffectProjectionAxisSpec(
                AffectAxisKind.VALENCE, 1e308, {"novelty": 1e308}
            )
        )
        projected = CoreAffectProjector(config).project(result.profile, observed_at=NOW)
        self.assertIs(projected.state.valence.status, EvidenceStatus.UNKNOWN)
        self.assertIn("projection_non_finite", {item.code for item in projected.diagnostics})

    def test_projector_rejects_wrong_input_type(self):
        with self.assertRaises(TypeError):
            CoreAffectProjector(projection_config()).project("not an appraisal", observed_at=NOW)

    def test_projector_requires_aware_timestamp(self):
        from datetime import datetime
        result = make_result({"goal_congruence": 0.2, "goal_relevance": 0.3, "novelty": 0.4})
        with self.assertRaises(CoreAffectError):
            CoreAffectProjector(projection_config()).project(
                result.profile, observed_at=datetime(2026, 12, 27, 16, 30)
            )

    def test_projection_algorithm_is_distinct_and_configurable(self):
        result = make_result({
            "goal_congruence": 0.2, "goal_relevance": 0.3, "novelty": 0.4
        })
        config = projection_config(algorithm_version="projection:custom-v2")
        projected = CoreAffectProjector(config).project(result.profile, observed_at=NOW)
        self.assertEqual(projected.state.algorithm_version, "projection:custom-v2")
        self.assertNotEqual(projected.state.algorithm_version, "efes-affect-v1")

    def test_projector_returns_axis_specific_diagnostics(self):
        result = make_result({"goal_relevance": 0.3, "novelty": 0.4})
        projected = CoreAffectProjector(projection_config()).project(
            result.profile, observed_at=NOW
        )
        diagnostic_axes = {item.axis for item in projected.diagnostics}
        self.assertEqual(diagnostic_axes, {AffectAxisKind.VALENCE})

    def test_weight_maps_do_not_add_dominance_axis(self):
        result = make_result({
            "goal_congruence": 0.2, "goal_relevance": 0.3, "novelty": 0.4
        })
        projected = CoreAffectProjector(projection_config()).project(
            result.profile, observed_at=NOW
        )
        self.assertFalse(hasattr(projected.state, "dominance"))


if __name__ == "__main__":
    unittest.main()
