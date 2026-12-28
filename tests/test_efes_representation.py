"""I5 AffectiveRepresentation acceptance, immutability and compatibility tests."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectiveEvent, AffectiveStateRefs, AffectiveRepresentation,
    AffectiveRepresentationBuilder, AffectiveRepresentationConfig,
    AffectiveRepresentationError, RepresentationAvailability,
    RepresentationComponentKind, RepresentationCompatibilityError,
    RepresentationCapacityError, RepresentationInputError,
    AffectAxisKind, AffectAxisValue, CoreAffectState, EvidenceStatus,
    EventProvenance, EmotionGraph, EmotionEpisode, EpisodeState,
    MoodState, SentimentDispositionStatus, SentimentDirection,
    SentimentDisposition, SentimentEngine, SentimentEvidence,
    SentimentEvaluationPolicy, SentimentStance, SentimentTargetKind,
    NonPersonalTargetRegistry, ContradictionMode, TendencyKind,
    MotivationalTendency, ArbitrationResult, build_payload_appraisal_engine,
    create_emotion_episode, transition_episode,
)

NOW = datetime(2026, 12, 28, 18, 0, tzinfo=timezone.utc)


def appraisal_result(*, event_id="event:i5", at=NOW):
    event = AffectiveEvent(
        event_id=event_id, event_type="appraisal.observation",
        source="fixture.i5", occurred_at=at, received_at=at,
        payload={"appraisal": {"novelty": 0.8, "goal_relevance": 0.7}},
        provenance=EventProvenance("fixture.i5", "synthetic", ("source:i5",)),
    )
    return build_payload_appraisal_engine().evaluate(event, evaluated_at=at)


def episode(*, episode_id="episode:i5", at=NOW, state=EpisodeState.ACTIVE):
    result = appraisal_result(at=at)
    item = create_emotion_episode(result, episode_id=episode_id, created_at=at)
    return item if state is EpisodeState.ACTIVE else transition_episode(
        item, state, changed_at=at + timedelta(seconds=1), reason_code="fixture.closed"
    )


def core_affect(*, at=NOW):
    return CoreAffectState(
        state_id="affect:i5", source_event_id="event:i5", observed_at=at,
        valence=AffectAxisValue(AffectAxisKind.VALENCE, -0.2, EvidenceStatus.OBSERVED, 0.8, ("event:i5",)),
        arousal=AffectAxisValue(AffectAxisKind.AROUSAL, 0.6, EvidenceStatus.DERIVED, None, ("event:i5",)),
    )


def unknown_affect(*, at=NOW):
    return CoreAffectState(
        state_id="affect:unknown", source_event_id="event:unknown", observed_at=at,
        valence=AffectAxisValue(AffectAxisKind.VALENCE, None, EvidenceStatus.UNKNOWN, None, ()),
        arousal=AffectAxisValue(AffectAxisKind.AROUSAL, None, EvidenceStatus.UNKNOWN, None, ()),
    )


def mood(*, at=NOW):
    return MoodState(
        mood_id="mood:i5", config_id="mood.config", config_version="1",
        valence=-0.1, arousal=0.5, baseline_valence=0.0,
        baseline_arousal=0.3, updated_at=at, revision=2,
        source_event_ids=("event:i5",),
    )


def disposition(*, at=NOW, valid_seconds=600):
    registry = NonPersonalTargetRegistry()
    registry.register("project:hea", SentimentTargetKind.PROJECT,
                      registered_by="fixture.i5", registered_at=at - timedelta(seconds=1))
    engine = SentimentEngine(registry)
    policy = SentimentEvaluationPolicy(
        policy_id="policy:i5", version="1", evidence_window_seconds=3600,
        validity_seconds=valid_seconds,
        allowed_statuses=(EvidenceStatus.OBSERVED,),
        contradiction_mode=ContradictionMode.PRESERVE_AMBIVALENCE,
        emit_valence=True,
    )
    evidence = SentimentEvidence(
        evidence_id="evidence:i5", target_ref="project:hea",
        event_ref="event:i5", direction=SentimentDirection.SUPPORTS,
        strength=0.8, status=EvidenceStatus.OBSERVED,
        observed_at=at - timedelta(seconds=1), provenance=("event:i5",),
    )
    return engine.propose_update("project:hea", (evidence,), policy, evaluated_at=at).disposition


def tendency(*, at=NOW):
    return MotivationalTendency(
        tendency_id="tendency:i5", kind=TendencyKind.EXPLORE,
        priority=0.7, urgency=0.4, evidence_status=EvidenceStatus.DERIVED,
        rule_id="rule:i5", rule_version="1", episode_id="episode:i5",
        event_id="event:i5", appraisal_profile_id="profile:i5",
        source_dimensions=("novelty",), provenance=("event:i5",),
        created_at=at, expires_at=at + timedelta(seconds=600),
    )


class AffectiveRepresentationBuilderTests(unittest.TestCase):
    def setUp(self):
        self.builder = AffectiveRepresentationBuilder()
        self.result = appraisal_result()
        self.ep = create_emotion_episode(self.result, episode_id="episode:i5", created_at=NOW)
        self.graph = EmotionGraph.create(graph_id="graph:i5", created_at=NOW).add_episode(self.ep, added_at=NOW)
        self.affect = core_affect()
        self.mood = mood()
        self.disposition = disposition()
        self.tendency = replace(
            tendency(),
            episode_id=self.ep.episode_id,
            event_id=self.result.profile.event_id,
            appraisal_profile_id=self.result.profile.profile_id,
        )
        self.arbitration = ArbitrationResult(
            policy_id="arb:i5", policy_version="1",
            episode_id="episode:i5", event_id="event:i5",
            appraisal_profile_id=self.result.profile.profile_id,
            evaluated_at=NOW, selected=(self.tendency,), suppressed=(),
            expired_tendency_ids=(),
        )

    def test_empty_input_marks_sources_unavailable_without_fabricating_values(self):
        result = self.builder.build(AffectiveStateRefs(), generated_at=NOW)
        self.assertEqual(len(result.components), len(RepresentationComponentKind))
        self.assertTrue(all(x.availability is RepresentationAvailability.UNAVAILABLE for x in result.components))
        self.assertIsNone(result.components[0].summary.get("valence"))

    def test_same_inputs_and_time_produce_identical_identifier_and_payload(self):
        refs = AffectiveStateRefs(core_affect=self.affect, mood=self.mood)
        a = self.builder.build(refs, generated_at=NOW)
        b = self.builder.build(refs, generated_at=NOW)
        self.assertEqual(a, b)
        self.assertEqual(a.representation_id, b.representation_id)

    def test_collection_order_does_not_change_snapshot_identity(self):
        second_episode = episode(episode_id="episode:other")
        second_tendency = replace(self.tendency, tendency_id="tendency:other")
        forward = AffectiveStateRefs(
            appraisal_results=(self.result,),
            episodes=(self.ep, second_episode),
            motivational_tendencies=(self.tendency, second_tendency),
        )
        reverse = AffectiveStateRefs(
            appraisal_results=(self.result,),
            episodes=(second_episode, self.ep),
            motivational_tendencies=(second_tendency, self.tendency),
        )
        a = self.builder.build(forward, generated_at=NOW)
        b = self.builder.build(reverse, generated_at=NOW)
        self.assertEqual(a.representation_id, b.representation_id)
        self.assertEqual(a.to_dict(), b.to_dict())

    def test_complete_integrated_snapshot_uses_all_declared_sources(self):
        refs = AffectiveStateRefs(
            appraisal_results=(self.result,), episodes=(self.ep,),
            emotion_graph=self.graph, core_affect=self.affect, mood=self.mood,
            sentiment_dispositions=(self.disposition,),
            motivational_tendencies=(self.tendency,),
            arbitration_results=(self.arbitration,),
        )
        result = self.builder.build(refs, generated_at=NOW)
        self.assertTrue(result.complete)
        kinds = {x.kind: x for x in result.components}
        self.assertEqual(kinds[RepresentationComponentKind.EPISODES].summary["active_count"], 1)
        self.assertEqual(kinds[RepresentationComponentKind.EMOTION_GRAPH].revision, 2)
        self.assertEqual(kinds[RepresentationComponentKind.CORE_AFFECT].summary["valence"]["value"], -0.2)
        self.assertEqual(kinds[RepresentationComponentKind.MOOD].summary["valence"], -0.1)
        self.assertEqual(kinds[RepresentationComponentKind.SENTIMENT_DISPOSITIONS].summary["active_count"], 1)
        self.assertEqual(kinds[RepresentationComponentKind.MOTIVATIONAL_TENDENCIES].summary["active_count"], 1)
        self.assertEqual(kinds[RepresentationComponentKind.ARBITRATION].summary["selected_tendency_refs"], ("tendency:i5",))

    def test_none_is_unavailable_and_empty_tuple_is_known_empty(self):
        result = self.builder.build(AffectiveStateRefs(episodes=()), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.EPISODES)
        self.assertIs(RepresentationAvailability.AVAILABLE, component.availability)
        self.assertIs(EvidenceStatus.UNKNOWN, component.evidence_status)
        self.assertEqual(component.summary["active_count"], 0)
        missing = next(x for x in result.components if x.kind is RepresentationComponentKind.MOOD)
        self.assertIs(RepresentationAvailability.UNAVAILABLE, missing.availability)

    def test_stale_source_is_explicit_and_does_not_mutate_reference(self):
        old = NOW - timedelta(days=3)
        state = core_affect(at=old)
        result = self.builder.build(AffectiveStateRefs(core_affect=state), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.CORE_AFFECT)
        self.assertIs(RepresentationAvailability.STALE, component.availability)
        self.assertIn("source_stale", component.diagnostic_codes)
        self.assertEqual(state.observed_at, old)
        self.assertTrue(result.stale)

    def test_future_dated_source_is_rejected(self):
        with self.assertRaises(RepresentationInputError):
            self.builder.build(AffectiveStateRefs(core_affect=core_affect(at=NOW + timedelta(seconds=1))), generated_at=NOW)

    def test_incompatible_source_schema_is_rejected(self):
        with self.assertRaises(RepresentationCompatibilityError):
            self.builder.build(AffectiveStateRefs(core_affect=replace(self.affect, schema_version=2)), generated_at=NOW)

    def test_unknown_axes_remain_unknown_without_neutral_defaults(self):
        result = self.builder.build(AffectiveStateRefs(core_affect=unknown_affect()), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.CORE_AFFECT)
        self.assertIs(RepresentationAvailability.AVAILABLE, component.availability)
        self.assertIs(EvidenceStatus.UNKNOWN, component.evidence_status)
        self.assertIsNone(component.summary["valence"]["value"])
        self.assertEqual(component.summary["valence"]["status"], "unknown")

    def test_inferred_evidence_is_not_upgraded(self):
        inferred = replace(
            self.affect,
            valence=AffectAxisValue(AffectAxisKind.VALENCE, 0.3, EvidenceStatus.INFERRED, None, ("event:i5",)),
        )
        result = self.builder.build(AffectiveStateRefs(core_affect=inferred), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.CORE_AFFECT)
        self.assertIs(EvidenceStatus.INFERRED, component.evidence_status)

    def test_inactive_episodes_are_not_reported_as_active(self):
        closed = episode(episode_id="episode:closed", state=EpisodeState.RESOLVED)
        result = self.builder.build(AffectiveStateRefs(episodes=(self.ep, closed)), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.EPISODES)
        self.assertEqual(component.source_refs, ("episode:i5",))
        self.assertEqual(component.summary["active_count"], 1)

    def test_expired_dispositions_are_excluded(self):
        expired = replace(self.disposition,
                          created_at=NOW - timedelta(days=2),
                          updated_at=NOW - timedelta(days=1),
                          valid_until=NOW - timedelta(seconds=1),
                          status=SentimentDispositionStatus.EXPIRED, reason_code="retention.expired")
        result = self.builder.build(AffectiveStateRefs(sentiment_dispositions=(expired,)), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.SENTIMENT_DISPOSITIONS)
        self.assertEqual(component.summary["active_count"], 0)

    def test_expired_tendencies_are_excluded(self):
        expired = replace(self.tendency, expires_at=NOW - timedelta(seconds=1),
                          created_at=NOW - timedelta(seconds=10))
        result = self.builder.build(AffectiveStateRefs(motivational_tendencies=(expired,)), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.MOTIVATIONAL_TENDENCIES)
        self.assertEqual(component.summary["active_count"], 0)

    def test_snapshot_round_trip(self):
        result = self.builder.build(AffectiveStateRefs(core_affect=self.affect, mood=self.mood), generated_at=NOW)
        restored = AffectiveRepresentation.from_dict(result.to_dict())
        self.assertEqual(restored, result)

    def test_snapshot_detects_tampered_summary_via_content_identifier(self):
        result = self.builder.build(AffectiveStateRefs(core_affect=self.affect), generated_at=NOW)
        payload = result.to_dict()
        core = next(x for x in payload["components"] if x["kind"] == "core_affect")
        core["summary"]["valence"]["value"] = 0.99
        with self.assertRaises(AffectiveRepresentationError):
            AffectiveRepresentation.from_dict(payload)

    def test_component_summary_is_deeply_immutable(self):
        result = self.builder.build(AffectiveStateRefs(core_affect=self.affect), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.CORE_AFFECT)
        with self.assertRaises(TypeError):
            component.summary["new"] = "value"
        with self.assertRaises(TypeError):
            component.summary["valence"]["value"] = 0.1

    def test_unavailable_component_contains_no_provenance_or_source_references(self):
        result = self.builder.build(AffectiveStateRefs(), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.MOOD)
        self.assertEqual(component.source_refs, ())
        self.assertEqual(component.provenance, ())

    def test_capacity_limit_is_enforced(self):
        builder = AffectiveRepresentationBuilder(AffectiveRepresentationConfig(max_sources=1))
        with self.assertRaises(RepresentationCapacityError):
            builder.build(AffectiveStateRefs(core_affect=self.affect, mood=self.mood), generated_at=NOW)

    def test_configuration_bounds_are_validated(self):
        with self.assertRaises(AffectiveRepresentationError):
            AffectiveRepresentationConfig(max_source_age_seconds=0)
        with self.assertRaises(RepresentationCapacityError):
            AffectiveRepresentationConfig(max_sources=MAX_SOURCES + 1)

    def test_duplicate_source_references_are_rejected(self):
        with self.assertRaises(AffectiveRepresentationError):
            self.builder.build(AffectiveStateRefs(episodes=(self.ep, self.ep)), generated_at=NOW)

    def test_arbitration_without_result_is_unavailable(self):
        result = self.builder.build(AffectiveStateRefs(arbitration_results=None), generated_at=NOW)
        component = next(x for x in result.components if x.kind is RepresentationComponentKind.ARBITRATION)
        self.assertIs(RepresentationAvailability.UNAVAILABLE, component.availability)

    def test_representation_contains_no_free_text_or_source_payload(self):
        result = self.builder.build(AffectiveStateRefs(appraisal_results=(self.result,)), generated_at=NOW)
        serialized = str(result.to_dict())
        self.assertNotIn("raw conversation text", serialized)
        self.assertNotIn('"novelty": 0.8', serialized)
        self.assertIn("event:i5", serialized)

    def test_representation_rejects_invalid_input_container(self):
        with self.assertRaises(TypeError):
            self.builder.build(object(), generated_at=NOW)

    def test_round_trip_rejects_unknown_fields(self):
        result = self.builder.build(AffectiveStateRefs(), generated_at=NOW)
        payload = result.to_dict()
        payload["unexpected"] = True
        with self.assertRaises(AffectiveRepresentationError):
            AffectiveRepresentation.from_dict(payload)

    def test_stale_status_survives_serialization(self):
        result = self.builder.build(AffectiveStateRefs(core_affect=core_affect(at=NOW - timedelta(days=3))), generated_at=NOW)
        restored = AffectiveRepresentation.from_dict(result.to_dict())
        component = next(x for x in restored.components if x.kind is RepresentationComponentKind.CORE_AFFECT)
        self.assertIs(RepresentationAvailability.STALE, component.availability)


# Kept local to make the capacity test independent from the module's internal constant.
MAX_SOURCES = 512


if __name__ == "__main__":
    unittest.main()
