"""Synthetic tests for the explicit LM -> VisionService -> EFES bridge."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import unittest

from hea.desktop import (
    LorkspaceModule,
    PERCEPTION_SCHEMA,
    WorkspaceArea,
    WorkspaceConfig,
    WorkspaceError,
    WorkspacePerceptionBridge,
    WorkspacePerceptionConfigurationError,
    WorkspacePerceptionFormatError,
    WorkspacePrivacyMask,
    WorkspaceRect,
    WorkspaceSignalRule,
    WorkspaceVisualSignalKind,
)
from hea.efes import (
    ProfileConditionOperator,
    EpisodeManager,
    EvidencePolicy,
    EvidenceStatus,
    NumericScale,
    ProfileCondition,
    ProfileDefinition,
)
from hea.vision import VisionResult, VisionService


NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def png_bytes(width=48, height=32):
    from PIL import Image
    output = BytesIO()
    Image.new("RGB", (width, height), (50, 70, 90)).save(output, format="PNG")
    return output.getvalue()


def response_for(*signals):
    return json.dumps(
        {"schema": PERCEPTION_SCHEMA, "signals": list(signals)},
        separators=(",", ":"),
    )


def error_signal(region=None):
    return {
        "kind": "error_indicator",
        "region": region or {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.2},
    }


class FakeCaptureBackend:
    def __init__(self, payload=None):
        self.payload = payload or png_bytes()
        self.calls = []

    def capture(self, rect):
        self.calls.append(rect)
        return self.payload


class FakeVisionBackend:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def analyze(self, image, prompt):
        self.calls.append((image, prompt))
        return VisionResult(
            text=self.response,
            model="fake-vision-model",
            input_bytes=image.original_bytes,
            width=image.width,
            height=image.height,
            processing_seconds=0.012,
        )


def make_bridge(response, *, rules=(), profiles=None, manager=None, privacy_masks=()):
    capture_backend = FakeCaptureBackend()
    lm = LorkspaceModule(
        WorkspaceConfig(
            workspace_id="workspace:test",
            areas=(WorkspaceArea("assigned-area", WorkspaceRect(0, 0, 48, 32), privacy_masks=privacy_masks),),
            enabled=True,
            minimum_capture_interval_seconds=0,
        ),
        capture_backend,
        clock=lambda: NOW,
    )
    # Host owns the module lifecycle in deployment; tests use a fake backend.
    lm.running = True
    vision_backend = FakeVisionBackend(response)
    vision = VisionService(vision_backend)
    bridge = WorkspacePerceptionBridge(
        lm,
        vision,
        signal_rules=rules,
        profiles=profiles,
        episode_manager=manager,
        allow_custom_backend=True,
        clock=lambda: NOW + timedelta(seconds=2),
    )
    return bridge, capture_backend, vision_backend


def make_profile():
    return ProfileDefinition(
        profile_id="profile:workspace-error",
        name="Workspace error pattern",
        version="1.0.0",
        description="Synthetic profile used only to verify typed bridge integration.",
        required_dimensions=("goal_relevance",),
        optional_dimensions=(),
        conditions=(
            ProfileCondition(
                condition_id="condition:workspace-goal",
                dimension="goal_relevance",
                operator=ProfileConditionOperator.GREATER_OR_EQUAL,
                expected=0.5,
                required=True,
                scale=NumericScale(0.0, 1.0),
            ),
        ),
        valid_event_types=("task.error_detected",),
        component_template={"components": {"kind": "workspace-event-pattern"}},
        created_by="hea.tests",
        evidence_policy=EvidencePolicy(
            allowed_statuses=(EvidenceStatus.INFERRED,),
            minimum_provenance_refs=1,
        ),
        foundation_refs=("foundation:workspace-test",),
        created_at=NOW - timedelta(days=1),
    )


class WorkspaceBridgePipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_explicit_capture_becomes_structured_inferred_event(self):
        bridge, capture, vision = make_bridge(response_for(error_signal()))
        result = await bridge.capture_and_evaluate("assigned-area")

        self.assertEqual(len(capture.calls), 1)
        self.assertEqual(len(vision.calls), 1)
        self.assertEqual(result.observation.area_id, "assigned-area")
        self.assertEqual(result.observation.frame_width, 48)
        self.assertEqual(len(result.observation.signals), 1)
        signal = result.observation.signals[0]
        self.assertIs(signal.kind, WorkspaceVisualSignalKind.ERROR_INDICATOR)
        self.assertIs(signal.evidence_status, EvidenceStatus.INFERRED)
        self.assertEqual(signal.region.x, 0.1)
        self.assertEqual(signal.region.y, 0.2)

        hypothesis, = result.hypotheses
        self.assertEqual(hypothesis.event.event_type, "workspace.error_indicator")
        self.assertIs(hypothesis.appraisal.profile.dimensions["goal_relevance"].status, EvidenceStatus.UNKNOWN)
        self.assertEqual(hypothesis.event.provenance.origin, "desktop.efes_bridge")
        self.assertEqual(hypothesis.event.payload["perception"]["signal_kind"], "error_indicator")
        self.assertNotIn("text", hypothesis.event.payload["perception"])
        self.assertNotIn("emotion", hypothesis.event.payload["perception"])
        self.assertFalse(hasattr(result, "image_bytes"))
        self.assertFalse(hasattr(result, "vision_text"))
        self.assertIn("infer emotion", vision.calls[0][1])

    async def test_applied_privacy_masks_are_visible_in_metadata_and_event_provenance(self):
        mask = WorkspacePrivacyMask(
            "mask:private-panel", x=0.0, y=0.0, width=0.2, height=0.2
        )
        bridge, _, _ = make_bridge(
            response_for(error_signal()),
            privacy_masks=(mask,),
        )
        result = await bridge.capture_and_evaluate("assigned-area")
        self.assertEqual(result.observation.privacy_masks_applied, ("mask:private-panel",))
        self.assertIn(
            "mask:private-panel",
            result.hypotheses[0].event.payload["perception"]["privacy_masks_applied"],
        )

    async def test_empty_signal_array_produces_observation_without_events(self):
        bridge, capture, _ = make_bridge(response_for())
        result = await bridge.capture_and_evaluate("assigned-area")
        self.assertEqual(len(capture.calls), 1)
        self.assertEqual(result.observation.signals, ())
        self.assertEqual(result.hypotheses, ())

    async def test_explicit_rule_flows_through_appraisal_profile_and_episode_manager(self):
        rule = WorkspaceSignalRule(
            WorkspaceVisualSignalKind.ERROR_INDICATOR,
            "task.error_detected",
            {"goal_relevance": 0.8},
        )
        bridge, _, _ = make_bridge(
            response_for(error_signal()),
            rules=(rule,),
            profiles=(make_profile(),),
            manager=EpisodeManager(),
        )
        result = await bridge.capture_and_evaluate("assigned-area")
        hypothesis, = result.hypotheses

        dimension = hypothesis.appraisal.profile.dimensions["goal_relevance"]
        self.assertEqual(dimension.value, 0.8)
        self.assertIs(dimension.status, EvidenceStatus.INFERRED)
        self.assertEqual(len(hypothesis.profile_matches), 1)
        self.assertEqual(hypothesis.profile_matches[0].match_status.value, "match")
        self.assertIsNotNone(hypothesis.episode_update)
        self.assertEqual(len(hypothesis.episode_update.created), 1)
        episode = hypothesis.episode_update.created[0]
        self.assertTrue(any(item.name == "profile_template" for item in episode.components))

    async def test_missing_appraisal_rule_values_remain_unknown(self):
        rule = WorkspaceSignalRule(
            WorkspaceVisualSignalKind.ERROR_INDICATOR,
            "task.error_detected",
            {},
        )
        bridge, _, _ = make_bridge(response_for(error_signal()), rules=(rule,))
        result = await bridge.capture_and_evaluate("assigned-area")
        dimension = result.hypotheses[0].appraisal.profile.dimensions["goal_relevance"]
        self.assertIs(dimension.status, EvidenceStatus.UNKNOWN)
        self.assertIsNone(dimension.value)
        self.assertIsNone(dimension.confidence)

    async def test_vision_output_is_not_retained_in_public_result(self):
        private_model_text = response_for(error_signal())
        bridge, _, _ = make_bridge(private_model_text)
        result = await bridge.capture_and_evaluate("assigned-area")
        self.assertNotIn(private_model_text, repr(result))
        self.assertNotIn("raw_response", result.observation.to_dict())
        self.assertFalse(result.observation.to_dict()["image_bytes_retained"])

    async def test_markdown_wrapped_or_freeform_model_output_is_rejected(self):
        fence = chr(96) * 3
        malformed_values = (
            "Here is the result: " + response_for(error_signal()),
            fence + "json\n" + response_for(error_signal()) + "\n" + fence,
        )
        for malformed in malformed_values:
            bridge, _, _ = make_bridge(malformed)
            with self.subTest(malformed=malformed[:20]):
                with self.assertRaises(WorkspacePerceptionFormatError):
                    await bridge.capture_and_evaluate("assigned-area")

    async def test_unknown_signal_kind_and_unexpected_fields_are_rejected(self):
        malformed_values = (
            response_for({"kind": "person_detected", "region": error_signal()["region"]}),
            json.dumps({
                "schema": PERCEPTION_SCHEMA,
                "signals": [dict(error_signal(), description="visible secret text")],
            }),
            json.dumps({"schema": PERCEPTION_SCHEMA, "signals": [], "extra": "not allowed"}),
        )
        for malformed in malformed_values:
            bridge, _, _ = make_bridge(malformed)
            with self.subTest(malformed=malformed[:40]):
                with self.assertRaises(WorkspacePerceptionFormatError):
                    await bridge.capture_and_evaluate("assigned-area")

    async def test_invalid_coordinates_and_excessive_signal_count_are_rejected(self):
        invalid_region = error_signal({
            "x": 0.8, "y": 0.2, "width": 0.3, "height": 0.2,
        })
        excessive = response_for(*(error_signal() for _ in range(17)))
        for malformed in (response_for(invalid_region), excessive):
            bridge, _, _ = make_bridge(malformed)
            with self.subTest(malformed=malformed[:40]):
                with self.assertRaises(WorkspacePerceptionFormatError):
                    await bridge.capture_and_evaluate("assigned-area")

    async def test_excessively_nested_json_is_rejected_as_a_format_error(self):
        nested = "[" * 1200 + "0" + "]" * 1200
        malformed = (
            '{"schema":"hea.workspace-observation.v1",'
            '"signals":' + nested + '}'
        )
        bridge, _, _ = make_bridge(malformed)
        with self.assertRaises(WorkspacePerceptionFormatError):
            await bridge.capture_and_evaluate("assigned-area")

    async def test_duplicate_json_object_keys_are_rejected(self):
        malformed = (
            '{"schema":"hea.workspace-observation.v1",'
            '"schema":"hea.workspace-observation.v1","signals":[]}'
        )
        bridge, _, _ = make_bridge(malformed)
        with self.assertRaises(WorkspacePerceptionFormatError):
            await bridge.capture_and_evaluate("assigned-area")

    async def test_unassigned_area_or_disabled_lm_is_not_bypassed(self):
        bridge, capture, _ = make_bridge(response_for())
        with self.assertRaises(WorkspaceError):
            await bridge.capture_and_evaluate("not-assigned")
        self.assertEqual(capture.calls, [])
        bridge.lm.config = WorkspaceConfig(
            workspace_id="workspace:test",
            areas=(WorkspaceArea("assigned-area", WorkspaceRect(0, 0, 48, 32)),),
            enabled=False,
            minimum_capture_interval_seconds=0,
        )
        with self.assertRaises(WorkspaceError):
            await bridge.capture_and_evaluate("assigned-area")
        self.assertEqual(capture.calls, [])

    def test_visual_signal_rejects_string_as_provenance_sequence(self):
        from hea.desktop.efes_bridge import WorkspaceVisualSignal, NormalizedVisualRegion
        with self.assertRaises(WorkspacePerceptionFormatError):
            WorkspaceVisualSignal(
                signal_id="signal:invalid-provenance",
                kind=WorkspaceVisualSignalKind.ERROR_INDICATOR,
                region=NormalizedVisualRegion(0.1, 0.1, 0.2, 0.2),
                evidence_status=EvidenceStatus.INFERRED,
                provenance="frame:looks-like-a-sequence",
            )

    def test_custom_vision_backend_requires_explicit_opt_in(self):
        capture_backend = FakeCaptureBackend()
        lm = LorkspaceModule(
            WorkspaceConfig(
                workspace_id="workspace:test",
                areas=(WorkspaceArea("assigned-area", WorkspaceRect(0, 0, 48, 32)),),
                enabled=True,
                minimum_capture_interval_seconds=0,
            ),
            capture_backend,
        )
        vision = VisionService(FakeVisionBackend(response_for()))
        with self.assertRaises(WorkspacePerceptionConfigurationError):
            WorkspacePerceptionBridge(lm, vision)
        bridge = WorkspacePerceptionBridge(lm, vision, allow_custom_backend=True)
        self.assertIsInstance(bridge, WorkspacePerceptionBridge)

    def test_episode_manager_requires_an_explicit_profile_catalog(self):
        capture_backend = FakeCaptureBackend()
        lm = LorkspaceModule(
            WorkspaceConfig(
                workspace_id="workspace:test",
                areas=(WorkspaceArea("assigned-area", WorkspaceRect(0, 0, 48, 32)),),
                enabled=True,
                minimum_capture_interval_seconds=0,
            ),
            capture_backend,
        )
        vision = VisionService(FakeVisionBackend(response_for()))
        with self.assertRaises(WorkspacePerceptionConfigurationError):
            WorkspacePerceptionBridge(lm, vision, episode_manager=EpisodeManager(), allow_custom_backend=True)

    def test_invalid_or_duplicate_signal_rules_are_rejected(self):
        capture_backend = FakeCaptureBackend()
        lm = LorkspaceModule(
            WorkspaceConfig(
                workspace_id="workspace:test",
                areas=(WorkspaceArea("assigned-area", WorkspaceRect(0, 0, 48, 32)),),
                enabled=True,
                minimum_capture_interval_seconds=0,
            ),
            capture_backend,
        )
        vision = VisionService(FakeVisionBackend(response_for()))
        duplicate = WorkspaceSignalRule(
            WorkspaceVisualSignalKind.ERROR_INDICATOR,
            "task.error_detected",
            {},
        )
        with self.assertRaises(WorkspacePerceptionConfigurationError):
            WorkspacePerceptionBridge(lm, vision, signal_rules=(duplicate, duplicate), allow_custom_backend=True)
        invalid_value = WorkspaceSignalRule(
            WorkspaceVisualSignalKind.ERROR_INDICATOR,
            "task.error_detected",
            {"goal_relevance": 2.0},
        )
        with self.assertRaises(WorkspacePerceptionConfigurationError):
            WorkspacePerceptionBridge(lm, vision, signal_rules=(invalid_value,), allow_custom_backend=True)


if __name__ == "__main__":
    unittest.main()
