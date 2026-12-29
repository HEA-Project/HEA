"""Tests for the opt-in expanded appraisal dimension schema."""

from datetime import datetime, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    AppraisalValueKind,
    EventProvenance,
    EvidenceStatus,
    build_payload_appraisal_engine,
    default_appraisal_schema,
    extended_appraisal_schema,
)


NOW = datetime(2026, 12, 28, 19, 0, tzinfo=timezone.utc)


def make_event(values):
    return AffectiveEvent(
        event_id="event:extended-appraisal",
        event_type="task.progress",
        source="fixture.extended-appraisal",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": dict(values)},
        provenance=EventProvenance(
            "fixture.extended-appraisal",
            "synthetic",
            ("source:extended-appraisal",),
        ),
    )


class ExtendedAppraisalSchemaTests(unittest.TestCase):
    def test_extended_schema_is_separate_and_does_not_change_default(self):
        default = default_appraisal_schema()
        extended = extended_appraisal_schema()
        self.assertEqual(default.schema_id, "efes.appraisal.default")
        self.assertEqual(default.version, 1)
        self.assertEqual(len(default.definitions), 10)
        self.assertEqual(extended.schema_id, "efes.appraisal.extended")
        self.assertEqual(extended.version, 1)
        self.assertEqual(len(extended.definitions), 16)
        for name in (
            "pleasantness_estimate",
            "urgency",
            "outcome_importance",
            "goal_value",
            "social_norm_relevance",
            "responsibility_attribution",
        ):
            self.assertIn(name, extended.by_name)
            self.assertFalse(extended.by_name[name].required)

    def test_extended_schema_exposes_research_informed_dimensions(self):
        schema = extended_appraisal_schema()
        self.assertIs(schema.by_name["pleasantness_estimate"].kind, AppraisalValueKind.NUMERIC)
        self.assertEqual(schema.by_name["pleasantness_estimate"].scale.minimum, -1.0)
        self.assertEqual(schema.by_name["pleasantness_estimate"].scale.maximum, 1.0)
        self.assertEqual(schema.by_name["urgency"].scale.minimum, 0.0)
        self.assertEqual(schema.by_name["urgency"].scale.maximum, 1.0)
        self.assertIs(
            schema.by_name["responsibility_attribution"].kind,
            AppraisalValueKind.CATEGORICAL,
        )

    def test_caller_supplied_values_are_evaluated_with_provenance(self):
        engine = build_payload_appraisal_engine(
            schema=extended_appraisal_schema(),
            supported_event_types=("task.progress",),
        )
        run = engine.evaluate(make_event({
            "pleasantness_estimate": 0.6,
            "urgency": 0.8,
            "outcome_importance": 0.9,
            "goal_value": 0.7,
            "social_norm_relevance": -0.2,
            "responsibility_attribution": "system",
        }), evaluated_at=NOW)
        self.assertEqual(run.profile.dimensions["pleasantness_estimate"].value, 0.6)
        self.assertEqual(run.profile.dimensions["urgency"].value, 0.8)
        self.assertEqual(run.profile.dimensions["outcome_importance"].value, 0.9)
        self.assertEqual(run.profile.dimensions["goal_value"].value, 0.7)
        self.assertEqual(run.profile.dimensions["social_norm_relevance"].value, -0.2)
        self.assertEqual(
            run.profile.dimensions["responsibility_attribution"].value,
            "system",
        )
        self.assertIs(
            run.profile.dimensions["pleasantness_estimate"].status,
            EvidenceStatus.DERIVED,
        )
        self.assertIn(
            "source:extended-appraisal",
            run.profile.dimensions["pleasantness_estimate"].provenance,
        )

    def test_absent_optional_dimensions_remain_unknown(self):
        engine = build_payload_appraisal_engine(
            schema=extended_appraisal_schema(),
            supported_event_types=("task.progress",),
        )
        run = engine.evaluate(make_event({}), evaluated_at=NOW)
        for name in (
            "pleasantness_estimate",
            "urgency",
            "outcome_importance",
            "goal_value",
            "social_norm_relevance",
            "responsibility_attribution",
        ):
            dimension = run.profile.dimensions[name]
            self.assertIs(dimension.status, EvidenceStatus.UNKNOWN)
            self.assertIsNone(dimension.value)
            self.assertIsNone(dimension.confidence)
            self.assertEqual(dimension.provenance, ())

    def test_out_of_range_optional_dimension_becomes_unknown(self):
        engine = build_payload_appraisal_engine(
            schema=extended_appraisal_schema(),
            supported_event_types=("task.progress",),
        )
        run = engine.evaluate(make_event({"urgency": 1.4}), evaluated_at=NOW)
        dimension = run.profile.dimensions["urgency"]
        self.assertIs(dimension.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(dimension.value)
        self.assertTrue(any(
            item.code == "evaluator_failed" and item.dimension_name == "urgency"
            for item in run.diagnostics
        ))

    def test_unsupported_responsibility_category_becomes_unknown(self):
        engine = build_payload_appraisal_engine(
            schema=extended_appraisal_schema(),
            supported_event_types=("task.progress",),
        )
        run = engine.evaluate(
            make_event({"responsibility_attribution": "guilty_person"}),
            evaluated_at=NOW,
        )
        dimension = run.profile.dimensions["responsibility_attribution"]
        self.assertIs(dimension.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(dimension.value)


if __name__ == "__main__":
    unittest.main()
