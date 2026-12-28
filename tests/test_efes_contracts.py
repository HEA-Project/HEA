"""Unit tests for EFES v0.1 contracts; synthetic data only."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import os
import subprocess
import sys
import unittest

from hea.efes import AffectiveEvent as PublicAffectiveEvent
from hea.efes import AppraisalProfile as PublicAppraisalProfile
from hea.efes.core.contracts import (
    AffectiveEvent,
    AppraisalDimension,
    AppraisalProfile,
    EFESContractError,
    EvidenceStatus,
    EventProvenance,
    ModulatorSpec,
    NumericScale,
    apply_modulator,
)


NOW = datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)


def make_event(**overrides):
    values = {
        "event_id": "event:synthetic-001",
        "event_type": "task.progress",
        "source": "test.fixture",
        "occurred_at": NOW,
        "received_at": NOW,
        "payload": {"task_id": "task:001", "progress": 0.5, "tags": ["synthetic"]},
        "provenance": EventProvenance("test.fixture", "unit_test", ("fixture:001",)),
    }
    values.update(overrides)
    return AffectiveEvent(**values)


def make_dimension(name="goal_relevance", value=0.5, **overrides):
    values = {
        "name": name,
        "value": value,
        "status": EvidenceStatus.OBSERVED,
        "confidence": 0.9,
        "provenance": ("event:synthetic-001",),
        "scale": NumericScale(0.0, 1.0),
    }
    values.update(overrides)
    return AppraisalDimension(**values)


def make_profile(**overrides):
    values = {
        "event_id": "event:synthetic-001",
        "evaluator_id": "appraisal.core",
        "algorithm_version": "appraisal-v0.1",
        "dimensions": {
            "goal_relevance": make_dimension(),
            "novelty": make_dimension(
                "novelty", 0.2, provenance=("event:synthetic-001",)
            ),
        },
        "profile_id": "profile:initial",
        "created_at": NOW,
    }
    values.update(overrides)
    return AppraisalProfile(**values)


class PublicAPITests(unittest.TestCase):
    def test_contracts_are_exported_from_hea_efes(self):
        self.assertIs(PublicAffectiveEvent, AffectiveEvent)
        self.assertIs(PublicAppraisalProfile, AppraisalProfile)

    def test_contract_import_does_not_eagerly_load_legacy_engine(self):
        script = (
            "import importlib, sys; "
            "from hea.efes import AffectiveEvent; "
            "package = importlib.import_module('hea.efes'); "
            "assert AffectiveEvent is not None; "
            "assert 'AffectEngine' in dir(package); "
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


class AffectiveEventTests(unittest.TestCase):
    def test_valid_event_is_constructed_and_normalizes_timezone(self):
        event = make_event()
        self.assertEqual(event.event_id, "event:synthetic-001")
        self.assertEqual(event.occurred_at.tzinfo, timezone.utc)
        self.assertEqual(event.payload["progress"], 0.5)

    def test_naive_timestamps_are_rejected(self):
        with self.assertRaises(EFESContractError):
            make_event(occurred_at=datetime(2026, 12, 27, 12, 0))

    def test_invalid_identifiers_are_rejected(self):
        for field, value in (
            ("event_id", "not safe id"),
            ("event_type", ""),
            ("source", "../untrusted"),
        ):
            with self.subTest(field=field):
                with self.assertRaises(EFESContractError):
                    make_event(**{field: value})

    def test_boolean_schema_version_is_rejected(self):
        with self.assertRaises(EFESContractError):
            make_event(schema_version=True)

    def test_non_finite_json_numbers_are_rejected(self):
        with self.assertRaises(EFESContractError):
            make_event(payload={"measurement": math.nan})

    def test_non_json_values_are_rejected(self):
        with self.assertRaises(EFESContractError):
            make_event(payload={"unsupported": object()})

    def test_event_payload_size_is_bounded(self):
        with self.assertRaises(EFESContractError):
            make_event(payload={"text": "x" * 20_000})

    def test_event_payload_depth_is_bounded(self):
        nested = "leaf"
        for _ in range(12):
            nested = [nested]
        with self.assertRaises(EFESContractError):
            make_event(payload={"nested": nested})

    def test_payload_is_deep_copied_and_immutable(self):
        source = {"nested": {"values": [1, 2]}}
        event = make_event(payload=source)
        source["nested"]["values"].append(3)
        self.assertEqual(event.payload["nested"]["values"], (1, 2))
        with self.assertRaises(TypeError):
            event.payload["nested"]["new"] = "blocked"
        with self.assertRaises(AttributeError):
            event.payload["nested"]["values"].append(3)

    def test_event_round_trip(self):
        event = make_event()
        restored = AffectiveEvent.from_dict(event.to_dict())
        self.assertEqual(restored, event)

    def test_event_rejects_extra_serialized_fields(self):
        payload = make_event().to_dict()
        payload["unexpected"] = "field"
        with self.assertRaises(EFESContractError):
            AffectiveEvent.from_dict(payload)

    def test_serialized_reference_fields_must_be_arrays(self):
        event_payload = make_event().to_dict()
        event_payload["provenance"]["evidence_refs"] = "source:001"
        with self.assertRaises(EFESContractError):
            AffectiveEvent.from_dict(event_payload)

        dimension_payload = make_dimension().to_dict()
        dimension_payload["provenance"] = "event:001"
        with self.assertRaises(EFESContractError):
            AppraisalDimension.from_dict(dimension_payload)

    def test_provenance_identifiers_are_validated(self):
        with self.assertRaises(EFESContractError):
            EventProvenance("origin with spaces", "method")


class AppraisalDimensionTests(unittest.TestCase):
    def test_numeric_dimension_requires_declared_scale(self):
        with self.assertRaises(EFESContractError):
            make_dimension(scale=None)

    def test_numeric_dimension_must_fit_scale(self):
        with self.assertRaises(EFESContractError):
            make_dimension(value=1.1)

    def test_numeric_dimension_rejects_boolean_as_number(self):
        with self.assertRaises(EFESContractError):
            make_dimension(value=True)

    def test_non_finite_and_overflow_values_are_rejected(self):
        with self.assertRaises(EFESContractError):
            make_dimension(value=float("inf"))
        with self.assertRaises(EFESContractError):
            make_dimension(value=10 ** 1000)

    def test_unknown_is_not_neutral_zero(self):
        unknown = AppraisalDimension(
            name="agency_attribution",
            value=None,
            status=EvidenceStatus.UNKNOWN,
            confidence=None,
            provenance=(),
        )
        self.assertIsNone(unknown.value)
        self.assertIsNone(unknown.confidence)
        with self.assertRaises(EFESContractError):
            AppraisalDimension(
                name="agency_attribution",
                value=0.0,
                status=EvidenceStatus.UNKNOWN,
                confidence=None,
                provenance=(),
            )

    def test_known_value_requires_provenance(self):
        with self.assertRaises(EFESContractError):
            make_dimension(provenance=())

    def test_confidence_is_bounded(self):
        with self.assertRaises(EFESContractError):
            make_dimension(confidence=1.01)

    def test_categorical_and_structured_dimensions_are_supported(self):
        categorical = AppraisalDimension(
            name="agency_attribution",
            value="system",
            status=EvidenceStatus.INFERRED,
            confidence=0.6,
            provenance=("rule:agency-v1",),
        )
        structured = AppraisalDimension(
            name="expected_consequences",
            value={"likelihood": 0.7, "horizon": "short"},
            status=EvidenceStatus.DERIVED,
            confidence=0.8,
            provenance=("model:consequence-v1",),
        )
        self.assertEqual(categorical.value, "system")
        self.assertEqual(structured.value["horizon"], "short")

    def test_dimension_round_trip(self):
        item = make_dimension()
        self.assertEqual(AppraisalDimension.from_dict(item.to_dict()), item)

    def test_structured_dimension_value_is_immutable(self):
        item = AppraisalDimension(
            name="expected_consequences",
            value={"effects": ["a", "b"]},
            status=EvidenceStatus.OBSERVED,
            confidence=1.0,
            provenance=("event:synthetic-001",),
        )
        with self.assertRaises(TypeError):
            item.value["new"] = "blocked"


class AppraisalProfileTests(unittest.TestCase):
    def test_profile_is_constructed(self):
        profile = make_profile()
        self.assertEqual(profile.event_id, "event:synthetic-001")
        self.assertEqual(len(profile.dimensions), 2)

    def test_empty_profile_is_rejected(self):
        with self.assertRaises(EFESContractError):
            make_profile(dimensions={})

    def test_dimension_key_must_match_dimension_name(self):
        with self.assertRaises(EFESContractError):
            make_profile(dimensions={"wrong_key": make_dimension()})

    def test_profile_mapping_is_immutable(self):
        profile = make_profile()
        with self.assertRaises(TypeError):
            profile.dimensions["new"] = make_dimension("new")

    def test_profile_round_trip(self):
        profile = make_profile()
        restored = AppraisalProfile.from_dict(profile.to_dict())
        self.assertEqual(restored, profile)

    def test_profile_rejects_naive_creation_time(self):
        with self.assertRaises(EFESContractError):
            make_profile(created_at=datetime(2026, 12, 27, 12, 0))


class ModulatorTests(unittest.TestCase):
    class ValidModulator:
        spec = ModulatorSpec(
            modulator_id="mood.context",
            version="0.1",
            input_keys=("mood_bias",),
            target_dimensions=("goal_relevance",),
            algorithm_version="mood-mod-v1",
        )

        def apply(self, profile, context):
            dimensions = dict(profile.dimensions)
            dimensions["goal_relevance"] = make_dimension(
                "goal_relevance",
                context["mood_bias"],
                status=EvidenceStatus.DERIVED,
                provenance=("modulator:mood.context",),
            )
            return AppraisalProfile(
                event_id=profile.event_id,
                evaluator_id=profile.evaluator_id,
                algorithm_version=profile.algorithm_version,
                dimensions=dimensions,
                profile_id="profile:after-modulator",
                created_at=NOW,
                parent_profile_id=profile.profile_id,
                schema_version=profile.schema_version,
            )

    def test_valid_modulator_can_change_declared_dimension(self):
        result = apply_modulator(
            self.ValidModulator(), make_profile(), {"mood_bias": 0.7}
        )
        self.assertEqual(result.dimensions["goal_relevance"].value, 0.7)
        self.assertEqual(result.parent_profile_id, "profile:initial")

    def test_context_cannot_include_undeclared_keys(self):
        with self.assertRaises(EFESContractError):
            apply_modulator(
                self.ValidModulator(), make_profile(),
                {"mood_bias": 0.7, "secret": "not declared"},
            )

    def test_modulator_cannot_change_undeclared_dimension(self):
        class InvalidModulator(self.ValidModulator):
            def apply(self, profile, context):
                dimensions = dict(profile.dimensions)
                dimensions["novelty"] = make_dimension(
                    "novelty", 0.9,
                    provenance=("modulator:mood.context",),
                )
                return AppraisalProfile(
                    event_id=profile.event_id,
                    evaluator_id=profile.evaluator_id,
                    algorithm_version=profile.algorithm_version,
                    dimensions=dimensions,
                    profile_id="profile:invalid-change",
                    created_at=NOW,
                    parent_profile_id=profile.profile_id,
                )
        with self.assertRaises(EFESContractError):
            apply_modulator(InvalidModulator(), make_profile(), {"mood_bias": 0.7})

    def test_modulator_cannot_remove_dimensions(self):
        class RemovingModulator(self.ValidModulator):
            def apply(self, profile, context):
                return AppraisalProfile(
                    event_id=profile.event_id,
                    evaluator_id=profile.evaluator_id,
                    algorithm_version=profile.algorithm_version,
                    dimensions={"goal_relevance": profile.dimensions["goal_relevance"]},
                    profile_id="profile:removed",
                    created_at=NOW,
                    parent_profile_id=profile.profile_id,
                )
        with self.assertRaises(EFESContractError):
            apply_modulator(RemovingModulator(), make_profile(), {"mood_bias": 0.7})

    def test_modulator_output_must_reference_parent_profile(self):
        class WrongParentModulator(self.ValidModulator):
            def apply(self, profile, context):
                return AppraisalProfile(
                    event_id=profile.event_id,
                    evaluator_id=profile.evaluator_id,
                    algorithm_version=profile.algorithm_version,
                    dimensions=dict(profile.dimensions),
                    profile_id="profile:wrong-parent",
                    created_at=NOW,
                    parent_profile_id="profile:other",
                )
        with self.assertRaises(EFESContractError):
            apply_modulator(WrongParentModulator(), make_profile(), {"mood_bias": 0.7})

    def test_modulator_changes_must_record_modulator_provenance(self):
        class MissingProvenanceModulator(self.ValidModulator):
            def apply(self, profile, context):
                dimensions = dict(profile.dimensions)
                dimensions["goal_relevance"] = make_dimension(
                    "goal_relevance", context["mood_bias"],
                    provenance=("event:synthetic-001",),
                )
                return AppraisalProfile(
                    event_id=profile.event_id,
                    evaluator_id=profile.evaluator_id,
                    algorithm_version=profile.algorithm_version,
                    dimensions=dimensions,
                    profile_id="profile:missing-provenance",
                    created_at=NOW,
                    parent_profile_id=profile.profile_id,
                )
        with self.assertRaises(EFESContractError):
            apply_modulator(MissingProvenanceModulator(), make_profile(), {"mood_bias": 0.7})

    def test_modulator_cannot_move_profile_timestamp_backwards(self):
        class OldTimestampModulator(self.ValidModulator):
            def apply(self, profile, context):
                return AppraisalProfile(
                    event_id=profile.event_id,
                    evaluator_id=profile.evaluator_id,
                    algorithm_version=profile.algorithm_version,
                    dimensions=dict(profile.dimensions),
                    profile_id="profile:old-time",
                    created_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
                    parent_profile_id=profile.profile_id,
                )
        with self.assertRaises(EFESContractError):
            apply_modulator(OldTimestampModulator(), make_profile(), {"mood_bias": 0.7})

    def test_modulator_spec_rejects_duplicate_or_empty_targets(self):
        with self.assertRaises(EFESContractError):
            ModulatorSpec(
                modulator_id="mod.one", version="1",
                input_keys=(), target_dimensions=(),
                algorithm_version="mod-v1",
            )
        with self.assertRaises(EFESContractError):
            ModulatorSpec(
                modulator_id="mod.one", version="1",
                input_keys=("same", "same"), target_dimensions=("mood",),
                algorithm_version="mod-v1",
            )


if __name__ == "__main__":
    unittest.main()
