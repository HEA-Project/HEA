"""Synthetic regression tests for EFES I3 EpisodeManager."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    ConditionEvaluation,
    ConditionResultStatus,
    EmotionProfileEngine,
    EpisodeManager,
    EpisodeManagerCapacityError,
    EpisodeManagerIdempotencyConflictError,
    EpisodeManagerInputError,
    EpisodeManagerStaleUpdateError,
    EpisodeState,
    EventProvenance,
    EvidenceStatus,
    ProfileMatch,
    ProfileMatchStatus,
    build_payload_appraisal_engine,
)
from hea.efes.core.episode_manager import (
    EPISODE_MANAGER_ALGORITHM_VERSION,
    MAX_PROCESSED_MATCHES,
    EpisodeManager as CoreEpisodeManager,
    EpisodeUpdateResult,
)
from hea.efes.core.episodes import EpisodeComponentKind
from hea.efes.core.profiles import MAX_PROFILE_CATALOG_SIZE


NOW = datetime(2026, 12, 28, 15, 0, tzinfo=timezone.utc)


def make_appraisal_result(
    *,
    event_id: str = "event:i3",
    appraisal_profile_id: str = "appraisal:i3",
    created_at: datetime = NOW,
):
    event = AffectiveEvent(
        event_id=event_id,
        event_type="task.progress",
        source="fixture.i3",
        occurred_at=created_at,
        received_at=created_at,
        payload={
            "appraisal": {
                "goal_relevance": 0.8,
                "goal_congruence": 0.2,
                "agency_attribution": "system",
                "expected_consequences": {"effects": [{"kind": "progress"}]},
            }
        },
        provenance=EventProvenance(
            origin="fixture.i3",
            method="synthetic",
            evidence_refs=("fixture:i3-source",),
        ),
    )
    result = build_payload_appraisal_engine().evaluate(
        event, evaluated_at=created_at
    )
    # Use a stable appraisal profile ID so idempotency can be asserted.
    return replace(
        result,
        profile=replace(result.profile, profile_id=appraisal_profile_id),
    )


def make_match(
    appraisal_result,
    *,
    profile_id: str = "profile:progress",
    profile_version: str = "1.0.0",
    status: ProfileMatchStatus = ProfileMatchStatus.MATCH,
    evaluated_at: datetime = NOW,
    match_id: str | None = None,
):
    profile = appraisal_result.profile
    if status is ProfileMatchStatus.INDETERMINATE:
        condition_result = ConditionResultStatus.INDETERMINATE
        evidence_status = EvidenceStatus.UNKNOWN
        unknown_dimensions = ("goal_relevance",)
        coverage = 0.0
        condition_refs = ()
    elif status is ProfileMatchStatus.NO_MATCH:
        condition_result = ConditionResultStatus.NOT_SATISFIED
        evidence_status = EvidenceStatus.DERIVED
        unknown_dimensions = ()
        coverage = 1.0
        condition_refs = (profile.event_id, profile.profile_id, "source:goal")
    else:
        condition_result = ConditionResultStatus.SATISFIED
        evidence_status = EvidenceStatus.DERIVED
        unknown_dimensions = ()
        coverage = 1.0
        condition_refs = (profile.event_id, profile.profile_id, "source:goal")

    provenance_refs = (profile.event_id, profile.profile_id)
    evaluation = ConditionEvaluation(
        condition_id="condition:goal",
        dimension="goal_relevance",
        result=condition_result,
        evidence_status=(
            EvidenceStatus.UNKNOWN
            if status is ProfileMatchStatus.INDETERMINATE
            else EvidenceStatus.DERIVED
        ),
        required=True,
        source_refs=condition_refs,
    )
    return ProfileMatch(
        match_id=match_id or f"match:{profile_id.split(':')[-1]}:{profile.profile_id.split(':')[-1]}",
        profile_id=profile_id,
        profile_version=profile_version,
        event_id=profile.event_id,
        appraisal_profile_id=profile.profile_id,
        evaluated_at=evaluated_at,
        required_dimensions=("goal_relevance",),
        optional_dimensions=(),
        unknown_required_dimensions=unknown_dimensions,
        condition_results=(evaluation,),
        coverage=coverage,
        match_status=status,
        evidence_status=evidence_status,
        source_refs=provenance_refs,
        provenance=EventProvenance(
            origin="appraisal.i3",
            method="profile_match",
            evidence_refs=provenance_refs,
        ),
        correlation_id="correlation:i3",
        algorithm_id="efes.profile_engine",
        algorithm_version="efes-profile-engine-v1",
        producer="efes.profile_engine",
    )


class EpisodeManagerPublicAPITests(unittest.TestCase):
    def test_public_exports_match_core_implementations(self):
        from hea.efes import (
            EpisodeManager as PublicManager,
            EpisodeUpdateResult as PublicResult,
        )
        self.assertIs(PublicManager, CoreEpisodeManager)
        self.assertIs(PublicResult, EpisodeUpdateResult)

    def test_algorithm_version_is_explicit(self):
        self.assertEqual(
            EPISODE_MANAGER_ALGORITHM_VERSION,
            "efes-episode-manager-v1",
        )

    def test_default_capacities_follow_graph_limits(self):
        manager = EpisodeManager()
        self.assertEqual(manager.episodes, ())
        self.assertEqual(manager.active_episodes, ())

    def test_invalid_capacity_settings_are_rejected(self):
        for kwargs in (
            {"max_episodes": 0},
            {"max_episodes": 129},
            {"max_active_episodes": 65},
            {"max_active_episodes": 2, "max_episodes": 1},
            {"max_processed_matches": MAX_PROCESSED_MATCHES + 1},
            {"max_processed_matches": True},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(EpisodeManagerInputError):
                    EpisodeManager(**kwargs)


class EpisodeManagerCreationTests(unittest.TestCase):
    def test_match_opens_episode_with_appraisal_and_match_components(self):
        appraisal = make_appraisal_result()
        match = make_match(appraisal)
        manager = EpisodeManager()

        result = manager.process(appraisal, (match,))

        self.assertEqual(len(result.created), 1)
        episode = result.created[0]
        self.assertIs(episode.state, EpisodeState.ACTIVE)
        self.assertEqual(episode.event_id, appraisal.profile.event_id)
        self.assertEqual(episode.appraisal_profile_id, appraisal.profile.profile_id)
        self.assertEqual(episode.created_at, match.evaluated_at)
        self.assertEqual(len(result.active_episodes), 1)
        match_component = next(
            item for item in episode.components
            if item.name == "profile_match"
        )
        self.assertIs(match_component.kind, EpisodeComponentKind.CONTEXT)
        self.assertEqual(match_component.source_ref, match.match_id)
        self.assertEqual(match_component.value["profile_id"], match.profile_id)
        self.assertEqual(match_component.value["profile_version"], match.profile_version)
        self.assertEqual(
            set(match_component.value),
            {
                "profile_id", "profile_version", "match_id", "match_status",
                "coverage", "evidence_status", "algorithm_id", "algorithm_version",
            },
        )

    def test_open_or_update_is_the_p15_contract_alias(self):
        appraisal = make_appraisal_result()
        match = make_match(appraisal)
        manager = EpisodeManager()
        result = manager.open_or_update(appraisal, (match,))
        self.assertEqual(len(result.created), 1)
        replay = manager.open_or_update(appraisal, (match,))
        self.assertEqual(len(replay.reused), 1)
        self.assertEqual(len(manager.episodes), 1)

    def test_episode_id_is_deterministic_for_the_same_match_identity(self):
        appraisal = make_appraisal_result()
        match = make_match(appraisal)
        first = EpisodeManager().process(appraisal, (match,)).created[0]
        second = EpisodeManager().process(appraisal, (match,)).created[0]
        self.assertEqual(first.episode_id, second.episode_id)

    def test_multiple_profiles_open_parallel_episodes(self):
        appraisal = make_appraisal_result()
        matches = (
            make_match(appraisal, profile_id="profile:alpha", match_id="match:alpha"),
            make_match(appraisal, profile_id="profile:beta", match_id="match:beta"),
        )
        result = EpisodeManager().process(appraisal, matches)
        self.assertEqual(len(result.created), 2)
        self.assertEqual(len(result.active_episodes), 2)

    def test_different_profile_versions_can_coexist(self):
        appraisal = make_appraisal_result()
        matches = (
            make_match(appraisal, profile_version="1.0.0", match_id="match:v1"),
            make_match(appraisal, profile_version="2.0.0", match_id="match:v2"),
        )
        result = EpisodeManager().process(appraisal, matches)
        self.assertEqual(len(result.created), 2)
        self.assertEqual(len(result.active_episodes), 2)

    def test_no_match_without_an_active_episode_is_idempotent(self):
        appraisal = make_appraisal_result()
        match = make_match(
            appraisal,
            status=ProfileMatchStatus.NO_MATCH,
            match_id="match:no-match-idempotent",
        )
        manager = EpisodeManager()
        first = manager.process(appraisal, (match,))
        second = manager.process(appraisal, (match,))
        self.assertEqual(first.no_match_ids, (match.match_id,))
        self.assertEqual(second.no_match_ids, ())
        self.assertEqual(manager.episodes, ())

    def test_no_match_does_not_create_episode(self):
        appraisal = make_appraisal_result()
        match = make_match(
            appraisal,
            status=ProfileMatchStatus.NO_MATCH,
            match_id="match:no-match",
        )
        result = EpisodeManager().process(appraisal, (match,))
        self.assertEqual(result.created, ())
        self.assertEqual(result.active_episodes, ())
        self.assertEqual(result.no_match_ids, (match.match_id,))

    def test_indeterminate_does_not_create_episode(self):
        appraisal = make_appraisal_result()
        match = make_match(
            appraisal,
            status=ProfileMatchStatus.INDETERMINATE,
            match_id="match:indeterminate",
        )
        result = EpisodeManager().process(appraisal, (match,))
        self.assertEqual(result.created, ())
        self.assertEqual(result.active_episodes, ())
        self.assertEqual(
            result.indeterminate_match_ids,
            (match.match_id,),
        )

    def test_empty_match_batch_is_a_no_op(self):
        result = EpisodeManager().process(make_appraisal_result(), ())
        self.assertEqual(result.created, ())
        self.assertEqual(result.reused, ())
        self.assertEqual(result.transitioned, ())

    def test_end_to_end_appraisal_profile_engine_to_episode_manager(self):
        from hea.efes import (
            EvidencePolicy,
            ProfileCondition,
            ProfileConditionOperator,
            ProfileDefinition,
        )

        now = NOW
        event = AffectiveEvent(
            event_id="event:i3-e2e",
            event_type="appraisal.observation",
            source="fixture.i3-e2e",
            occurred_at=now,
            received_at=now,
            payload={
                "appraisal": {
                    "goal_relevance": 0.8,
                    "goal_congruence": 0.2,
                    "agency_attribution": "system",
                    "expected_consequences": {"effects": [{"kind": "progress"}]},
                }
            },
            provenance=EventProvenance(
                "fixture.i3-e2e", "synthetic", ("source:i3-e2e",)
            ),
        )
        appraisal = build_payload_appraisal_engine().evaluate(event, evaluated_at=now)
        goal = appraisal.profile.dimensions["goal_relevance"]
        profile = ProfileDefinition(
            profile_id="profile:i3-e2e",
            name="I3 integration profile",
            version="1.0.0",
            description="Synthetic integration test for I2 and I3.",
            required_dimensions=("goal_relevance",),
            conditions=(ProfileCondition(
                condition_id="condition:i3-e2e",
                dimension="goal_relevance",
                operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                expected=0.5,
                scale=goal.scale,
            ),),
            valid_event_types=("appraisal.observation",),
            component_template={"components": {"kind": "integration-test"}},
            created_by="hea.tests",
            evidence_policy=EvidencePolicy(
                allowed_statuses=(
                    EvidenceStatus.OBSERVED,
                    EvidenceStatus.DERIVED,
                    EvidenceStatus.INFERRED,
                )
            ),
            created_at=now,
        )
        matches = EmotionProfileEngine([profile]).evaluate(
            appraisal.profile, event_type="appraisal.observation"
        )
        update = EpisodeManager().process(appraisal, matches)

        self.assertEqual(len(matches), 1)
        self.assertIs(matches[0].match_status, ProfileMatchStatus.MATCH)
        self.assertEqual(len(update.created), 1)
        self.assertIs(update.created[0].state, EpisodeState.ACTIVE)
        self.assertEqual(update.created[0].event_id, event.event_id)
        self.assertEqual(update.created[0].appraisal_profile_id, appraisal.profile.profile_id)



class EpisodeManagerIdempotencyTests(unittest.TestCase):
    def test_replayed_match_returns_existing_episode_without_duplication(self):
        appraisal = make_appraisal_result()
        match = make_match(appraisal)
        manager = EpisodeManager()

        first = manager.process(appraisal, (match,))
        second = manager.process(appraisal, (match,))

        self.assertEqual(len(first.created), 1)
        self.assertEqual(second.created, ())
        self.assertEqual(len(second.reused), 1)
        self.assertEqual(second.reused[0].episode_id, first.created[0].episode_id)
        self.assertEqual(len(manager.episodes), 1)

    def test_replay_with_new_metadata_timestamp_is_still_idempotent(self):
        appraisal = make_appraisal_result()
        original = make_match(appraisal)
        manager = EpisodeManager()
        first = manager.process(appraisal, (original,))
        replay = replace(
            original,
            evaluated_at=NOW + timedelta(seconds=10),
            correlation_id="correlation:retry",
        )
        second = manager.process(appraisal, (replay,))
        self.assertEqual(second.created, ())
        self.assertEqual(second.reused[0].episode_id, first.created[0].episode_id)

    def test_same_appraisal_identity_with_changed_semantics_is_rejected(self):
        appraisal = make_appraisal_result()
        manager = EpisodeManager()
        manager.process(appraisal, (make_match(appraisal),))
        conflicting = make_match(
            appraisal,
            status=ProfileMatchStatus.NO_MATCH,
            match_id="match:conflict",
        )
        with self.assertRaises(EpisodeManagerIdempotencyConflictError):
            manager.process(appraisal, (conflicting,))
        self.assertEqual(len(manager.episodes), 1)
        self.assertEqual(len(manager.active_episodes), 1)

    def test_duplicate_profile_version_in_one_batch_is_rejected(self):
        appraisal = make_appraisal_result()
        matches = (
            make_match(appraisal, match_id="match:one"),
            make_match(appraisal, match_id="match:two"),
        )
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(appraisal, matches)

    def test_replay_after_supersession_does_not_reopen_old_episode(self):
        manager = EpisodeManager()
        first_appraisal = make_appraisal_result(appraisal_profile_id="appraisal:first")
        first_match = make_match(first_appraisal)
        first_episode = manager.process(first_appraisal, (first_match,)).created[0]

        second_appraisal = make_appraisal_result(
            appraisal_profile_id="appraisal:second",
            created_at=NOW + timedelta(seconds=2),
        )
        second_match = make_match(
            second_appraisal,
            evaluated_at=NOW + timedelta(seconds=2),
        )
        manager.process(second_appraisal, (second_match,))
        replay = manager.process(first_appraisal, (first_match,))

        self.assertEqual(replay.created, ())
        self.assertEqual(replay.reused[0].state, EpisodeState.SUPERSEDED)
        self.assertEqual(manager.get_episode(first_episode.episode_id).state, EpisodeState.SUPERSEDED)
        self.assertEqual(len(manager.active_episodes), 1)


class EpisodeManagerLifecycleTests(unittest.TestCase):
    def test_newer_match_supersedes_old_episode_and_opens_revision(self):
        manager = EpisodeManager()
        first_appraisal = make_appraisal_result(appraisal_profile_id="appraisal:first")
        first_match = make_match(first_appraisal)
        first_episode = manager.process(first_appraisal, (first_match,)).created[0]

        second_time = NOW + timedelta(seconds=5)
        second_appraisal = make_appraisal_result(
            appraisal_profile_id="appraisal:second",
            created_at=second_time,
        )
        second_match = make_match(
            second_appraisal,
            evaluated_at=second_time,
            match_id="match:revision-two",
        )
        result = manager.process(second_appraisal, (second_match,))

        self.assertEqual(len(result.created), 1)
        self.assertEqual(len(result.transitioned), 1)
        self.assertIs(result.transitioned[0].state, EpisodeState.SUPERSEDED)
        self.assertEqual(result.transitioned[0].episode_id, first_episode.episode_id)
        self.assertIs(result.created[0].state, EpisodeState.ACTIVE)
        history = manager.get_history(
            event_id="event:i3",
            profile_id="profile:progress",
            profile_version="1.0.0",
        )
        self.assertEqual(len(history), 2)
        self.assertIs(history[0].state, EpisodeState.SUPERSEDED)
        self.assertIs(history[1].state, EpisodeState.ACTIVE)

    def test_newer_no_match_resolves_active_episode(self):
        manager = EpisodeManager()
        first_appraisal = make_appraisal_result(appraisal_profile_id="appraisal:first")
        manager.process(first_appraisal, (make_match(first_appraisal),))

        next_time = NOW + timedelta(seconds=3)
        later = make_appraisal_result(
            appraisal_profile_id="appraisal:no-match",
            created_at=next_time,
        )
        no_match = make_match(
            later,
            status=ProfileMatchStatus.NO_MATCH,
            evaluated_at=next_time,
            match_id="match:no-longer-matches",
        )
        result = manager.process(later, (no_match,))

        self.assertEqual(result.created, ())
        self.assertEqual(len(result.transitioned), 1)
        self.assertIs(result.transitioned[0].state, EpisodeState.RESOLVED)
        self.assertEqual(result.transitioned[0].transitions[-1].reason_code, "profile_no_longer_matches")
        self.assertEqual(manager.active_episodes, ())

    def test_newer_indeterminate_does_not_close_active_episode(self):
        manager = EpisodeManager()
        first = make_appraisal_result(appraisal_profile_id="appraisal:first")
        manager.process(first, (make_match(first),))

        later_time = NOW + timedelta(seconds=4)
        later = make_appraisal_result(
            appraisal_profile_id="appraisal:unknown",
            created_at=later_time,
        )
        match = make_match(
            later,
            status=ProfileMatchStatus.INDETERMINATE,
            evaluated_at=later_time,
            match_id="match:unknown",
        )
        result = manager.process(later, (match,))
        self.assertEqual(result.transitioned, ())
        self.assertEqual(len(manager.active_episodes), 1)
        self.assertIs(manager.active_episodes[0].state, EpisodeState.ACTIVE)

    def test_match_after_resolution_can_open_new_episode(self):
        manager = EpisodeManager()
        first = make_appraisal_result(appraisal_profile_id="appraisal:first")
        manager.process(first, (make_match(first),))
        second_time = NOW + timedelta(seconds=2)
        second = make_appraisal_result(appraisal_profile_id="appraisal:no", created_at=second_time)
        manager.process(second, (make_match(
            second, status=ProfileMatchStatus.NO_MATCH,
            evaluated_at=second_time, match_id="match:no",
        ),))
        third_time = NOW + timedelta(seconds=4)
        third = make_appraisal_result(appraisal_profile_id="appraisal:again", created_at=third_time)
        result = manager.process(third, (make_match(
            third, evaluated_at=third_time, match_id="match:again",
        ),))
        self.assertEqual(len(result.created), 1)
        self.assertEqual(len(manager.active_episodes), 1)
        self.assertEqual(len(manager.episodes), 2)

    def test_manual_resolve_updates_active_index_and_history(self):
        manager = EpisodeManager()
        appraisal = make_appraisal_result()
        episode = manager.process(appraisal, (make_match(appraisal),)).created[0]
        resolved = manager.transition(
            episode.episode_id,
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=2),
            reason_code="operator:resolve",
        )
        self.assertIs(resolved.state, EpisodeState.RESOLVED)
        self.assertEqual(manager.active_episodes, ())
        self.assertIs(manager.get_episode(episode.episode_id).state, EpisodeState.RESOLVED)
        self.assertEqual(len(manager.episodes), 1)

    def test_manual_transition_rejects_terminal_or_unknown_episode(self):
        manager = EpisodeManager()
        appraisal = make_appraisal_result()
        episode = manager.process(appraisal, (make_match(appraisal),)).created[0]
        manager.transition(
            episode.episode_id,
            EpisodeState.RESOLVED,
            changed_at=NOW + timedelta(seconds=1),
            reason_code="operator:resolve",
        )
        with self.assertRaises(EpisodeManagerInputError):
            manager.transition(
                episode.episode_id,
                EpisodeState.SUPERSEDED,
                changed_at=NOW + timedelta(seconds=2),
                reason_code="operator:again",
            )
        with self.assertRaises(EpisodeManagerInputError):
            manager.transition(
                "episode:missing",
                EpisodeState.RESOLVED,
                changed_at=NOW + timedelta(seconds=2),
                reason_code="operator:missing",
            )

    def test_manual_transition_rejects_active_target_state(self):
        manager = EpisodeManager()
        appraisal = make_appraisal_result()
        episode = manager.process(appraisal, (make_match(appraisal),)).created[0]
        with self.assertRaises(EpisodeManagerInputError):
            manager.transition(
                episode.episode_id,
                EpisodeState.ACTIVE,
                changed_at=NOW + timedelta(seconds=1),
                reason_code="operator:no-op",
            )

    def test_late_reappraisal_is_rejected_without_overwriting_newer_state(self):
        manager = EpisodeManager()
        first = make_appraisal_result(appraisal_profile_id="appraisal:first")
        manager.process(first, (make_match(first),))
        newer_time = NOW + timedelta(seconds=5)
        newer = make_appraisal_result(appraisal_profile_id="appraisal:newer", created_at=newer_time)
        manager.process(newer, (make_match(newer, evaluated_at=newer_time),))
        late = make_appraisal_result(appraisal_profile_id="appraisal:late", created_at=NOW + timedelta(seconds=2))
        with self.assertRaises(EpisodeManagerStaleUpdateError):
            manager.process(late, (make_match(late, evaluated_at=NOW + timedelta(seconds=2)),))
        self.assertEqual(len(manager.episodes), 2)
        self.assertEqual(len(manager.active_episodes), 1)
        self.assertEqual(manager.active_episodes[0].appraisal_profile_id, "appraisal:newer")


class EpisodeManagerInputAndCapacityTests(unittest.TestCase):
    def test_match_with_mismatched_event_id_is_rejected(self):
        appraisal = make_appraisal_result()
        original = make_match(appraisal)
        refs = ("event:other", appraisal.profile.profile_id)
        match = replace(
            original,
            event_id="event:other",
            source_refs=refs,
            provenance=replace(original.provenance, evidence_refs=refs),
            condition_results=(replace(
                original.condition_results[0], source_refs=refs + ("source:goal",)
            ),),
        )
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(appraisal, (match,))

    def test_match_with_mismatched_appraisal_profile_is_rejected(self):
        appraisal = make_appraisal_result()
        original = make_match(appraisal)
        refs = (appraisal.profile.event_id, "appraisal:other")
        match = replace(
            original,
            appraisal_profile_id="appraisal:other",
            source_refs=refs,
            provenance=replace(original.provenance, evidence_refs=refs),
            condition_results=(replace(
                original.condition_results[0], source_refs=refs + ("source:goal",)
            ),),
        )
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(appraisal, (match,))

    def test_wrong_appraisal_result_type_is_rejected(self):
        with self.assertRaises(TypeError):
            EpisodeManager().process("not a run", ())

    def test_matches_must_be_tuple_or_list(self):
        appraisal = make_appraisal_result()
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(appraisal, iter(()))

    def test_oversized_batch_is_rejected(self):
        appraisal = make_appraisal_result()
        matches = [make_match(
            appraisal, profile_id=f"profile:{index}", match_id=f"match:{index}"
        ) for index in range(MAX_PROFILE_CATALOG_SIZE + 1)]
        with self.assertRaises(EpisodeManagerInputError):
            EpisodeManager().process(appraisal, matches)

    def test_total_episode_capacity_rejects_without_eviction(self):
        manager = EpisodeManager(max_episodes=1, max_active_episodes=1)
        first = make_appraisal_result()
        manager.process(first, (make_match(first),))
        second = make_appraisal_result(appraisal_profile_id="appraisal:other")
        match = make_match(second, profile_id="profile:other", match_id="match:other")
        with self.assertRaises(EpisodeManagerCapacityError):
            manager.process(second, (match,))
        self.assertEqual(len(manager.episodes), 1)
        self.assertEqual(len(manager.active_episodes), 1)

    def test_active_capacity_rejects_second_parallel_episode(self):
        manager = EpisodeManager(max_episodes=4, max_active_episodes=1)
        appraisal = make_appraisal_result()
        manager.process(appraisal, (make_match(appraisal),))
        second = make_match(
            appraisal, profile_id="profile:second", match_id="match:second"
        )
        with self.assertRaises(EpisodeManagerCapacityError):
            manager.process(appraisal, (second,))
        self.assertEqual(len(manager.episodes), 1)

    def test_appraisal_plus_match_component_limit_is_enforced_atomically(self):
        from hea.efes.core.appraisal import AppraisalRunResult
        from hea.efes.core.contracts import AppraisalDimension, AppraisalProfile

        original = make_appraisal_result()
        dimensions = {
            f"dimension_{index}": AppraisalDimension(
                name=f"dimension_{index}",
                value={"index": index},
                status=EvidenceStatus.DERIVED,
                confidence=None,
                provenance=(original.profile.event_id, "source:bulk"),
            )
            for index in range(64)
        }
        oversized_profile = AppraisalProfile(
            event_id=original.profile.event_id,
            evaluator_id=original.profile.evaluator_id,
            algorithm_version=original.profile.algorithm_version,
            dimensions=dimensions,
            profile_id="appraisal:64-dimensions",
            created_at=NOW,
        )
        oversized_result = AppraisalRunResult(
            profile=oversized_profile,
            diagnostics=(),
            schema_id="schema:i3",
            schema_version=1,
        )
        match = make_match(oversized_result)
        manager = EpisodeManager()
        with self.assertRaises(EpisodeManagerCapacityError):
            manager.process(oversized_result, (match,))
        self.assertEqual(manager.episodes, ())
        self.assertEqual(manager.active_episodes, ())

    def test_manual_transition_timestamp_blocks_older_reappraisal(self):
        manager = EpisodeManager()
        appraisal = make_appraisal_result(appraisal_profile_id="appraisal:initial")
        episode = manager.process(appraisal, (make_match(appraisal),)).created[0]
        transition_time = NOW + timedelta(seconds=10)
        manager.transition(
            episode.episode_id,
            EpisodeState.RESOLVED,
            changed_at=transition_time,
            reason_code="operator:resolve",
        )
        older_time = NOW + timedelta(seconds=5)
        older = make_appraisal_result(
            appraisal_profile_id="appraisal:older",
            created_at=older_time,
        )
        with self.assertRaises(EpisodeManagerStaleUpdateError):
            manager.process(
                older,
                (make_match(older, evaluated_at=older_time),),
            )

    def test_processed_match_capacity_is_bounded(self):
        manager = EpisodeManager(max_processed_matches=1)
        first = make_appraisal_result()
        unknown = make_match(
            first, status=ProfileMatchStatus.INDETERMINATE,
            match_id="match:first",
        )
        manager.process(first, (unknown,))
        second = make_match(
            first, profile_id="profile:second",
            status=ProfileMatchStatus.INDETERMINATE,
            match_id="match:second",
        )
        with self.assertRaises(EpisodeManagerCapacityError):
            manager.process(first, (second,))
        # The failed operation was atomic: re-delivery of the first is still a no-op.
        replay = manager.process(first, (unknown,))
        self.assertEqual(replay.indeterminate_match_ids, ())
        self.assertEqual(replay.created, ())

    def test_appraisal_dimension_named_profile_match_does_not_shadow_context_identity(self):
        from hea.efes.core.contracts import AppraisalDimension

        original = make_appraisal_result()
        dimensions = dict(original.profile.dimensions)
        dimensions["profile_match"] = AppraisalDimension(
            name="profile_match",
            value="ordinary-appraisal-value",
            status=EvidenceStatus.DERIVED,
            confidence=None,
            provenance=(original.profile.event_id, "source:collision"),
        )
        appraisal = replace(
            original,
            profile=replace(original.profile, dimensions=dimensions),
        )
        manager = EpisodeManager()
        created = manager.process(appraisal, (make_match(appraisal),))
        active = manager.get_active(
            event_id=appraisal.profile.event_id,
            profile_id="profile:progress",
            profile_version="1.0.0",
        )
        history = manager.get_history(
            event_id=appraisal.profile.event_id,
            profile_id="profile:progress",
            profile_version="1.0.0",
        )
        self.assertEqual(len(created.created), 1)
        self.assertEqual(len(active), 1)
        self.assertEqual(len(history), 1)

    def test_getters_return_filtered_immutable_snapshots(self):
        manager = EpisodeManager()
        appraisal = make_appraisal_result()
        manager.process(appraisal, (make_match(appraisal),))
        self.assertEqual(len(manager.get_active(event_id="event:i3")), 1)
        self.assertEqual(len(manager.get_active(profile_id="profile:progress")), 1)
        self.assertEqual(len(manager.get_history(
            event_id="event:i3",
            profile_id="profile:progress",
            profile_version="1.0.0",
        )), 1)
        self.assertIsNone(manager.get_episode("episode:missing"))
        with self.assertRaises(AttributeError):
            manager.episodes.append(object())


class EpisodeManagerAtomicityAndConcurrencyTests(unittest.TestCase):
    def test_batch_failure_does_not_partially_commit_earlier_profiles(self):
        manager = EpisodeManager()
        seed = make_appraisal_result(appraisal_profile_id="appraisal:seed")
        seed_match = make_match(seed, profile_id="profile:beta", match_id="match:seed")
        manager.process(seed, (seed_match,))

        next_appraisal = make_appraisal_result(
            appraisal_profile_id="appraisal:batch",
            created_at=NOW + timedelta(seconds=2),
        )
        new_alpha = make_match(
            next_appraisal,
            profile_id="profile:alpha",
            match_id="match:new-alpha",
            evaluated_at=NOW + timedelta(seconds=2),
        )
        stale_beta = make_match(
            next_appraisal,
            profile_id="profile:beta",
            match_id="match:stale-beta",
            evaluated_at=NOW,
        )
        with self.assertRaises(EpisodeManagerStaleUpdateError):
            manager.process(next_appraisal, (new_alpha, stale_beta))
        self.assertEqual(len(manager.episodes), 1)
        self.assertEqual(
            {item.value["profile_id"] for item in manager.active_episodes[0].components
             if item.name == "profile_match"},
            {"profile:beta"},
        )

    def test_concurrent_retries_create_exactly_one_episode(self):
        manager = EpisodeManager()
        appraisal = make_appraisal_result()
        match = make_match(appraisal)

        def deliver(_):
            return manager.process(appraisal, (match,))

        with ThreadPoolExecutor(max_workers=12) as executor:
            results = list(executor.map(deliver, range(24)))

        self.assertEqual(sum(len(item.created) for item in results), 1)
        self.assertEqual(sum(len(item.reused) for item in results), 23)
        self.assertEqual(len(manager.episodes), 1)
        self.assertEqual(len(manager.active_episodes), 1)


if __name__ == "__main__":
    unittest.main()
