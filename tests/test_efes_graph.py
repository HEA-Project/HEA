"""Synthetic tests for EFES P3 graph snapshots and coexistence."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from hea.efes import (
    AffectiveEvent,
    EmotionEpisode,
    EmotionGraph,
    EmotionGraphEdge,
    EmotionGraphError,
    EpisodeComponent,
    EpisodeComponentKind,
    EpisodeState,
    EventProvenance,
    EvidenceStatus,
    GraphEndpoint,
    GraphRelation,
    build_payload_appraisal_engine,
    create_emotion_episode,
    transition_episode,
)


NOW = datetime(2026, 12, 27, 15, 0, tzinfo=timezone.utc)


def make_episode(suffix: str, relevance: float = 0.5) -> EmotionEpisode:
    event = AffectiveEvent(
        event_id=f"event:{suffix}",
        event_type="appraisal.observation",
        source="fixture.graph",
        occurred_at=NOW,
        received_at=NOW,
        payload={"appraisal": {"goal_relevance": relevance}},
        provenance=EventProvenance(
            origin="fixture.graph",
            method="synthetic",
            evidence_refs=(f"fixture:{suffix}",),
        ),
    )
    result = build_payload_appraisal_engine().evaluate(event, evaluated_at=NOW)
    return create_emotion_episode(result, episode_id=f"episode:{suffix}")


def with_context(episode: EmotionEpisode) -> EmotionEpisode:
    from dataclasses import replace
    component = EpisodeComponent(
        component_id="context:shared",
        kind=EpisodeComponentKind.CONTEXT,
        name="shared_context",
        source_ref=episode.appraisal_profile_id,
        value={"task_context": "synthetic-shared-task"},
        status=EvidenceStatus.DERIVED,
        confidence=None,
        provenance=(episode.event_id,),
    )
    return replace(episode, components=(*episode.components, component))


def make_edge(
    edge_id: str,
    source: GraphEndpoint,
    target: GraphEndpoint,
    relation: GraphRelation,
    *,
    status=EvidenceStatus.DERIVED,
    confidence=None,
    provenance=("rule:synthetic-relation",),
):
    return EmotionGraphEdge(
        edge_id=edge_id,
        source=source,
        target=target,
        relation=relation,
        status=status,
        confidence=confidence,
        provenance=provenance,
        created_at=NOW + timedelta(seconds=1),
    )


class GraphEndpointTests(unittest.TestCase):
    def test_episode_endpoint_round_trip(self):
        endpoint = GraphEndpoint("episode:one")
        self.assertEqual(GraphEndpoint.from_dict(endpoint.to_dict()), endpoint)

    def test_component_endpoint_round_trip(self):
        endpoint = GraphEndpoint("episode:one", "appraisal:goal_relevance")
        self.assertEqual(GraphEndpoint.from_dict(endpoint.to_dict()), endpoint)

    def test_endpoint_rejects_unsafe_ids(self):
        with self.assertRaises(EmotionGraphError):
            GraphEndpoint("not safe")

    def test_edge_rejects_self_reference(self):
        endpoint = GraphEndpoint("episode:one")
        with self.assertRaises(EmotionGraphError):
            make_edge("edge:self", endpoint, endpoint, GraphRelation.CO_OCCURS_WITH)

    def test_component_relations_require_component_endpoints(self):
        with self.assertRaises(EmotionGraphError):
            make_edge(
                "edge:overlap",
                GraphEndpoint("episode:a"),
                GraphEndpoint("episode:b"),
                GraphRelation.COMPONENT_OVERLAP,
            )

    def test_supersedes_requires_episode_level_endpoints(self):
        with self.assertRaises(EmotionGraphError):
            make_edge(
                "edge:supersedes",
                GraphEndpoint("episode:a", "appraisal:x"),
                GraphEndpoint("episode:b"),
                GraphRelation.SUPERSEDES,
            )

    def test_known_edge_requires_provenance(self):
        with self.assertRaises(EmotionGraphError):
            make_edge(
                "edge:no-source",
                GraphEndpoint("episode:a"),
                GraphEndpoint("episode:b"),
                GraphRelation.RELATED_TO,
                provenance=(),
            )

    def test_unknown_edge_does_not_allow_confidence(self):
        with self.assertRaises(EmotionGraphError):
            make_edge(
                "edge:unknown",
                GraphEndpoint("episode:a"),
                GraphEndpoint("episode:b"),
                GraphRelation.RELATED_TO,
                status=EvidenceStatus.UNKNOWN,
                confidence=0.2,
                provenance=(),
            )

    def test_edge_round_trip(self):
        edge = make_edge(
            "edge:related",
            GraphEndpoint("episode:a"),
            GraphEndpoint("episode:b"),
            GraphRelation.RELATED_TO,
        )
        self.assertEqual(EmotionGraphEdge.from_dict(edge.to_dict()), edge)


class EmotionGraphTests(unittest.TestCase):
    def test_empty_graph_creation(self):
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:test")
        self.assertEqual(graph.revision, 1)
        self.assertEqual(graph.episodes, ())
        self.assertEqual(graph.edges, ())

    def test_multiple_active_episodes_coexist(self):
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:coexist")
        a = make_episode("active-a", 0.2)
        b = make_episode("active-b", 0.9)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        self.assertEqual(len(graph.episodes), 2)
        self.assertTrue(all(item.state is EpisodeState.ACTIVE for item in graph.episodes))

    def test_adding_episode_increments_revision_without_mutating_old_graph(self):
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:revision")
        new_graph = graph.add_episode(
            make_episode("revision"), added_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(graph.revision, 1)
        self.assertEqual(len(graph.episodes), 0)
        self.assertEqual(new_graph.revision, 2)
        self.assertEqual(len(new_graph.episodes), 1)

    def test_cooccurrence_edge_between_active_episodes(self):
        a, b = make_episode("co-a"), make_episode("co-b")
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:co")
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:co",
            GraphEndpoint(a.episode_id),
            GraphEndpoint(b.episode_id),
            GraphRelation.CO_OCCURS_WITH,
        )
        graph = graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))
        self.assertEqual(len(graph.edges), 1)

    def test_symmetric_duplicate_relation_is_rejected(self):
        a, b = make_episode("sym-a"), make_episode("sym-b")
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        graph = graph.add_edge(
            make_edge("edge:first", GraphEndpoint(a.episode_id), GraphEndpoint(b.episode_id),
                      GraphRelation.CO_OCCURS_WITH),
            added_at=NOW + timedelta(seconds=3),
        )
        with self.assertRaises(EmotionGraphError):
            graph.add_edge(
                make_edge("edge:reverse", GraphEndpoint(b.episode_id), GraphEndpoint(a.episode_id),
                          GraphRelation.CO_OCCURS_WITH),
                added_at=NOW + timedelta(seconds=4),
            )

    def test_directed_supersedes_relation(self):
        old = transition_episode(
            make_episode("old"), EpisodeState.SUPERSEDED,
            changed_at=NOW + timedelta(seconds=1), reason_code="event:replaced",
        )
        new = make_episode("new")
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(old, added_at=NOW + timedelta(seconds=2))
        graph = graph.add_episode(new, added_at=NOW + timedelta(seconds=3))
        edge = make_edge(
            "edge:supersedes",
            GraphEndpoint(new.episode_id),
            GraphEndpoint(old.episode_id),
            GraphRelation.SUPERSEDES,
        )
        graph = graph.add_edge(edge, added_at=NOW + timedelta(seconds=4))
        self.assertEqual(graph.edges[0].relation, GraphRelation.SUPERSEDES)

    def test_supersedes_requires_correct_episode_states(self):
        a, b = make_episode("not-sup-a"), make_episode("not-sup-b")
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:bad-supersedes",
            GraphEndpoint(a.episode_id),
            GraphEndpoint(b.episode_id),
            GraphRelation.SUPERSEDES,
        )
        with self.assertRaises(EmotionGraphError):
            graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))

    def test_component_overlap_requires_same_component_name(self):
        a, b = make_episode("overlap-a"), make_episode("overlap-b")
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:overlap",
            GraphEndpoint(a.episode_id, "appraisal:goal_relevance"),
            GraphEndpoint(b.episode_id, "appraisal:novelty"),
            GraphRelation.COMPONENT_OVERLAP,
        )
        with self.assertRaises(EmotionGraphError):
            graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))

    def test_component_conflict_requires_different_values(self):
        a, b = make_episode("conflict-a", 0.2), make_episode("conflict-b", 0.8)
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:conflict",
            GraphEndpoint(a.episode_id, "appraisal:goal_relevance"),
            GraphEndpoint(b.episode_id, "appraisal:goal_relevance"),
            GraphRelation.COMPONENT_CONFLICT,
        )
        graph = graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))
        self.assertEqual(graph.edges[0].relation, GraphRelation.COMPONENT_CONFLICT)

    def test_component_overlap_for_equal_component_values(self):
        a, b = make_episode("overlap-eq-a", 0.5), make_episode("overlap-eq-b", 0.5)
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:overlap-equal",
            GraphEndpoint(a.episode_id, "appraisal:goal_relevance"),
            GraphEndpoint(b.episode_id, "appraisal:goal_relevance"),
            GraphRelation.COMPONENT_OVERLAP,
        )
        graph = graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))
        self.assertEqual(len(graph.edges), 1)

    def test_shares_context_requires_context_components(self):
        a = with_context(make_episode("ctx-a"))
        b = with_context(make_episode("ctx-b"))
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:context",
            GraphEndpoint(a.episode_id, "context:shared"),
            GraphEndpoint(b.episode_id, "context:shared"),
            GraphRelation.SHARES_CONTEXT,
        )
        graph = graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))
        self.assertEqual(graph.edges[0].relation, GraphRelation.SHARES_CONTEXT)

    def test_edge_cannot_reference_unknown_episode(self):
        a = make_episode("edge-missing")
        graph = EmotionGraph.create(created_at=NOW).add_episode(
            a, added_at=NOW + timedelta(seconds=1)
        )
        edge = make_edge(
            "edge:missing",
            GraphEndpoint(a.episode_id),
            GraphEndpoint("episode:absent"),
            GraphRelation.RELATED_TO,
        )
        with self.assertRaises(EmotionGraphError):
            graph.add_edge(edge, added_at=NOW + timedelta(seconds=2))

    def test_edge_cannot_reference_unknown_component(self):
        a, b = make_episode("comp-a"), make_episode("comp-b")
        graph = EmotionGraph.create(created_at=NOW)
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        edge = make_edge(
            "edge:no-component",
            GraphEndpoint(a.episode_id, "component:absent"),
            GraphEndpoint(b.episode_id, "appraisal:goal_relevance"),
            GraphRelation.COMPONENT_OVERLAP,
        )
        with self.assertRaises(EmotionGraphError):
            graph.add_edge(edge, added_at=NOW + timedelta(seconds=3))

    def test_graph_round_trip(self):
        a, b = make_episode("rt-a"), make_episode("rt-b")
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:roundtrip")
        graph = graph.add_episode(a, added_at=NOW + timedelta(seconds=1))
        graph = graph.add_episode(b, added_at=NOW + timedelta(seconds=2))
        graph = graph.add_edge(
            make_edge("edge:rt", GraphEndpoint(a.episode_id), GraphEndpoint(b.episode_id),
                      GraphRelation.RELATED_TO),
            added_at=NOW + timedelta(seconds=3),
        )
        self.assertEqual(EmotionGraph.from_dict(graph.to_dict()), graph)

    def test_graph_rejects_extra_serialized_fields(self):
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:extra")
        data = graph.to_dict()
        data["injected"] = "field"
        with self.assertRaises(EmotionGraphError):
            EmotionGraph.from_dict(data)

    def test_graph_timestamps_are_monotonic(self):
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:time")
        with self.assertRaises(EmotionGraphError):
            graph.add_episode(make_episode("time"), added_at=NOW - timedelta(seconds=1))

    def test_graph_requires_safe_id(self):
        with self.assertRaises(EmotionGraphError):
            EmotionGraph.create(created_at=NOW, graph_id="not a safe id")

    def test_active_episode_count_is_bounded(self):
        graph = EmotionGraph.create(created_at=NOW, graph_id="graph:active-limit")
        for index in range(64):
            graph = graph.add_episode(
                make_episode(f"active-limit-{index}"),
                added_at=NOW + timedelta(seconds=index + 1),
            )
        with self.assertRaises(EmotionGraphError):
            graph.add_episode(
                make_episode("active-limit-overflow"),
                added_at=NOW + timedelta(seconds=65),
            )

    def test_get_episode(self):
        episode = make_episode("get")
        graph = EmotionGraph.create(created_at=NOW).add_episode(
            episode, added_at=NOW + timedelta(seconds=1)
        )
        self.assertEqual(graph.get_episode(episode.episode_id), episode)
        with self.assertRaises(KeyError):
            graph.get_episode("episode:absent")


if __name__ == "__main__":
    unittest.main()
