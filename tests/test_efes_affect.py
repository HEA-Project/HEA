"""Synthetic tests for the two-axis core-affect contract."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import unittest

from hea.efes import (
    AffectAxisKind,
    AffectAxisValue,
    CoreAffectError,
    CoreAffectState,
    EvidenceStatus,
    unknown_core_affect,
)


NOW = datetime(2026, 12, 27, 16, 0, tzinfo=timezone.utc)


def axis(kind, value, *, status=EvidenceStatus.OBSERVED, confidence=0.9, provenance=("source:synthetic",)):
    return AffectAxisValue(
        axis=kind,
        value=value,
        status=status,
        confidence=confidence,
        provenance=provenance,
    )


def make_state(**overrides):
    values = {
        "state_id": "core-affect:001",
        "source_event_id": "event:001",
        "observed_at": NOW,
        "valence": axis(AffectAxisKind.VALENCE, -0.35),
        "arousal": axis(AffectAxisKind.AROUSAL, 0.72),
    }
    values.update(overrides)
    return CoreAffectState(**values)


class AffectAxisTests(unittest.TestCase):
    def test_valence_range_is_minus_one_to_one(self):
        self.assertEqual(axis(AffectAxisKind.VALENCE, -1.0).value, -1.0)
        self.assertEqual(axis(AffectAxisKind.VALENCE, 1.0).value, 1.0)
        with self.assertRaises(CoreAffectError):
            axis(AffectAxisKind.VALENCE, 1.01)

    def test_arousal_range_is_zero_to_one(self):
        self.assertEqual(axis(AffectAxisKind.AROUSAL, 0.0).value, 0.0)
        self.assertEqual(axis(AffectAxisKind.AROUSAL, 1.0).value, 1.0)
        with self.assertRaises(CoreAffectError):
            axis(AffectAxisKind.AROUSAL, -0.01)

    def test_boolean_is_not_numeric(self):
        with self.assertRaises(CoreAffectError):
            axis(AffectAxisKind.VALENCE, True)

    def test_non_finite_and_overflow_values_are_rejected(self):
        for value in (math.nan, math.inf, -math.inf, 10 ** 1000):
            with self.subTest(value=str(value)[:30]):
                with self.assertRaises(CoreAffectError):
                    axis(AffectAxisKind.VALENCE, value)

    def test_known_axis_requires_provenance(self):
        with self.assertRaises(CoreAffectError):
            axis(AffectAxisKind.VALENCE, 0.1, provenance=())

    def test_unknown_axis_has_no_value_confidence_or_provenance(self):
        item = axis(
            AffectAxisKind.VALENCE,
            None,
            status=EvidenceStatus.UNKNOWN,
            confidence=None,
            provenance=(),
        )
        self.assertIsNone(item.value)
        self.assertIsNone(item.confidence)
        self.assertEqual(item.provenance, ())

    def test_unknown_axis_rejects_zero_as_fabricated_value(self):
        with self.assertRaises(CoreAffectError):
            axis(
                AffectAxisKind.VALENCE,
                0.0,
                status=EvidenceStatus.UNKNOWN,
                confidence=None,
                provenance=(),
            )

    def test_unknown_axis_rejects_confidence(self):
        with self.assertRaises(CoreAffectError):
            axis(
                AffectAxisKind.VALENCE,
                None,
                status=EvidenceStatus.UNKNOWN,
                confidence=0.1,
                provenance=(),
            )

    def test_confidence_must_be_bounded_and_finite(self):
        for value in (-0.1, 1.1, math.nan, math.inf, True):
            with self.subTest(value=value):
                with self.assertRaises(CoreAffectError):
                    axis(AffectAxisKind.VALENCE, 0.1, confidence=value)

    def test_duplicate_provenance_rejected(self):
        with self.assertRaises(CoreAffectError):
            axis(
                AffectAxisKind.VALENCE,
                0.2,
                provenance=("source:one", "source:one"),
            )

    def test_axis_kind_must_be_enum(self):
        with self.assertRaises(CoreAffectError):
            AffectAxisValue("valence", 0.1, EvidenceStatus.OBSERVED, None, ("source:one",))

    def test_axis_round_trip(self):
        value = axis(AffectAxisKind.VALENCE, 0.3)
        self.assertEqual(AffectAxisValue.from_dict(value.to_dict()), value)

    def test_axis_deserializer_requires_provenance_array(self):
        value = axis(AffectAxisKind.VALENCE, 0.3).to_dict()
        value["provenance"] = "source:one"
        with self.assertRaises(CoreAffectError):
            AffectAxisValue.from_dict(value)


class CoreAffectStateTests(unittest.TestCase):
    def test_state_contains_two_axes(self):
        state = make_state()
        self.assertEqual(state.valence.value, -0.35)
        self.assertEqual(state.arousal.value, 0.72)
        self.assertTrue(state.complete)

    def test_unknown_state_factory_does_not_fabricate_neutral_values(self):
        state = unknown_core_affect(
            state_id="core-affect:unknown",
            source_event_id="event:unknown",
            observed_at=NOW,
        )
        self.assertFalse(state.complete)
        self.assertIsNone(state.valence.value)
        self.assertIsNone(state.arousal.value)
        self.assertIs(state.valence.status, EvidenceStatus.UNKNOWN)
        self.assertIs(state.arousal.status, EvidenceStatus.UNKNOWN)

    def test_partial_state_is_incomplete(self):
        state = make_state(
            arousal=axis(
                AffectAxisKind.AROUSAL,
                None,
                status=EvidenceStatus.UNKNOWN,
                confidence=None,
                provenance=(),
            )
        )
        self.assertFalse(state.complete)

    def test_state_requires_correct_axis_order(self):
        with self.assertRaises(CoreAffectError):
            make_state(valence=axis(AffectAxisKind.AROUSAL, 0.2))

    def test_state_requires_timezone_aware_timestamp(self):
        with self.assertRaises(CoreAffectError):
            make_state(observed_at=datetime(2026, 12, 27, 16, 0))

    def test_state_round_trip(self):
        state = make_state()
        self.assertEqual(CoreAffectState.from_dict(state.to_dict()), state)

    def test_state_deserializer_rejects_extra_fields(self):
        data = make_state().to_dict()
        data["subjective_experience"] = True
        with self.assertRaises(CoreAffectError):
            CoreAffectState.from_dict(data)

    def test_state_rejects_unsafe_ids(self):
        with self.assertRaises(CoreAffectError):
            make_state(state_id="not safe id")

    def test_state_rejects_boolean_schema_version(self):
        with self.assertRaises(CoreAffectError):
            make_state(schema_version=True)

    def test_core_affect_has_two_axis_version_not_legacy_dominance(self):
        state = make_state()
        self.assertFalse(hasattr(state, "dominance"))
        self.assertEqual(state.algorithm_version, "efes-core-affect-v1")


if __name__ == "__main__":
    unittest.main()
