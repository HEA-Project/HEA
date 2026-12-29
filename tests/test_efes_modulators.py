from __future__ import annotations

from datetime import datetime, timezone
import unittest

from hea.efes import (
    AppraisalDimension, AppraisalProfile, ContextAdjustment,
    EvidenceStatus, ModulatorPipeline, ModulatorPipelineError,
    ModulatorRangeError, ModulatorSignal, ModulatorSpec,
    NumericContextModulator, NumericScale,
)


NOW = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)


def make_profile(*, goal=0.2, goal_status=EvidenceStatus.OBSERVED, novelty=0.5):
    dimensions = {
        "goal_congruence": AppraisalDimension(
            "goal_congruence", goal, goal_status, 0.8 if goal_status is not EvidenceStatus.UNKNOWN else None,
            ("event:source",) if goal_status is not EvidenceStatus.UNKNOWN else (),
            NumericScale(-1.0, 1.0, "normalized"),
        ) if goal_status is not EvidenceStatus.UNKNOWN else AppraisalDimension(
            "goal_congruence", None, EvidenceStatus.UNKNOWN, None, (), None
        ),
        "novelty": AppraisalDimension(
            "novelty", novelty, EvidenceStatus.OBSERVED, 0.9,
            ("event:source",), NumericScale(0.0, 1.0, "ratio"),
        ),
    }
    return AppraisalProfile(
        event_id="event:one", evaluator_id="appraisal:test",
        algorithm_version="appraisal-test-v1", dimensions=dimensions,
        profile_id="profile:one", created_at=NOW,
    )


def make_signal(value=0.75, status=EvidenceStatus.OBSERVED):
    if status is EvidenceStatus.UNKNOWN:
        return ModulatorSignal("signal:unknown", None, status, None, ())
    return ModulatorSignal(
        "signal:context", value, status,
        NumericScale(0.0, 1.0, "ratio"), ("context:fixture",),
    )


def make_modulator(*, gain=0.2, target="goal_congruence", key="context_signal"):
    spec = ModulatorSpec(
        modulator_id="modulator:context",
        version="1.0.0",
        input_keys=("evaluated_at", key),
        target_dimensions=(target,),
        algorithm_version="context-adjust-v1",
    )
    return NumericContextModulator(
        spec, (ContextAdjustment(target, key, gain),)
    )


def context(signal):
    return {
        "evaluated_at": NOW.isoformat(),
        "context_signal": signal.to_dict(),
    }


class ModulatorSignalTests(unittest.TestCase):
    def test_signal_round_trip(self):
        signal = make_signal()
        self.assertEqual(ModulatorSignal.from_dict(signal.to_dict()), signal)

    def test_unknown_signal_cannot_fabricate_value_or_provenance(self):
        with self.assertRaises(ModulatorPipelineError):
            ModulatorSignal("signal:bad", 0.0, EvidenceStatus.UNKNOWN, None, ())

    def test_known_signal_requires_scale_and_provenance(self):
        with self.assertRaises(ModulatorPipelineError):
            ModulatorSignal("signal:bad", 0.5, EvidenceStatus.OBSERVED, None, ())


class NumericContextModulatorTests(unittest.TestCase):
    def test_adjusts_target_with_explicit_gain_and_normalization(self):
        profile = make_profile()
        modulator = make_modulator()
        result = modulator.apply(profile, context(make_signal()))
        self.assertAlmostEqual(result.dimensions["goal_congruence"].value, 0.3)
        self.assertEqual(result.parent_profile_id, profile.profile_id)
        self.assertIsNone(result.dimensions["goal_congruence"].confidence)

    def test_inferred_context_propagates_inferred_status(self):
        result = make_modulator().apply(
            make_profile(), context(make_signal(status=EvidenceStatus.INFERRED))
        )
        dimension = result.dimensions["goal_congruence"]
        self.assertIs(dimension.status, EvidenceStatus.INFERRED)
        self.assertIn("signal:signal:context", dimension.provenance)

    def test_unknown_context_abstains_without_changing_dimension(self):
        profile = make_profile()
        result = make_modulator().apply(
            profile, context(make_signal(status=EvidenceStatus.UNKNOWN))
        )
        self.assertEqual(
            result.dimensions["goal_congruence"],
            profile.dimensions["goal_congruence"],
        )

    def test_unknown_target_abstains(self):
        profile = make_profile(goal_status=EvidenceStatus.UNKNOWN)
        result = make_modulator().apply(profile, context(make_signal()))
        self.assertEqual(
            result.dimensions["goal_congruence"],
            profile.dimensions["goal_congruence"],
        )

    def test_out_of_range_adjustment_is_rejected_not_clamped(self):
        profile = make_profile(goal=0.95)
        with self.assertRaises(ModulatorRangeError):
            make_modulator(gain=0.5).apply(profile, context(make_signal(1.0)))

    def test_spec_must_declare_every_signal_key(self):
        spec = ModulatorSpec(
            "modulator:bad", "1", ("evaluated_at",), ("goal_congruence",), "bad-v1"
        )
        with self.assertRaises(ModulatorPipelineError):
            NumericContextModulator(
                spec, (ContextAdjustment("goal_congruence", "missing_signal", 0.1),)
            )

    def test_pipeline_produces_ordered_trace(self):
        first = make_modulator()
        second_spec = ModulatorSpec(
            "modulator:novelty", "1.0.0",
            ("evaluated_at", "novelty_signal"), ("novelty",), "novelty-v1",
        )
        second = NumericContextModulator(
            second_spec, (ContextAdjustment("novelty", "novelty_signal", 0.1),)
        )
        signal_a = make_signal()
        signal_b = ModulatorSignal(
            "signal:novelty", 0.25, EvidenceStatus.OBSERVED,
            NumericScale(0.0, 1.0, "ratio"), ("context:novelty",),
        )
        contexts = {
            "modulator:context": context(signal_a),
            "modulator:novelty": {
                "evaluated_at": NOW.isoformat(),
                "novelty_signal": signal_b.to_dict(),
            },
        }
        result = ModulatorPipeline((first, second)).run(make_profile(), contexts)
        self.assertEqual(
            [item.modulator_id for item in result.traces],
            ["modulator:context", "modulator:novelty"],
        )
        self.assertAlmostEqual(result.profile.dimensions["goal_congruence"].value, 0.3)
        self.assertAlmostEqual(result.profile.dimensions["novelty"].value, 0.45)

    def test_trace_explains_abstention_and_pipeline_fingerprint(self):
        pipeline = ModulatorPipeline((make_modulator(),))
        result = pipeline.run(
            make_profile(),
            {"modulator:context": context(make_signal(status=EvidenceStatus.UNKNOWN))},
        )
        trace = result.traces[0]
        self.assertEqual(trace.stage_index, 1)
        self.assertEqual(trace.outcome, "abstained")
        self.assertEqual(trace.skipped_reasons, (("goal_congruence", "context_unknown"),))
        self.assertEqual(result.pipeline_fingerprint, pipeline.fingerprint)
        self.assertEqual(len(result.pipeline_fingerprint), 64)

    def test_pipeline_fingerprint_changes_when_configuration_changes(self):
        first = ModulatorPipeline((make_modulator(gain=0.1),))
        second = ModulatorPipeline((make_modulator(gain=0.2),))
        self.assertNotEqual(first.fingerprint, second.fingerprint)

    def test_pipeline_requires_exact_context_set(self):
        pipeline = ModulatorPipeline((make_modulator(),))
        with self.assertRaises(ModulatorPipelineError):
            pipeline.run(make_profile(), {})

    def test_duplicate_modulator_ids_are_rejected(self):
        modulator = make_modulator()
        with self.assertRaises(ModulatorPipelineError):
            ModulatorPipeline((modulator, modulator))


if __name__ == "__main__":
    unittest.main()
