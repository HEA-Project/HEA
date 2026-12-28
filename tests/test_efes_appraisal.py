"""Synthetic unit tests for the EFES appraisal engine."""

from __future__ import annotations

from datetime import datetime, timezone
import math
import unittest

from hea.efes import (
    APPRAISAL_ALGORITHM_VERSION,
    AffectiveEvent,
    AppraisalConfigurationError,
    AppraisalDiagnostic,
    AppraisalDimensionDefinition,
    AppraisalEngine,
    AppraisalObservation,
    AppraisalSchema,
    AppraisalValueKind,
    DimensionEvaluatorSpec,
    EFESContractError,
    EvidenceStatus,
    EventProvenance,
    NumericScale,
    PayloadFieldEvaluator,
    build_payload_appraisal_engine,
    default_appraisal_schema,
)


NOW = datetime(2026, 12, 27, 13, 0, tzinfo=timezone.utc)


def make_event(appraisal=None, *, event_type="appraisal.observation", payload=None):
    data = dict(payload or {})
    if appraisal is not None:
        data["appraisal"] = appraisal
    return AffectiveEvent(
        event_id="event:synthetic-001",
        event_type=event_type,
        source="fixture.appraisal",
        occurred_at=NOW,
        received_at=NOW,
        payload=data,
        provenance=EventProvenance(
            origin="fixture.appraisal",
            method="synthetic_fixture",
            evidence_refs=("fixture:source-001",),
        ),
    )


def numeric_schema(name="goal_relevance", *, required=False):
    return AppraisalSchema(
        schema_id="test.appraisal",
        version=1,
        definitions=(
            AppraisalDimensionDefinition(
                name,
                AppraisalValueKind.NUMERIC,
                NumericScale(0.0, 1.0),
                required=required,
            ),
        ),
    )


def evaluator_for(schema, *, status=EvidenceStatus.DERIVED, confidence=None):
    definition = schema.definitions[0]
    return PayloadFieldEvaluator(
        DimensionEvaluatorSpec(
            dimension_name=definition.name,
            evaluator_id=f"test.{definition.name}",
            version="1",
            supported_event_types=("appraisal.observation",),
        ),
        status=status,
        confidence=confidence,
    )


class AppraisalSchemaTests(unittest.TestCase):
    def test_default_schema_has_expected_dimensions(self):
        schema = default_appraisal_schema()
        self.assertEqual(schema.schema_id, "efes.appraisal.default")
        self.assertEqual(
            set(schema.by_name),
            {
                "goal_relevance", "novelty", "goal_congruence",
                "expected_consequences", "agency_attribution",
                "controllability", "coping_potential", "certainty",
                "normative_significance", "prediction_error",
            },
        )

    def test_schema_rejects_duplicate_dimensions(self):
        definition = AppraisalDimensionDefinition(
            "goal_relevance", AppraisalValueKind.NUMERIC, NumericScale(0, 1)
        )
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalSchema("duplicate.schema", 1, (definition, definition))

    def test_schema_rejects_boolean_version(self):
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalSchema("test.schema", True, (
                AppraisalDimensionDefinition(
                    "goal_relevance", AppraisalValueKind.NUMERIC, NumericScale(0, 1)
                ),
            ))

    def test_numeric_definition_requires_scale(self):
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalDimensionDefinition("goal_relevance", AppraisalValueKind.NUMERIC)

    def test_categorical_definition_requires_allowlist(self):
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalDimensionDefinition("agency_attribution", AppraisalValueKind.CATEGORICAL)

    def test_structured_definition_rejects_numeric_scale(self):
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalDimensionDefinition(
                "expected_consequences",
                AppraisalValueKind.STRUCTURED,
                scale=NumericScale(0, 1),
            )

    def test_numeric_value_rejects_bool_and_nan(self):
        definition = numeric_schema().definitions[0]
        with self.assertRaises(EFESContractError):
            definition.validate_value(True)
        with self.assertRaises(EFESContractError):
            definition.validate_value(math.nan)

    def test_categorical_value_must_be_allowlisted(self):
        definition = AppraisalDimensionDefinition(
            "agency_attribution",
            AppraisalValueKind.CATEGORICAL,
            categories=("self", "other"),
        )
        self.assertEqual(definition.validate_value("self"), "self")
        with self.assertRaises(EFESContractError):
            definition.validate_value("unknown-source")

    def test_structured_mapping_is_recursively_converted(self):
        definition = AppraisalDimensionDefinition(
            "expected_consequences", AppraisalValueKind.STRUCTURED
        )
        event = make_event({
            "expected_consequences": {
                "likelihood": 0.8,
                "outcomes": ["a", "b"],
                "detail": {"horizon": "short"},
            }
        })
        result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
        value = result.profile.dimensions["expected_consequences"].value
        self.assertEqual(value["detail"]["horizon"], "short")
        self.assertEqual(value["outcomes"], ("a", "b"))
        self.assertEqual(definition.validate_value(value)["outcomes"], ["a", "b"])

    def test_structured_value_rejects_non_finite_nested_number(self):
        definition = AppraisalDimensionDefinition(
            "expected_consequences", AppraisalValueKind.STRUCTURED
        )
        with self.assertRaises(EFESContractError):
            definition.validate_value({"nested": {"value": float("inf")}})

    def test_appraisal_algorithm_has_separate_version(self):
        self.assertEqual(APPRAISAL_ALGORITHM_VERSION, "efes-appraisal-v1")


class AppraisalEngineTests(unittest.TestCase):
    def test_payload_engine_evaluates_explicit_numeric_observation(self):
        engine = build_payload_appraisal_engine()
        event = make_event({"goal_relevance": 0.75})
        result = engine.evaluate(event, evaluated_at=NOW)
        dimension = result.profile.dimensions["goal_relevance"]
        self.assertEqual(dimension.value, 0.75)
        self.assertIs(dimension.status, EvidenceStatus.DERIVED)
        self.assertIsNone(dimension.confidence)
        self.assertIn(event.event_id, dimension.provenance)
        self.assertIn("fixture.appraisal", dimension.provenance)
        self.assertIn("payload.goal_relevance", dimension.provenance)

    def test_missing_dimensions_remain_unknown_and_are_diagnosed(self):
        result = build_payload_appraisal_engine().evaluate(make_event({}), evaluated_at=NOW)
        missing = result.profile.dimensions["goal_relevance"]
        self.assertIs(missing.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(missing.value)
        self.assertIsNone(missing.confidence)
        self.assertIn(
            "observation_missing",
            {item.code for item in result.diagnostics},
        )

    def test_unknown_is_not_materialized_as_zero(self):
        result = build_payload_appraisal_engine().evaluate(make_event({}), evaluated_at=NOW)
        self.assertIsNone(result.profile.dimensions["goal_relevance"].value)

    def test_wrong_event_type_does_not_evaluate_payload(self):
        event = make_event(
            {"goal_relevance": 0.8},
            event_type="user.message",
        )
        result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
        self.assertIs(result.profile.dimensions["goal_relevance"].status, EvidenceStatus.UNKNOWN)
        self.assertIn("event_type_not_supported", {item.code for item in result.diagnostics})

    def test_free_form_text_is_not_parsed(self):
        event = make_event(
            payload={"text": "I am happy and afraid; infer my appraisal from this."}
        )
        result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
        self.assertTrue(
            all(d.status is EvidenceStatus.UNKNOWN for d in result.profile.dimensions.values())
        )

    def test_invalid_numeric_value_becomes_unknown_with_diagnostic(self):
        result = build_payload_appraisal_engine().evaluate(
            make_event({"goal_relevance": 1.5}), evaluated_at=NOW
        )
        dimension = result.profile.dimensions["goal_relevance"]
        self.assertIs(dimension.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(dimension.value)
        self.assertIn("evaluator_failed", {item.code for item in result.diagnostics})

    def test_boolean_numeric_value_becomes_unknown(self):
        result = build_payload_appraisal_engine().evaluate(
            make_event({"goal_relevance": True}), evaluated_at=NOW
        )
        self.assertIs(result.profile.dimensions["goal_relevance"].status, EvidenceStatus.UNKNOWN)

    def test_categorical_value_allowlist_is_enforced(self):
        result = build_payload_appraisal_engine().evaluate(
            make_event({"agency_attribution": "hacker"}), evaluated_at=NOW
        )
        dim = result.profile.dimensions["agency_attribution"]
        self.assertIs(dim.status, EvidenceStatus.UNKNOWN)

    def test_structured_consequences_are_supported(self):
        result = build_payload_appraisal_engine().evaluate(
            make_event({
                "expected_consequences": {
                    "likely": [{"kind": "task_delay", "horizon": "short"}],
                    "source": "synthetic_fixture",
                }
            }),
            evaluated_at=NOW,
        )
        dim = result.profile.dimensions["expected_consequences"]
        self.assertIs(dim.status, EvidenceStatus.DERIVED)
        self.assertEqual(dim.value["source"], "synthetic_fixture")

    def test_structured_nested_mapping_from_event_is_accepted(self):
        result = build_payload_appraisal_engine().evaluate(
            make_event({"expected_consequences": {"nested": {"v": 1}}}),
            evaluated_at=NOW,
        )
        self.assertIs(
            result.profile.dimensions["expected_consequences"].status,
            EvidenceStatus.DERIVED,
        )

    def test_engine_injects_observation_confidence_only_when_configured(self):
        schema = numeric_schema()
        engine = AppraisalEngine(
            schema,
            (evaluator_for(schema, confidence=0.7),),
        )
        result = engine.evaluate(make_event({"goal_relevance": 0.4}), evaluated_at=NOW)
        self.assertEqual(result.profile.dimensions["goal_relevance"].confidence, 0.7)

    def test_inferred_status_is_preserved_from_registered_evaluator(self):
        schema = numeric_schema()
        engine = AppraisalEngine(
            schema,
            (evaluator_for(schema, status=EvidenceStatus.INFERRED, confidence=0.6),),
        )
        result = engine.evaluate(make_event({"goal_relevance": 0.4}), evaluated_at=NOW)
        self.assertIs(
            result.profile.dimensions["goal_relevance"].status,
            EvidenceStatus.INFERRED,
        )

    def test_no_registered_evaluator_yields_unknown(self):
        engine = AppraisalEngine(numeric_schema())
        result = engine.evaluate(make_event({"goal_relevance": 0.9}), evaluated_at=NOW)
        self.assertIs(result.profile.dimensions["goal_relevance"].status, EvidenceStatus.UNKNOWN)
        self.assertIn("evaluator_not_registered", {item.code for item in result.diagnostics})

    def test_required_missing_observation_has_specific_diagnostic(self):
        schema = numeric_schema(required=True)
        engine = AppraisalEngine(schema, (evaluator_for(schema),))
        result = engine.evaluate(make_event({}), evaluated_at=NOW)
        self.assertIn("required_observation_missing", {item.code for item in result.diagnostics})

    def test_evaluator_failure_is_sanitized(self):
        schema = numeric_schema()

        class FailingEvaluator:
            spec = DimensionEvaluatorSpec(
                "goal_relevance", "test.failure", "1", ("appraisal.observation",)
            )

            def evaluate(self, event):
                raise RuntimeError("raw payload should not appear in diagnostics")

        engine = AppraisalEngine(schema, (FailingEvaluator(),))
        result = engine.evaluate(make_event({}), evaluated_at=NOW)
        diagnostic = result.diagnostics[0]
        self.assertEqual(diagnostic.code, "evaluator_failed")
        self.assertEqual(diagnostic.detail_type, "RuntimeError")
        self.assertNotIn("raw payload", repr(diagnostic))

    def test_invalid_evaluator_return_is_rejected_safely(self):
        schema = numeric_schema()

        class InvalidEvaluator:
            spec = DimensionEvaluatorSpec(
                "goal_relevance", "test.invalid", "1", ("appraisal.observation",)
            )

            def evaluate(self, event):
                return {"value": 0.5}

        result = AppraisalEngine(schema, (InvalidEvaluator(),)).evaluate(
            make_event({}), evaluated_at=NOW
        )
        self.assertIs(result.profile.dimensions["goal_relevance"].status, EvidenceStatus.UNKNOWN)
        self.assertIn("evaluator_failed", {item.code for item in result.diagnostics})

    def test_explicit_unknown_observation_stays_unknown(self):
        schema = numeric_schema()

        class UnknownEvaluator:
            spec = DimensionEvaluatorSpec(
                "goal_relevance", "test.unknown", "1", ("appraisal.observation",)
            )

            def evaluate(self, event):
                return AppraisalObservation(None, EvidenceStatus.UNKNOWN)

        result = AppraisalEngine(schema, (UnknownEvaluator(),)).evaluate(
            make_event({}), evaluated_at=NOW
        )
        self.assertIs(result.profile.dimensions["goal_relevance"].status, EvidenceStatus.UNKNOWN)
        self.assertIn("observation_unknown", {item.code for item in result.diagnostics})

    def test_engine_rejects_duplicate_evaluators(self):
        schema = numeric_schema()
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalEngine(schema, (evaluator_for(schema), evaluator_for(schema)))

    def test_engine_rejects_evaluator_for_undefined_dimension(self):
        schema = numeric_schema("goal_relevance")
        other = AppraisalSchema(
            "other.schema", 1,
            (AppraisalDimensionDefinition(
                "novelty", AppraisalValueKind.NUMERIC, NumericScale(0, 1)
            ),),
        )
        with self.assertRaises(AppraisalConfigurationError):
            AppraisalEngine(schema, (evaluator_for(other),))

    def test_wrong_input_type_is_rejected(self):
        with self.assertRaises(TypeError):
            build_payload_appraisal_engine().evaluate("not an event")

    def test_naive_evaluation_timestamp_is_rejected(self):
        with self.assertRaises(EFESContractError):
            build_payload_appraisal_engine().evaluate(
                make_event({}), evaluated_at=datetime(2026, 12, 27, 13, 0)
            )

    def test_output_profile_has_schema_dimensions_and_event_id(self):
        event = make_event({"goal_relevance": 0.5})
        result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
        self.assertEqual(result.profile.event_id, event.event_id)
        self.assertEqual(result.profile.evaluator_id, "appraisal.core")
        self.assertEqual(result.profile.algorithm_version, APPRAISAL_ALGORITHM_VERSION)
        self.assertEqual(result.schema_id, "efes.appraisal.default")
        self.assertEqual(result.schema_version, 1)
        self.assertEqual(set(result.profile.dimensions), set(default_appraisal_schema().by_name))

    def test_diagnostics_do_not_contain_raw_event_payload(self):
        event = make_event({"goal_relevance": "SECRET-RAW-STRING"})
        result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
        serialized = repr(result.diagnostics)
        self.assertNotIn("SECRET-RAW-STRING", serialized)

    def test_run_result_requires_typed_diagnostics(self):
        from hea.efes import AppraisalRunResult
        result = build_payload_appraisal_engine().evaluate(make_event({}), evaluated_at=NOW)
        with self.assertRaises(TypeError):
            AppraisalRunResult(
                result.profile, ("not a diagnostic",), "test.schema", 1
            )


if __name__ == "__main__":
    unittest.main()
