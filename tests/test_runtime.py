"""Integrated runtime tests using mock LLM and synthetic encrypted records."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest

from hea.acp import ACPBudget, ACPEngine, Candidate, OperationContext, OperationRegistry, OperationResult
from hea.core.config import HEAConfig, SecurityConfig
from hea.efes import AppraisalInput, AffectSnapshot, AffectVector
from hea.avatar import JsonFileAvatarBackend, JsonFileAvatarConfig, Viseme
from hea.identity import ClaimType, EvidenceReference, IdentityPolicy, IdentityProposal
from hea.llm import GenerationResult, LLMService, MockLLMBackend, TokenUsage
from hea.memory import EncryptedMemoryStore, KDFParameters, MemoryKind
from hea.runtime import HEARuntime, RuntimeErrorHEA, RuntimeState
from hea.vision import VisionImageConfig, VisionResult
from hea.speech import (
    SpeechArtifact, Transcript, VADResult, SpeechInterval,
    TurnReason, TurnState, SpeechInputError,
)


FAST_KDF = KDFParameters(time_cost=1, memory_cost_kib=8192, parallelism=1)
PASSPHRASE = "synthetic-integrated-runtime-passphrase"


def config_without_audit() -> HEAConfig:
    return replace(HEAConfig(), security=SecurityConfig(audit_log_path="unused-audit.jsonl", audit_required=False))


class NoOpInternalOperation:
    async def execute(self, candidate: Candidate, context: OperationContext) -> OperationResult:
        return OperationResult(summary="synthetic operation completed", tokens_used=candidate.estimated_tokens)


class StubSTTBackend:
    async def transcribe(self, audio_path):
        return Transcript(
            text="synthetic transcript text", language_hint="es", model="stub-stt",
            input_bytes=4096, processing_seconds=0.25,
        )


class StubTTSBackend:
    async def synthesize(self, text, output_path):
        path = Path(output_path)
        path.write_bytes(b"synthetic wav placeholder")
        return SpeechArtifact(
            path=path, size_bytes=path.stat().st_size, duration_seconds=0.5,
            sample_rate=16000, channels=1, sample_width_bytes=2, model="stub-tts",
        )


class StubVADBackend:
    async def detect(self, audio_path):
        return VADResult(
            intervals=(SpeechInterval(160, 1600, 16000),),
            sample_rate=16000, audio_duration_seconds=1.0,
            input_bytes=32044, processing_seconds=0.01, model="stub-vad",
        )


class StubVisionBackend:
    async def analyze(self, image, prompt):
        return VisionResult(
            text="A synthetic blue square.", model="stub-vlm",
            input_bytes=image.original_bytes, width=image.width, height=image.height,
            processing_seconds=0.01, untrusted=True,
        )


class RuntimeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.memory = None

    def tearDown(self):
        if self.memory is not None and not getattr(self.memory, "_closed", False):
            self.memory.close()
        self.temp.cleanup()

    def make_memory(self):
        self.memory = EncryptedMemoryStore.create(self.root / "memory.sqlite3", PASSPHRASE, kdf=FAST_KDF)
        return self.memory

    async def test_runtime_starts_stops_and_reports_features(self):
        runtime = HEARuntime(config_without_audit(), llm_backend=MockLLMBackend(["hello from mock"]))
        self.assertEqual(runtime.state, RuntimeState.CREATED)
        await runtime.start()
        self.assertEqual(runtime.state, RuntimeState.RUNNING)
        health = runtime.health()
        self.assertTrue(health["healthy"])
        self.assertTrue(health["features"]["chat"])
        self.assertFalse(health["features"]["memory"])
        self.assertTrue(health["features"]["efes"])
        await runtime.stop()
        self.assertEqual(runtime.state, RuntimeState.STOPPED)
        await runtime.stop()

    async def test_efes_chat_style_uses_runtime_affect_snapshot_when_enabled(self):
        class CaptureBackend:
            def __init__(self):
                self.requests = []
            async def generate(self, request):
                self.requests.append(request)
                return GenerationResult("style-aware response", "capture", TokenUsage())

        backend = CaptureBackend()
        runtime = HEARuntime(config_without_audit(), llm_backend=backend)
        await runtime.start()
        session = runtime.new_chat_session()
        runtime.set_efes_chat_style(True)
        await runtime.update_affect(AppraisalInput(
            event_id="runtime-style-test", source="test.objective_metadata",
            relevance=0.1, novelty=0.1, goal_congruence=-0.8,
            controllability=0.2, certainty=0.9, prediction_error=-0.5,
        ), elapsed_seconds=8.0)
        await runtime.send_text(session, "Explain this", use_memory=False)
        system_message = backend.requests[-1].messages[0]
        self.assertIn("PRESENTATION STYLE ONLY", system_message.content)
        self.assertIn("detail=expanded", system_message.content)
        runtime.set_efes_chat_style(False)
        await runtime.send_text(session, "Explain this again", use_memory=False)
        self.assertNotIn("PRESENTATION STYLE ONLY", backend.requests[-1].messages[0].content)
        await runtime.stop()

    async def test_start_is_idempotent_but_runtime_cannot_restart_after_stop(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        await runtime.start()
        await runtime.stop()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.start()


    async def test_avatar_bridge_writes_numeric_state_and_emits_metadata_only_event(self):
        state_path = self.root / "avatar-state.json"
        runtime = HEARuntime(
            config_without_audit(),
            avatar_backend=JsonFileAvatarBackend(JsonFileAvatarConfig(state_path)),
        )
        await runtime.start()
        self.assertTrue(runtime.features.avatar)
        self.assertIn("runtime.avatar", runtime.health()["modules"])
        subscription = await runtime.host.event_bus.subscribe({"runtime.avatar.updated"})
        snapshot = AffectSnapshot(
            AffectVector(valence=0.4, arousal=0.6, dominance=0.2),
            "2026-12-25T12:00:00+00:00",
            "synthetic.runtime.avatar",
        )
        receipt = await runtime.apply_avatar_state(snapshot, elapsed_seconds=0.25, viseme=Viseme.E)
        event = await subscription.get()
        self.assertTrue(state_path.is_file())
        self.assertEqual(receipt.sequence, 1)
        self.assertEqual(event.payload["sequence"], 1)
        self.assertEqual(event.payload["viseme"], "E")
        self.assertNotIn("path", event.payload)
        self.assertNotIn("text", event.payload)
        await runtime.stop()


    async def test_vision_bridge_uses_explicit_image_and_emits_metadata_only_event(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow vision extra is not installed")
        image_path = self.root / "synthetic-image.png"
        Image.new("RGB", (32, 24), (20, 60, 180)).save(image_path, format="PNG")
        runtime = HEARuntime(config_without_audit(), vision_backend=StubVisionBackend())
        await runtime.start()
        self.assertTrue(runtime.features.vision)
        self.assertIn("runtime.vision", runtime.health()["modules"])
        subscription = await runtime.host.event_bus.subscribe({"runtime.vision.completed"})
        result = await runtime.analyze_image_file(image_path, "Describe the synthetic image.")
        event = await subscription.get()
        self.assertTrue(result.untrusted)
        self.assertEqual(result.text, "A synthetic blue square.")
        self.assertEqual(event.payload["width"], 32)
        self.assertEqual(event.payload["height"], 24)
        self.assertNotIn("path", event.payload)
        self.assertNotIn("text", event.payload)
        self.assertNotIn("prompt", event.payload)
        self.assertNotIn("memory", event.payload)
        await runtime.stop()

    async def test_vision_is_unavailable_without_explicit_backend(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        self.assertFalse(runtime.features.vision)
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.analyze_image_file(self.root / "not-used.png")
        await runtime.stop()

    async def test_vision_image_config_requires_backend(self):
        with self.assertRaises(ValueError):
            HEARuntime(config_without_audit(), vision_image_config=VisionImageConfig())

    async def test_avatar_bridge_is_unavailable_without_backend(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        self.assertFalse(runtime.features.avatar)
        snapshot = AffectSnapshot(
            AffectVector(), "2026-12-25T12:00:00+00:00", "synthetic.runtime.no-avatar"
        )
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.apply_avatar_state(snapshot)
        await runtime.stop()

    async def test_chat_returns_reply_and_publishes_metadata_only_event(self):
        backend = MockLLMBackend(["synthetic response"])
        runtime = HEARuntime(config_without_audit(), llm_backend=backend)
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"runtime.chat.completed"})
        session = runtime.new_chat_session()
        reply = await runtime.send_text(session, "synthetic question")
        event = await subscription.get()
        self.assertEqual(reply.content, "synthetic response")
        self.assertEqual(event.payload["session_id"], session.session_id)
        self.assertEqual(event.payload["memory_references"], 0)
        self.assertNotIn("content", event.payload)
        await session.close()
        await runtime.stop()

    async def test_chat_memory_is_not_used_unless_explicitly_enabled(self):
        memory = self.make_memory()
        memory.add(MemoryKind.SEMANTIC, "synthetic fact about a silver comet", source="fixture", sensitivity="INTERNAL")
        backend = MockLLMBackend(["no memory", "memory was requested"])
        runtime = HEARuntime(config_without_audit(), llm_backend=backend, memory=memory)
        await runtime.start()
        session = runtime.new_chat_session()
        first = await runtime.send_text(session, "What is a comet?")
        second = await runtime.send_text(session, "What is a silver comet?", use_memory=True)
        self.assertEqual(first.memory_record_ids, ())
        self.assertGreaterEqual(len(second.memory_record_ids), 1)
        await runtime.stop()

    async def test_chat_is_unavailable_without_llm_backend(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        with self.assertRaises(RuntimeErrorHEA):
            runtime.new_chat_session()
        await runtime.stop()

    async def test_efes_updates_and_publishes_bounded_vector(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"runtime.efes.updated"})
        appraisal = AppraisalInput(
            event_id="event.synthetic.runtime",
            source="runtime.test",
            relevance=0.9,
            novelty=0.7,
            goal_congruence=0.8,
            controllability=0.7,
            certainty=0.9,
            prediction_error=0.5,
        )
        snapshot = await runtime.update_affect(appraisal)
        event = await subscription.get()
        self.assertEqual(event.payload["algorithm"], snapshot.algorithm_version)
        self.assertTrue(-1.0 <= snapshot.vector.valence <= 1.0)
        self.assertTrue(0.0 <= snapshot.vector.arousal <= 1.0)
        await runtime.stop()

    async def test_efes_persistence_requires_memory_and_is_opt_in(self):
        with self.assertRaises(ValueError):
            HEARuntime(config_without_audit(), persist_efes=True)
        runtime_without = HEARuntime(config_without_audit())
        self.assertFalse(runtime_without.features.efes_persistence)
        await runtime_without.start()
        await runtime_without.stop()
        runtime_with = HEARuntime(config_without_audit(), memory=self.make_memory(), persist_efes=True)
        self.assertTrue(runtime_with.features.efes_persistence)
        await runtime_with.start()
        await runtime_with.update_affect(AppraisalInput(
            event_id="event.synthetic.persist",
            source="runtime.test",
            relevance=0.5,
            novelty=0.4,
            goal_congruence=0.3,
            controllability=0.5,
            certainty=0.8,
            prediction_error=0.2,
        ))
        self.assertTrue(any(r.source == "hea.efes.state.v1" for r in self.memory.list_records()))
        await runtime_with.stop()

    async def test_acp_is_unavailable_without_explicit_engine(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.run_acp_cycle([])
        await runtime.stop()

    async def test_acp_cycle_runs_only_injected_registered_internal_operation(self):
        registry = OperationRegistry()
        registry.register("internal.noop", NoOpInternalOperation())
        registry.seal()
        acp = ACPEngine(registry, budget=ACPBudget(topic_cooldown_seconds=0))
        runtime = HEARuntime(config_without_audit(), acp=acp)
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"runtime.acp.completed"})
        candidate = Candidate(
            candidate_id="candidate.synthetic.001",
            operation_id="internal.noop",
            topic_key="synthetic.topic",
            duplicate_key="synthetic.key.001",
            utility=0.9,
            novelty=0.8,
            risk=0.0,
            estimated_tokens=10,
            estimated_seconds=1.0,
            payload_json='{"kind":"synthetic"}',
        )
        report = await runtime.run_acp_cycle([candidate])
        event = await subscription.get()
        self.assertEqual(report.steps_used, 1)
        self.assertEqual(event.payload["cycle_id"], report.cycle_id)
        await runtime.stop()

    async def test_identity_claim_submission_publishes_metadata_event(self):
        memory = self.make_memory()
        first = memory.add(MemoryKind.EPISODIC, "synthetic first observation", source="runtime-test", confidence=0.98, sensitivity="INTERNAL")
        second = memory.add(MemoryKind.SEMANTIC, "synthetic second observation", source="runtime-test", confidence=0.96, sensitivity="INTERNAL")
        policy = IdentityPolicy(min_observation_days=1)
        runtime = HEARuntime(config_without_audit(), memory=memory, identity_policy=policy)
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"runtime.identity.changed"})
        proposal = IdentityProposal(
            claim_type=ClaimType.CONFIGURATION,
            attribute="runtime.integration",
            value="integrated runtime test passed",
            evidence=(EvidenceReference(first.record_id, first.version), EvidenceReference(second.record_id, second.version)),
        )
        claim, assessment = await runtime.submit_identity(proposal)
        event = await subscription.get()
        self.assertTrue(assessment.accepted)
        self.assertEqual(event.payload["claim_id"], claim.claim_id)
        self.assertNotIn("value", event.payload)
        await runtime.stop()

    async def test_identity_is_unavailable_without_memory(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.submit_identity(None)
        await runtime.stop()

    async def test_injected_memory_is_not_closed_by_default(self):
        memory = self.make_memory()
        runtime = HEARuntime(config_without_audit(), memory=memory)
        await runtime.start()
        await runtime.stop()
        self.assertEqual(memory.record_count, 0)

    async def test_owned_memory_is_closed_on_stop_when_requested(self):
        memory = self.make_memory()
        runtime = HEARuntime(config_without_audit(), memory=memory, close_memory_on_stop=True)
        await runtime.start()
        await runtime.stop()
        with self.assertRaises(Exception):
            _ = memory.record_count

    async def test_speech_backends_are_opt_in_and_emit_metadata_only_events(self):
        runtime = HEARuntime(
            config_without_audit(), stt_backend=StubSTTBackend(), tts_backend=StubTTSBackend()
        )
        self.assertTrue(runtime.features.stt)
        self.assertTrue(runtime.features.tts)
        await runtime.start()
        stt_sub = await runtime.host.event_bus.subscribe({"runtime.speech.transcribed"})
        tts_sub = await runtime.host.event_bus.subscribe({"runtime.speech.synthesized"})
        transcript = await runtime.transcribe_audio(self.root / "input.wav")
        transcript_event = await stt_sub.get()
        artifact = await runtime.synthesize_speech(transcript.text, self.root / "output.wav")
        tts_event = await tts_sub.get()
        self.assertEqual(transcript.text, "synthetic transcript text")
        self.assertEqual(artifact.path, self.root / "output.wav")
        self.assertNotIn("text", transcript_event.payload)
        self.assertNotIn("path", tts_event.payload)
        self.assertNotIn("synthetic transcript text", str(transcript_event.payload))
        self.assertIn("runtime.stt", runtime.health()["modules"])
        self.assertIn("runtime.tts", runtime.health()["modules"])
        await runtime.stop()

    async def test_speech_methods_are_unavailable_without_backends(self):
        runtime = HEARuntime(config_without_audit())
        self.assertFalse(runtime.features.stt)
        self.assertFalse(runtime.features.tts)
        await runtime.start()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.transcribe_audio(self.root / "input.wav")
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.synthesize_speech("hello", self.root / "output.wav")
        await runtime.stop()


    async def test_vad_backend_is_opt_in_and_emits_metadata_only_event(self):
        runtime = HEARuntime(config_without_audit(), vad_backend=StubVADBackend())
        self.assertTrue(runtime.features.vad)
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"runtime.vad.completed"})
        result = await runtime.detect_speech(self.root / "synthetic.wav")
        event = await subscription.get()
        self.assertEqual(len(result.intervals), 1)
        self.assertEqual(event.payload["segment_count"], 1)
        self.assertNotIn("path", event.payload)
        self.assertNotIn("transcript", event.payload)
        self.assertIn("runtime.vad", runtime.health()["modules"])
        await runtime.stop()

    async def test_vad_is_unavailable_without_backend(self):
        runtime = HEARuntime(config_without_audit())
        self.assertFalse(runtime.features.vad)
        await runtime.start()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.detect_speech(self.root / "synthetic.wav")
        await runtime.stop()

    async def test_turn_controller_publishes_metadata_and_interrupt_flag(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        subscription = await runtime.host.event_bus.subscribe({"runtime.turn.changed"})
        await runtime.transition_turn(TurnState.LISTENING, TurnReason.SESSION_STARTED)
        await subscription.get()
        await runtime.transition_turn(TurnState.PROCESSING, TurnReason.UTTERANCE_READY)
        await subscription.get()
        await runtime.transition_turn(TurnState.SPEAKING, TurnReason.RESPONSE_READY)
        await subscription.get()
        await runtime.transition_turn(TurnState.INTERRUPTED, TurnReason.USER_BARGE_IN)
        event = await subscription.get()
        self.assertEqual(runtime.turn_state, TurnState.INTERRUPTED)
        self.assertTrue(runtime.output_cancel_required)
        self.assertEqual(event.payload["reason_code"], "user_barge_in")
        self.assertNotIn("text", event.payload)
        await runtime.transition_turn(TurnState.LISTENING, TurnReason.SESSION_STARTED)
        self.assertFalse(runtime.output_cancel_required)
        await runtime.stop()

    async def test_turn_controller_rejects_illegal_runtime_transition(self):
        runtime = HEARuntime(config_without_audit())
        await runtime.start()
        with self.assertRaises(SpeechInputError):
            await runtime.transition_turn(TurnState.SPEAKING, TurnReason.RESPONSE_READY)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()

    async def test_health_exposes_only_feature_flags_and_module_states(self):
        memory = self.make_memory()
        runtime = HEARuntime(config_without_audit(), memory=memory, llm_backend=MockLLMBackend())
        await runtime.start()
        health = runtime.health()
        self.assertTrue(health["healthy"])
        self.assertIn("runtime.efes", health["modules"])
        self.assertIn("runtime.memory", health["modules"])
        self.assertNotIn("passphrase", str(health).lower())
        await runtime.stop()


class RuntimeDesktopTests(unittest.IsolatedAsyncioTestCase):
    def make_modules(self):
        from hea.desktop import (
            CursorConfig, LorkspaceModule, LRMM, WorkspaceArea,
            WorkspaceConfig, WorkspaceRect,
        )

        class CaptureBackend:
            def capture(self, rect):
                return b"unused"

        class CursorBackend:
            def get_position(self):
                return 1, 1

            def move_to(self, x, y):
                pass

        lm = LorkspaceModule(
            WorkspaceConfig("test", (WorkspaceArea("main", WorkspaceRect(0, 0, 20, 20)),)),
            CaptureBackend(),
        )
        return lm, LRMM(lm, CursorBackend(), CursorConfig())

    async def test_desktop_modules_follow_runtime_lifecycle(self):
        lm, cursor = self.make_modules()
        runtime = HEARuntime(config_without_audit(), workspace_module=lm, cursor_module=cursor)
        self.assertTrue(runtime.features.lm)
        self.assertTrue(runtime.features.lrmm)
        await runtime.start()
        try:
            self.assertTrue(lm.running)
            self.assertTrue(cursor.running)
            self.assertIn("desktop.lm", runtime.health()["modules"])
            self.assertIn("desktop.lrmm", runtime.health()["modules"])
        finally:
            await runtime.stop()
        self.assertFalse(lm.running)
        self.assertFalse(cursor.running)

    async def test_desktop_modules_must_be_paired(self):
        lm, cursor = self.make_modules()
        other_lm, _ = self.make_modules()
        with self.assertRaises(ValueError):
            HEARuntime(config_without_audit(), workspace_module=lm)
        with self.assertRaises(ValueError):
            HEARuntime(config_without_audit(), workspace_module=other_lm, cursor_module=cursor)

    async def test_workspace_perception_uses_shared_vision_and_cursor(self):
        from io import BytesIO
        from PIL import Image
        from unittest.mock import patch

        lm, cursor = self.make_modules()
        lm.config = replace(lm.config, enabled=True, minimum_capture_interval_seconds=0)
        cursor.config = replace(cursor.config, enabled=True)
        image = BytesIO()
        Image.new("RGB", (20, 20), "blue").save(image, format="PNG")

        class Capture:
            def capture(self, rect):
                return image.getvalue()

        class Vision:
            async def analyze(self, image, prompt):
                return VisionResult(
                    text='{"schema":"hea.workspace-observation.v1","signals":[]}',
                    model="fake-vision", input_bytes=image.original_bytes,
                    width=image.width, height=image.height, processing_seconds=0.01,
                )

        lm.backend = Capture()
        runtime = HEARuntime(
            config_without_audit(), workspace_module=lm, cursor_module=cursor,
            vision_backend=Vision(), workspace_perception=True,
            workspace_allow_custom_vision=True,
        )
        self.assertIs(runtime.workspace_perception_bridge.vision_service, runtime.vision_service)
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.evaluate_workspace("main")
        await runtime.start()
        try:
            async def run_inline(function, *args, **kwargs):
                return function(*args, **kwargs)

            with patch("hea.desktop.efes_bridge.asyncio.to_thread", run_inline):
                result = await runtime.evaluate_workspace("main", include_cursor=True)
                self.assertEqual(result.cursor_position.frame_id, result.observation.frame_id)
                self.assertEqual(result.hypotheses, ())
                plain = await runtime.evaluate_workspace("main")
                self.assertIsNone(plain.cursor_position)
                with patch.object(cursor.backend, "get_position", return_value=(100, 100)):
                    outside = await runtime.evaluate_workspace("main", include_cursor=True)
                self.assertIsNone(outside.cursor_position)
        finally:
            await runtime.stop()

    async def test_workspace_perception_requires_vision(self):
        lm, cursor = self.make_modules()
        with self.assertRaises(ValueError):
            HEARuntime(
                config_without_audit(), workspace_module=lm, cursor_module=cursor,
                workspace_perception=True,
            )


if __name__ == "__main__":
    unittest.main()
