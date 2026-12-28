"""Synthetic tests for caller-driven mood background dynamics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import math
import unittest

from hea.efes import (
    AffectAxisKind,
    AffectAxisValue,
    CoreAffectState,
    EvidenceStatus,
    MoodDynamics,
    MoodDynamicsConfig,
    MoodDynamicsError,
    MoodState,
)


NOW = datetime(2026, 12, 27, 17, 0, tzinfo=timezone.utc)


def config(**overrides):
    values = {
        "config_id": "mood.config",
        "version": "1",
        "baseline_valence": 0.0,
        "baseline_arousal": 0.2,
        "valence_time_constant_seconds": 10.0,
        "arousal_time_constant_seconds": 20.0,
        "max_elapsed_seconds": 120.0,
    }
    values.update(overrides)
    return MoodDynamicsConfig(**values)


def make_affect(
    event_id="event:affect",
    observed_at=NOW + timedelta(seconds=5),
    *,
    valence=0.8,
    arousal=0.9,
    valence_status=EvidenceStatus.OBSERVED,
    arousal_status=EvidenceStatus.OBSERVED,
    valence_confidence=0.9,
    arousal_confidence=0.9,
):
    if valence_status is EvidenceStatus.UNKNOWN:
        valence_axis = AffectAxisValue(
            AffectAxisKind.VALENCE, None, EvidenceStatus.UNKNOWN, None, ()
        )
    else:
        valence_axis = AffectAxisValue(
            AffectAxisKind.VALENCE, valence, valence_status,
            valence_confidence, ("source:valence",),
        )
    if arousal_status is EvidenceStatus.UNKNOWN:
        arousal_axis = AffectAxisValue(
            AffectAxisKind.AROUSAL, None, EvidenceStatus.UNKNOWN, None, ()
        )
    else:
        arousal_axis = AffectAxisValue(
            AffectAxisKind.AROUSAL, arousal, arousal_status,
            arousal_confidence, ("source:arousal",),
        )
    return CoreAffectState(
        state_id=f"core-affect:{event_id.split(':')[-1]}",
        source_event_id=event_id,
        observed_at=observed_at,
        valence=valence_axis,
        arousal=arousal_axis,
    )


class MoodConfigTests(unittest.TestCase):
    def test_baseline_ranges_are_validated(self):
        for kwargs in (
            {"baseline_valence": 1.1},
            {"baseline_arousal": -0.1},
            {"baseline_valence": True},
            {"baseline_arousal": math.nan},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(MoodDynamicsError):
                    config(**kwargs)

    def test_time_constants_must_be_positive_finite_numbers(self):
        for kwargs in (
            {"valence_time_constant_seconds": 0},
            {"arousal_time_constant_seconds": -1},
            {"valence_time_constant_seconds": math.inf},
            {"arousal_time_constant_seconds": True},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(MoodDynamicsError):
                    config(**kwargs)

    def test_elapsed_limit_must_be_positive(self):
        with self.assertRaises(MoodDynamicsError):
            config(max_elapsed_seconds=0)

    def test_config_ids_are_safe(self):
        with self.assertRaises(MoodDynamicsError):
            config(config_id="invalid id")

    def test_config_round_trip(self):
        original = config()
        self.assertEqual(MoodDynamicsConfig.from_dict(original.to_dict()), original)

    def test_config_deserializer_rejects_extra_fields(self):
        data = config().to_dict()
        data["mood_label"] = "happy"
        with self.assertRaises(MoodDynamicsError):
            MoodDynamicsConfig.from_dict(data)


class MoodDynamicsTests(unittest.TestCase):
    def setUp(self):
        self.dynamics = MoodDynamics(config())
        self.initial = self.dynamics.initialize(
            initialized_at=NOW,
            mood_id="mood:test",
        )

    def test_initial_state_uses_explicit_configured_baseline(self):
        self.assertEqual(self.initial.valence, 0.0)
        self.assertEqual(self.initial.arousal, 0.2)
        self.assertEqual(self.initial.revision, 1)
        self.assertEqual(self.initial.source_event_ids, ())

    def test_update_uses_first_order_alpha_for_each_axis(self):
        observation = make_affect(observed_at=NOW + timedelta(seconds=5))
        updated_at = NOW + timedelta(seconds=10)
        result = self.dynamics.update(
            self.initial, observation, updated_at=updated_at
        )
        expected_v_alpha = 1.0 - math.exp(-10.0 / 10.0)
        expected_a_alpha = 1.0 - math.exp(-10.0 / 20.0)
        self.assertAlmostEqual(result.valence_alpha, expected_v_alpha)
        self.assertAlmostEqual(result.arousal_alpha, expected_a_alpha)
        self.assertAlmostEqual(result.state.valence, expected_v_alpha * 0.8)
        self.assertAlmostEqual(result.state.arousal, 0.2 + expected_a_alpha * 0.7)
        self.assertEqual(result.state.revision, 2)

    def test_initial_state_is_immutable_after_update(self):
        result = self.dynamics.update(
            self.initial,
            make_affect(observed_at=NOW + timedelta(seconds=1)),
            updated_at=NOW + timedelta(seconds=5),
        )
        self.assertEqual(self.initial.valence, 0.0)
        self.assertEqual(self.initial.revision, 1)
        self.assertEqual(result.state.revision, 2)

    def test_update_tracks_source_event(self):
        result = self.dynamics.update(
            self.initial,
            make_affect("event:new-source", NOW + timedelta(seconds=2)),
            updated_at=NOW + timedelta(seconds=3),
        )
        self.assertEqual(result.state.source_event_ids, ("event:new-source",))

    def test_partial_observation_updates_only_known_axis(self):
        observation = make_affect(
            "event:partial",
            NOW + timedelta(seconds=2),
            valence_status=EvidenceStatus.UNKNOWN,
        )
        result = self.dynamics.update(
            self.initial, observation, updated_at=NOW + timedelta(seconds=4)
        )
        self.assertIsNone(result.valence_alpha)
        self.assertIsNotNone(result.arousal_alpha)
        self.assertEqual(result.state.valence, self.initial.valence)
        self.assertNotEqual(result.state.arousal, self.initial.arousal)
        self.assertEqual(result.skipped_unknown_axes, (AffectAxisKind.VALENCE,))

    def test_all_unknown_observation_does_not_change_mood_state(self):
        observation = make_affect(
            "event:unknown",
            NOW + timedelta(seconds=2),
            valence_status=EvidenceStatus.UNKNOWN,
            arousal_status=EvidenceStatus.UNKNOWN,
        )
        result = self.dynamics.update(
            self.initial, observation, updated_at=NOW + timedelta(seconds=4)
        )
        self.assertIs(result.state, self.initial)
        self.assertEqual(result.updated_axes, ())
        self.assertEqual(
            set(result.skipped_unknown_axes),
            {AffectAxisKind.VALENCE, AffectAxisKind.AROUSAL},
        )

    def test_confidence_is_metadata_not_unverified_weighting(self):
        low = make_affect(
            "event:low-confidence",
            NOW + timedelta(seconds=2),
            valence_confidence=0.1,
            arousal_confidence=0.1,
        )
        high = make_affect(
            "event:high-confidence",
            NOW + timedelta(seconds=2),
            valence_confidence=1.0,
            arousal_confidence=1.0,
        )
        low_result = self.dynamics.update(
            self.initial, low, updated_at=NOW + timedelta(seconds=5)
        )
        high_result = self.dynamics.update(
            self.initial, high, updated_at=NOW + timedelta(seconds=5)
        )
        self.assertAlmostEqual(low_result.state.valence, high_result.state.valence)
        self.assertAlmostEqual(low_result.state.arousal, high_result.state.arousal)

    def test_observation_cannot_be_stale(self):
        stale = make_affect("event:stale", NOW)
        with self.assertRaises(MoodDynamicsError):
            self.dynamics.update(
                self.initial, stale, updated_at=NOW + timedelta(seconds=5)
            )

    def test_observation_cannot_be_in_future_of_update(self):
        future = make_affect("event:future", NOW + timedelta(seconds=10))
        with self.assertRaises(MoodDynamicsError):
            self.dynamics.update(
                self.initial, future, updated_at=NOW + timedelta(seconds=5)
            )

    def test_update_timestamp_must_be_monotonic(self):
        observation = make_affect(observed_at=NOW + timedelta(seconds=1))
        with self.assertRaises(MoodDynamicsError):
            self.dynamics.update(
                self.initial, observation, updated_at=NOW
            )

    def test_update_rejects_excessive_elapsed_time(self):
        observation = make_affect(observed_at=NOW + timedelta(seconds=121))
        with self.assertRaises(MoodDynamicsError):
            self.dynamics.update(
                self.initial, observation, updated_at=NOW + timedelta(seconds=121)
            )

    def test_decay_moves_values_toward_configured_baseline(self):
        observation = make_affect(
            "event:decay-source",
            NOW + timedelta(seconds=1),
            valence=0.9,
            arousal=0.9,
        )
        updated = self.dynamics.update(
            self.initial, observation, updated_at=NOW + timedelta(seconds=2)
        ).state
        decayed = self.dynamics.decay(
            updated, updated_at=NOW + timedelta(seconds=12)
        ).state
        self.assertLess(abs(decayed.valence), abs(updated.valence))
        self.assertLess(
            abs(decayed.arousal - self.initial.baseline_arousal),
            abs(updated.arousal - self.initial.baseline_arousal),
        )
        self.assertEqual(decayed.source_event_ids, updated.source_event_ids)

    def test_decay_preserves_baseline_exactly(self):
        baseline_state = self.dynamics.initialize(initialized_at=NOW)
        result = self.dynamics.decay(
            baseline_state, updated_at=NOW + timedelta(seconds=10)
        )
        self.assertEqual(result.state.valence, 0.0)
        self.assertEqual(result.state.arousal, 0.2)

    def test_state_cannot_be_used_with_different_config(self):
        other = MoodDynamics(config(config_id="mood.other"))
        with self.assertRaises(MoodDynamicsError):
            other.decay(self.initial, updated_at=NOW + timedelta(seconds=1))

    def test_mood_state_round_trip(self):
        self.assertEqual(MoodState.from_dict(self.initial.to_dict()), self.initial)

    def test_mood_state_rejects_extra_serialized_fields(self):
        data = self.initial.to_dict()
        data["feeling"] = "happy"
        with self.assertRaises(MoodDynamicsError):
            MoodState.from_dict(data)

    def test_mood_state_source_history_is_bounded(self):
        state = self.initial
        for index in range(17):
            observation_time = NOW + timedelta(seconds=index * 2 + 1)
            observation = make_affect(
                f"event:history-{index}",
                observation_time,
            )
            state = self.dynamics.update(
                state,
                observation,
                updated_at=observation_time + timedelta(seconds=0.5),
            ).state
        self.assertLessEqual(len(state.source_event_ids), 16)
        self.assertEqual(state.source_event_ids[-1], "event:history-16")

    def test_mood_update_result_rejects_inconsistent_axis_alpha(self):
        from hea.efes import MoodUpdateResult
        with self.assertRaises(MoodDynamicsError):
            MoodUpdateResult(
                state=self.initial,
                valence_alpha=0.5,
                arousal_alpha=None,
                updated_axes=(),
                skipped_unknown_axes=(),
            )


if __name__ == "__main__":
    unittest.main()
