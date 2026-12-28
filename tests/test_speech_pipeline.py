"""File-based VAD → STT → chat → TTS integration tests."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
import wave

from hea.core.config import HEAConfig, SecurityConfig
from hea.llm import MockLLMBackend
from hea.runtime import HEARuntime, RuntimeErrorHEA
from hea.speech import (
    SpeechArtifact,
    SpeechInputError,
    SpeechPipelineConfig,
    SpeechTurnResult,
    Transcript,
    TurnReason,
    TurnState,
    VADResult,
    SpeechInterval,
)


def config_without_audit() -> HEAConfig:
    return replace(HEAConfig(), security=SecurityConfig(audit_log_path="unused-audit.jsonl", audit_required=False))


def make_input_wav(path: Path, *, sample_rate: int = 16000, frames: int | None = None) -> int:
    frames = frames or sample_rate
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"\x00\x00" * frames)
    return path.stat().st_size


class StubVAD:
    def __init__(self, intervals=None, *, bad_size=None):
        self.intervals = tuple(intervals if intervals is not None else (SpeechInterval(160, 1600, 16000),))
        self.bad_size = bad_size
        self.calls = 0

    async def detect(self, audio_path):
        self.calls += 1
        size = Path(audio_path).stat().st_size
        return VADResult(
            intervals=self.intervals,
            sample_rate=16000,
            audio_duration_seconds=1.0,
            input_bytes=self.bad_size if self.bad_size is not None else size,
            processing_seconds=0.001,
            model="stub-vad",
        )


class StubSTT:
    def __init__(self, text="voice input synthetic"):
        self.text = text
        self.paths = []

    async def transcribe(self, audio_path):
        path = Path(audio_path)
        self.paths.append(path)
        with wave.open(str(path), "rb") as wav:
            assert wav.getnchannels() == 1
            assert wav.getsampwidth() == 2
            assert wav.getframerate() == 16000
            assert wav.getnframes() == 1440
        return Transcript(
            text=self.text,
            language_hint="es",
            model="stub-stt",
            input_bytes=path.stat().st_size,
            processing_seconds=0.001,
        )


class StubTTS:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.calls = 0

    async def synthesize(self, text, output_path):
        self.calls += 1
        if self.fail:
            raise RuntimeError("synthetic TTS failure")
        path = Path(output_path)
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            wav.writeframes(b"\x00\x00" * 8000)
        return SpeechArtifact(
            path=path,
            size_bytes=path.stat().st_size,
            duration_seconds=0.5,
            sample_rate=16000,
            channels=1,
            sample_width_bytes=2,
            model="stub-tts",
        )


class SpeechPipelineTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.source = self.root / "input.wav"
        self.output = self.root / "outputs"
        self.output.mkdir()
        self.input_size = make_input_wav(self.source)

    def tearDown(self):
        self.temp.cleanup()

    def build_runtime(self, *, vad=None, stt=None, tts=None, responses=None, pipeline_config=None):
        self.vad = vad or StubVAD()
        self.stt = stt or StubSTT()
        self.tts = tts or StubTTS()
        self.runtime = HEARuntime(
            config_without_audit(),
            llm_backend=MockLLMBackend(responses or ["synthetic audio response"]),
            vad_backend=self.vad,
            stt_backend=self.stt,
            tts_backend=self.tts,
            speech_pipeline_config=pipeline_config,
        )
        return self.runtime

    async def test_end_to_end_writes_output_and_waits_for_external_playback(self):
        runtime = self.build_runtime()
        await runtime.start()
        event_sub = await runtime.host.event_bus.subscribe({"runtime.speech_pipeline.completed"})
        session = runtime.new_chat_session()
        report = await runtime.process_voice_file(session, self.source, self.output)
        event = await event_sub.get()

        self.assertEqual(report.input_bytes, self.input_size)
        self.assertEqual(report.segments_detected, 1)
        self.assertEqual(report.skipped_segments, 0)
        self.assertEqual(len(report.processed_turns), 1)
        self.assertIsInstance(report.processed_turns[0], SpeechTurnResult)
        self.assertEqual(runtime.turn_state, TurnState.OUTPUT_READY)
        self.assertFalse(runtime.output_cancel_required)
        self.assertTrue(report.output_files[0].is_file())
        self.assertEqual(event.payload["output_files"], 1)
        self.assertNotIn("transcript", event.payload)
        self.assertNotIn("text", event.payload)
        self.assertNotIn("path", event.payload)
        self.assertEqual(session.history[-2].role, "user")
        self.assertEqual(session.history[-2].content, "voice input synthetic")

        await runtime.transition_turn(TurnState.SPEAKING, TurnReason.PLAYBACK_STARTED)
        await runtime.transition_turn(TurnState.IDLE, TurnReason.PLAYBACK_FINISHED)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await session.close()
        await runtime.stop()

    async def test_no_speech_returns_idle_without_stt_or_tts(self):
        runtime = self.build_runtime(vad=StubVAD(intervals=()))
        await runtime.start()
        session = runtime.new_chat_session()
        report = await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(report.segments_detected, 0)
        self.assertEqual(report.processed_turns, ())
        self.assertEqual(self.stt.paths, [])
        self.assertEqual(self.tts.calls, 0)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()

    async def test_empty_transcript_is_skipped(self):
        runtime = self.build_runtime(stt=StubSTT(text="   "))
        await runtime.start()
        session = runtime.new_chat_session()
        report = await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(report.skipped_segments, 1)
        self.assertEqual(report.processed_turns, ())
        self.assertEqual(self.tts.calls, 0)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()

    async def test_too_many_segments_are_rejected_and_state_is_reset(self):
        intervals = (SpeechInterval(100, 200, 16000), SpeechInterval(300, 400, 16000))
        runtime = self.build_runtime(
            vad=StubVAD(intervals=intervals),
            pipeline_config=SpeechPipelineConfig(max_turns=1),
        )
        await runtime.start()
        session = runtime.new_chat_session()
        with self.assertRaises(SpeechInputError):
            await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        self.assertEqual(self.stt.paths, [])
        await runtime.stop()

    async def test_vad_metadata_must_match_source_file(self):
        runtime = self.build_runtime(vad=StubVAD(bad_size=self.input_size + 1))
        await runtime.start()
        session = runtime.new_chat_session()
        with self.assertRaises(SpeechInputError):
            await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()

    async def test_tts_failure_resets_turn_and_leaves_no_partial_output(self):
        runtime = self.build_runtime(tts=StubTTS(fail=True))
        await runtime.start()
        session = runtime.new_chat_session()
        with self.assertRaises(RuntimeError):
            await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        self.assertEqual(list(self.output.glob("*.wav")), [])
        await runtime.stop()

    async def test_invalid_output_directory_is_rejected_before_turn_starts(self):
        runtime = self.build_runtime()
        await runtime.start()
        session = runtime.new_chat_session()
        with self.assertRaises(SpeechInputError):
            await runtime.process_voice_file(session, self.source, self.root / "missing")
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()

    async def test_closed_session_is_rejected(self):
        runtime = self.build_runtime()
        await runtime.start()
        session = runtime.new_chat_session()
        await session.close()
        with self.assertRaises(SpeechInputError):
            await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()

    async def test_pipeline_requires_all_four_backends(self):
        runtime = HEARuntime(
            config_without_audit(), llm_backend=MockLLMBackend(["reply"]),
            stt_backend=StubSTT(), tts_backend=StubTTS(),
        )
        await runtime.start()
        self.assertFalse(runtime.features.speech_pipeline)
        session = runtime.new_chat_session()
        with self.assertRaises(RuntimeErrorHEA):
            await runtime.process_voice_file(session, self.source, self.output)
        await runtime.stop()

    async def test_pipeline_config_validation(self):
        with self.assertRaises(ValueError):
            SpeechPipelineConfig(max_turns=0)
        with self.assertRaises(ValueError):
            SpeechPipelineConfig(max_duration_seconds=float("nan"))

    async def test_multiple_segments_create_separate_outputs_in_order(self):
        intervals = (SpeechInterval(160, 1600, 16000), SpeechInterval(2000, 3440, 16000))
        runtime = self.build_runtime(vad=StubVAD(intervals=intervals), responses=["first reply", "second reply"])
        await runtime.start()
        session = runtime.new_chat_session()
        report = await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(report.segments_detected, 2)
        self.assertEqual(len(report.processed_turns), 2)
        self.assertEqual(report.processed_turns[0].reply.content, "first reply")
        self.assertEqual(report.processed_turns[1].reply.content, "second reply")
        self.assertEqual(len(set(report.output_files)), 2)
        self.assertEqual(runtime.turn_state, TurnState.OUTPUT_READY)
        await runtime.transition_turn(TurnState.IDLE, TurnReason.CANCELLED)
        await runtime.stop()

    async def test_oversized_tts_artifact_is_rejected_and_removed(self):
        runtime = self.build_runtime(pipeline_config=SpeechPipelineConfig(max_output_bytes=1024))
        await runtime.start()
        session = runtime.new_chat_session()
        with self.assertRaises(SpeechInputError):
            await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        self.assertEqual(list(self.output.glob("*.wav")), [])
        await runtime.stop()

    async def test_symlink_tts_artifact_is_rejected(self):
        class SymlinkTTS:
            async def synthesize(self, text, output_path):
                import os
                path = Path(output_path)
                external = path.parent / "external-target.wav"
                with wave.open(str(external), "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(16000)
                    wav.writeframes(b"\x00\x00" * 8000)
                os.symlink(external.name, path)
                return SpeechArtifact(
                    path=path, size_bytes=path.stat().st_size, duration_seconds=0.5,
                    sample_rate=16000, channels=1, sample_width_bytes=2, model="stub-tts",
                )

        runtime = self.build_runtime(tts=SymlinkTTS())
        await runtime.start()
        session = runtime.new_chat_session()
        with self.assertRaises(SpeechInputError):
            await runtime.process_voice_file(session, self.source, self.output)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        self.assertEqual(list(self.output.glob("hea-response-*.wav")), [])
        await runtime.stop()

    async def test_turn_controller_has_output_ready_state(self):
        runtime = self.build_runtime()
        await runtime.start()
        await runtime.transition_turn(TurnState.LISTENING, TurnReason.SESSION_STARTED)
        await runtime.transition_turn(TurnState.PROCESSING, TurnReason.UTTERANCE_READY)
        await runtime.transition_turn(TurnState.OUTPUT_READY, TurnReason.OUTPUT_RENDERED)
        self.assertEqual(runtime.turn_state, TurnState.OUTPUT_READY)
        await runtime.transition_turn(TurnState.IDLE, TurnReason.CANCELLED)
        self.assertEqual(runtime.turn_state, TurnState.IDLE)
        await runtime.stop()


if __name__ == "__main__":
    unittest.main()
