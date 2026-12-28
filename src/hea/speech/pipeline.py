"""Bounded, file-based VAD → STT → chat → TTS pipeline.

The caller supplies an existing WAV and an existing output directory. HEA does
not open a microphone, record in the background, play audio or access network
resources in this module. Generated WAV files remain in the caller's directory.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import math
from pathlib import Path
import tempfile
import time
import wave
from uuid import uuid4
from typing import TYPE_CHECKING

from .types import SpeechArtifact, SpeechInputError, Transcript
from .vad import SpeechInterval, VADResult
from .turns import TurnReason, TurnState
from hea.chat import ChatReply, ChatSession

if TYPE_CHECKING:
    from hea.runtime.application import HEARuntime


@dataclass(frozen=True, slots=True)
class SpeechPipelineConfig:
    max_input_bytes: int = 25 * 1024 * 1024
    max_output_bytes: int = 25 * 1024 * 1024
    max_duration_seconds: float = 300.0
    max_turns: int = 16
    temp_prefix: str = "hea-speech-segment-"

    def __post_init__(self) -> None:
        if isinstance(self.max_input_bytes, bool) or not isinstance(self.max_input_bytes, int) or not 1024 <= self.max_input_bytes <= 100 * 1024 * 1024:
            raise ValueError("max_input_bytes must be an integer from 1024 to 104857600")
        if isinstance(self.max_output_bytes, bool) or not isinstance(self.max_output_bytes, int) or not 1024 <= self.max_output_bytes <= 100 * 1024 * 1024:
            raise ValueError("max_output_bytes must be an integer from 1024 to 104857600")
        if isinstance(self.max_duration_seconds, bool) or not isinstance(self.max_duration_seconds, (int, float)) or not math.isfinite(self.max_duration_seconds) or not 1.0 <= self.max_duration_seconds <= 1800.0:
            raise ValueError("max_duration_seconds must be between 1 and 1800")
        if isinstance(self.max_turns, bool) or not isinstance(self.max_turns, int) or not 1 <= self.max_turns <= 128:
            raise ValueError("max_turns must be an integer from 1 to 128")
        if not isinstance(self.temp_prefix, str) or not self.temp_prefix.startswith("hea-") or len(self.temp_prefix) > 64:
            raise ValueError("temp_prefix must be a short HEA-prefixed string")


@dataclass(frozen=True, slots=True)
class SpeechTurnResult:
    index: int
    interval: SpeechInterval
    transcript: Transcript
    reply: ChatReply
    artifact: SpeechArtifact


@dataclass(frozen=True, slots=True)
class SpeechPipelineReport:
    input_bytes: int
    audio_duration_seconds: float
    sample_rate: int
    segments_detected: int
    processed_turns: tuple[SpeechTurnResult, ...]
    skipped_segments: int
    processing_seconds: float

    @property
    def output_files(self) -> tuple[Path, ...]:
        return tuple(item.artifact.path for item in self.processed_turns)


class SpeechPipeline:
    """Serialize and execute one voice-file pipeline at a time for a runtime."""

    def __init__(self, runtime: "HEARuntime", config: SpeechPipelineConfig | None = None) -> None:
        self.runtime = runtime
        self.config = config or SpeechPipelineConfig()
        if not isinstance(self.config, SpeechPipelineConfig):
            raise TypeError("config must be SpeechPipelineConfig")
        self._lock = asyncio.Lock()

    async def process_file(
        self,
        session: ChatSession,
        audio_path: str | Path,
        output_directory: str | Path,
        *,
        use_memory: bool = False,
    ) -> SpeechPipelineReport:
        self.runtime._require_running()
        if not isinstance(session, ChatSession):
            raise TypeError("session must be a ChatSession")
        if session.closed:
            raise SpeechInputError("chat session is closed")
        if not isinstance(use_memory, bool):
            raise SpeechInputError("use_memory must be boolean")
        if not (self.runtime.vad_backend and self.runtime.stt_backend and self.runtime.tts_backend and self.runtime.chat_engine):
            raise SpeechInputError("speech pipeline requires configured VAD, STT, TTS and chat backends")
        source = self._resolve_input(audio_path)
        output_dir = self._resolve_output_directory(output_directory)

        async with self._lock:
            if self.runtime.turn_state is not TurnState.IDLE:
                raise SpeechInputError(f"speech pipeline requires IDLE turn state, got {self.runtime.turn_state.value}")
            started = time.monotonic()
            entered_turn = False
            try:
                await self.runtime.transition_turn(TurnState.LISTENING, TurnReason.SESSION_STARTED)
                entered_turn = True
                vad_result = await self.runtime.detect_speech(source)
                raw_pcm, frame_count, sample_rate, input_size = self._read_and_validate_source(source, vad_result)
                if not vad_result.intervals:
                    await self.runtime.transition_turn(TurnState.IDLE, TurnReason.CANCELLED)
                    return SpeechPipelineReport(
                        input_bytes=input_size,
                        audio_duration_seconds=frame_count / sample_rate,
                        sample_rate=sample_rate,
                        segments_detected=0,
                        processed_turns=(),
                        skipped_segments=0,
                        processing_seconds=time.monotonic() - started,
                    )
                if len(vad_result.intervals) > self.config.max_turns:
                    raise SpeechInputError("detected segment count exceeds configured max_turns")
                await self.runtime.transition_turn(TurnState.PROCESSING, TurnReason.UTTERANCE_READY)

                results: list[SpeechTurnResult] = []
                skipped = 0
                with tempfile.TemporaryDirectory(prefix=self.config.temp_prefix) as temp_dir:
                    temp_root = Path(temp_dir)
                    for index, interval in enumerate(vad_result.intervals, start=1):
                        segment_path = temp_root / f"segment-{index:03d}.wav"
                        self._write_segment(segment_path, raw_pcm, interval, sample_rate)
                        transcript = await self.runtime.transcribe_audio(segment_path)
                        if not transcript.text.strip():
                            skipped += 1
                            continue
                        reply = await self.runtime.send_text(session, transcript.text, use_memory=use_memory)
                        destination = output_dir / f"hea-response-{index:03d}-{uuid4().hex}.wav"
                        if destination.exists():
                            raise SpeechInputError("generated output path unexpectedly already exists")
                        try:
                            artifact = await self.runtime.synthesize_speech(reply.content, destination)
                            self._validate_artifact(artifact, destination, max_output_bytes=self.config.max_output_bytes)
                        except BaseException:
                            try:
                                destination.unlink(missing_ok=True)
                            except OSError:
                                pass
                            raise
                        results.append(SpeechTurnResult(index, interval, transcript, reply, artifact))

                if results:
                    await self.runtime.transition_turn(TurnState.OUTPUT_READY, TurnReason.OUTPUT_RENDERED)
                else:
                    await self.runtime.transition_turn(TurnState.IDLE, TurnReason.CANCELLED)
                return SpeechPipelineReport(
                    input_bytes=input_size,
                    audio_duration_seconds=frame_count / sample_rate,
                    sample_rate=sample_rate,
                    segments_detected=len(vad_result.intervals),
                    processed_turns=tuple(results),
                    skipped_segments=skipped,
                    processing_seconds=time.monotonic() - started,
                )
            except BaseException:
                if entered_turn and self.runtime.turn_state in {
                    TurnState.LISTENING, TurnState.PROCESSING, TurnState.OUTPUT_READY, TurnState.INTERRUPTED,
                }:
                    try:
                        await self.runtime.transition_turn(TurnState.IDLE, TurnReason.CANCELLED)
                    except Exception:
                        pass
                raise

    def _resolve_input(self, audio_path: str | Path) -> Path:
        if not isinstance(audio_path, (str, Path)) or not str(audio_path) or "\x00" in str(audio_path):
            raise SpeechInputError("audio_path must be a non-empty local path")
        try:
            source = Path(audio_path).expanduser().resolve(strict=True)
            if not source.is_file():
                raise SpeechInputError("audio input must be a regular file")
            size = source.stat().st_size
        except SpeechInputError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            raise SpeechInputError("audio input does not exist or cannot be resolved") from exc
        if size <= 44 or size > self.config.max_input_bytes:
            raise SpeechInputError("audio input is empty or exceeds max_input_bytes")
        return source

    @staticmethod
    def _resolve_output_directory(output_directory: str | Path) -> Path:
        if not isinstance(output_directory, (str, Path)) or not str(output_directory) or "\x00" in str(output_directory):
            raise SpeechInputError("output_directory must be a non-empty local directory")
        try:
            result = Path(output_directory).expanduser().resolve(strict=True)
        except (OSError, RuntimeError, ValueError) as exc:
            raise SpeechInputError("output directory does not exist or cannot be resolved") from exc
        if not result.is_dir():
            raise SpeechInputError("output_directory must be an existing directory")
        return result

    def _read_and_validate_source(self, source: Path, result: VADResult) -> tuple[bytes, int, int, int]:
        try:
            size = source.stat().st_size
            if size <= 44 or size > self.config.max_input_bytes:
                raise SpeechInputError("audio input is empty or exceeds max_input_bytes")
            with wave.open(str(source), "rb") as wav:
                if wav.getcomptype() != "NONE" or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                    raise SpeechInputError("speech pipeline requires mono, 16-bit PCM WAV input")
                sample_rate = wav.getframerate()
                frame_count = wav.getnframes()
                if sample_rate not in {8000, 16000} or frame_count <= 0:
                    raise SpeechInputError("unsupported WAV sample rate or empty audio")
                duration = frame_count / sample_rate
                if duration > self.config.max_duration_seconds:
                    raise SpeechInputError("audio duration exceeds max_duration_seconds")
                if result.sample_rate != sample_rate or result.input_bytes != size:
                    raise SpeechInputError("audio file metadata changed or does not match VAD result")
                if not math.isclose(result.audio_duration_seconds, duration, rel_tol=0.0, abs_tol=1.0 / sample_rate):
                    raise SpeechInputError("VAD duration does not match source WAV")
                raw_pcm = wav.readframes(frame_count)
                if len(raw_pcm) != frame_count * 2:
                    raise SpeechInputError("audio WAV contains truncated PCM data")
        except SpeechInputError:
            raise
        except (OSError, wave.Error, EOFError) as exc:
            raise SpeechInputError("audio input is not a valid PCM WAV file") from exc
        for interval in result.intervals:
            if interval.sample_rate != sample_rate or interval.end_sample > frame_count:
                raise SpeechInputError("VAD interval does not fit the source WAV")
        return raw_pcm, frame_count, sample_rate, size

    @staticmethod
    def _write_segment(path: Path, raw_pcm: bytes, interval: SpeechInterval, sample_rate: int) -> None:
        start = interval.start_sample * 2
        end = interval.end_sample * 2
        frames = raw_pcm[start:end]
        if not frames or len(frames) != (interval.end_sample - interval.start_sample) * 2:
            raise SpeechInputError("speech segment lies outside the source PCM data")
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            wav.writeframes(frames)

    @staticmethod
    def _validate_artifact(artifact: SpeechArtifact, expected_path: Path, *, max_output_bytes: int) -> None:
        if not isinstance(artifact, SpeechArtifact):
            raise SpeechInputError("TTS backend returned an invalid SpeechArtifact")
        try:
            if expected_path.is_symlink() or artifact.path != expected_path:
                raise SpeechInputError("TTS artifact must be the exact non-symlink output path")
            actual = artifact.path.resolve(strict=True)
            expected = expected_path.resolve(strict=True)
            if actual != expected or not actual.is_file() or actual.stat().st_size != artifact.size_bytes or artifact.size_bytes > max_output_bytes:
                raise SpeechInputError("TTS artifact path or size does not match the requested output")
            with wave.open(str(actual), "rb") as wav:
                if wav.getcomptype() != "NONE" or wav.getnchannels() != artifact.channels or wav.getsampwidth() != artifact.sample_width_bytes or wav.getframerate() != artifact.sample_rate:
                    raise SpeechInputError("TTS artifact WAV metadata does not match its descriptor")
                frames = wav.getnframes()
                duration = frames / wav.getframerate()
                if frames <= 0 or not math.isclose(duration, artifact.duration_seconds, rel_tol=0.0, abs_tol=1.0 / wav.getframerate()):
                    raise SpeechInputError("TTS artifact duration does not match its WAV data")
        except SpeechInputError:
            raise
        except (OSError, wave.Error, EOFError, RuntimeError) as exc:
            raise SpeechInputError("TTS backend did not produce a valid PCM WAV file") from exc
