"""Optional, file-based Silero VAD adapter.

This module never opens an audio device, downloads a model, or records audio.
A caller supplies an existing mono PCM WAV file. Silero's ONNX wrapper is
loaded lazily, so the base HEA installation does not require Torch/ONNX.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import math
from pathlib import Path
import threading
import time
import wave
from typing import Protocol, runtime_checkable

from .types import SpeechBackendUnavailable, SpeechConfigurationError, SpeechInputError, SpeechProcessError


@dataclass(frozen=True, slots=True)
class VADConfig:
    sample_rate: int = 16000
    threshold: float = 0.5
    min_speech_duration_ms: int = 250
    min_silence_duration_ms: int = 120
    speech_pad_ms: int = 30
    max_audio_bytes: int = 25 * 1024 * 1024
    max_duration_seconds: float = 300.0
    max_segments: int = 512
    use_onnx: bool = True
    model_label: str = "silero-vad"

    def __post_init__(self) -> None:
        if (isinstance(self.sample_rate, bool) or not isinstance(self.sample_rate, int)
                or self.sample_rate not in {8000, 16000}):
            raise SpeechConfigurationError("sample_rate must be the integer 8000 or 16000 Hz")
        if (isinstance(self.threshold, bool) or not isinstance(self.threshold, (int, float))
                or not math.isfinite(self.threshold) or not 0.05 <= self.threshold <= 0.95):
            raise SpeechConfigurationError("threshold must be finite and between 0.05 and 0.95")
        for name, minimum, maximum in (
            ("min_speech_duration_ms", 10, 5000),
            ("min_silence_duration_ms", 10, 5000),
            ("speech_pad_ms", 0, 1000),
            ("max_audio_bytes", 1024, 100 * 1024 * 1024),
            ("max_segments", 1, 4096),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise SpeechConfigurationError(f"{name} must be an integer from {minimum} to {maximum}")
        if (isinstance(self.max_duration_seconds, bool)
                or not isinstance(self.max_duration_seconds, (int, float))
                or not math.isfinite(self.max_duration_seconds)
                or not 1.0 <= self.max_duration_seconds <= 1800.0):
            raise SpeechConfigurationError("max_duration_seconds must be between 1 and 1800")
        if not isinstance(self.use_onnx, bool):
            raise SpeechConfigurationError("use_onnx must be boolean")
        if not isinstance(self.model_label, str) or not self.model_label.strip() or len(self.model_label) > 128:
            raise SpeechConfigurationError("model_label must be non-empty and at most 128 characters")


@dataclass(frozen=True, slots=True)
class SpeechInterval:
    start_sample: int
    end_sample: int
    sample_rate: int

    def __post_init__(self) -> None:
        for name in ("start_sample", "end_sample", "sample_rate"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise SpeechInputError(f"{name} must be a non-negative integer")
        if self.end_sample <= self.start_sample:
            raise SpeechInputError("end_sample must be greater than start_sample")
        if self.sample_rate not in {8000, 16000}:
            raise SpeechInputError("sample_rate must be 8000 or 16000")

    @property
    def start_seconds(self) -> float:
        return self.start_sample / self.sample_rate

    @property
    def end_seconds(self) -> float:
        return self.end_sample / self.sample_rate

    @property
    def duration_seconds(self) -> float:
        return (self.end_sample - self.start_sample) / self.sample_rate


@dataclass(frozen=True, slots=True)
class VADResult:
    intervals: tuple[SpeechInterval, ...]
    sample_rate: int
    audio_duration_seconds: float
    input_bytes: int
    processing_seconds: float
    model: str

    def __post_init__(self) -> None:
        if not isinstance(self.intervals, tuple) or any(not isinstance(x, SpeechInterval) for x in self.intervals):
            raise SpeechInputError("intervals must be a tuple of SpeechInterval values")
        if (isinstance(self.sample_rate, bool) or not isinstance(self.sample_rate, int)
                or self.sample_rate not in {8000, 16000}):
            raise SpeechInputError("sample_rate must be the integer 8000 or 16000")
        for name in ("audio_duration_seconds", "processing_seconds"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0):
                raise SpeechInputError(f"{name} must be a finite non-negative number")
        if isinstance(self.input_bytes, bool) or not isinstance(self.input_bytes, int) or self.input_bytes < 0:
            raise SpeechInputError("input_bytes must be a non-negative integer")
        if not isinstance(self.model, str) or not self.model or len(self.model) > 128:
            raise SpeechInputError("model must be a non-empty string up to 128 characters")
        max_samples = round(self.audio_duration_seconds * self.sample_rate)
        previous_end = 0
        for interval in self.intervals:
            if interval.sample_rate != self.sample_rate:
                raise SpeechInputError("all interval sample rates must match the result")
            if interval.start_sample < previous_end or interval.end_sample > max_samples:
                raise SpeechInputError("speech intervals must be ordered, non-overlapping and within the audio")
            previous_end = interval.end_sample


@runtime_checkable
class VADBackend(Protocol):
    async def detect(self, audio_path: str | Path) -> VADResult: ...


class SileroVADBackend:
    """Run Silero VAD on a caller-supplied mono, 16-bit PCM WAV file."""

    def __init__(self, config: VADConfig | None = None) -> None:
        self.config = config or VADConfig()
        if not isinstance(self.config, VADConfig):
            raise TypeError("config must be VADConfig")
        self._model = None
        self._engine = None
        self._model_lock = threading.Lock()

    async def detect(self, audio_path: str | Path) -> VADResult:
        if not isinstance(audio_path, (str, Path)) or not str(audio_path) or "\x00" in str(audio_path):
            raise SpeechInputError("audio_path must be a non-empty local path without NUL characters")
        return await asyncio.to_thread(self._detect_sync, audio_path)

    def _detect_sync(self, audio_path: str | Path) -> VADResult:
        started = time.monotonic()
        source = Path(audio_path).expanduser()
        try:
            resolved = source.resolve(strict=True)
            if not resolved.is_file():
                raise SpeechInputError("audio input must be a regular file")
            size = resolved.stat().st_size
        except SpeechInputError:
            raise
        except (OSError, RuntimeError, ValueError) as exc:
            raise SpeechInputError("audio input does not exist or cannot be resolved") from exc
        if size <= 44 or size > self.config.max_audio_bytes:
            raise SpeechInputError("audio input is empty or exceeds max_audio_bytes")

        try:
            with wave.open(str(resolved), "rb") as wav:
                if wav.getcomptype() != "NONE":
                    raise SpeechInputError("VAD requires uncompressed PCM WAV input")
                channels = wav.getnchannels()
                sample_width = wav.getsampwidth()
                sample_rate = wav.getframerate()
                frame_count = wav.getnframes()
                if channels != 1 or sample_width != 2:
                    raise SpeechInputError("VAD requires mono, 16-bit PCM WAV input")
                if sample_rate != self.config.sample_rate:
                    raise SpeechInputError(f"VAD requires {self.config.sample_rate} Hz audio")
                if frame_count <= 0:
                    raise SpeechInputError("audio WAV contains no frames")
                duration = frame_count / sample_rate
                if duration > self.config.max_duration_seconds:
                    raise SpeechInputError("audio duration exceeds max_duration_seconds")
                raw_pcm = wav.readframes(frame_count)
                if len(raw_pcm) != frame_count * 2:
                    raise SpeechInputError("audio WAV frame data is truncated")
        except SpeechInputError:
            raise
        except (OSError, wave.Error, EOFError) as exc:
            raise SpeechInputError("audio input is not a valid PCM WAV file") from exc

        try:
            import numpy as np
            import torch
        except ImportError as exc:
            raise SpeechBackendUnavailable(
                "Silero VAD dependencies are missing; install the optional silero-vad ONNX CPU extra"
            ) from exc

        with self._model_lock:
            model, get_speech_timestamps = self._load_model()
            samples = np.frombuffer(raw_pcm, dtype="<i2").astype(np.float32)
            samples *= 1.0 / 32768.0
            audio_tensor = torch.from_numpy(samples)
            try:
                raw_segments = get_speech_timestamps(
                    audio_tensor,
                    model,
                    threshold=float(self.config.threshold),
                    sampling_rate=sample_rate,
                    min_speech_duration_ms=self.config.min_speech_duration_ms,
                    min_silence_duration_ms=self.config.min_silence_duration_ms,
                    speech_pad_ms=self.config.speech_pad_ms,
                    return_seconds=False,
                )
            except Exception as exc:
                raise SpeechProcessError("Silero VAD failed while evaluating the WAV file") from exc

        if not isinstance(raw_segments, (list, tuple)):
            raise SpeechProcessError("Silero VAD returned an invalid segment list")
        if len(raw_segments) > self.config.max_segments:
            raise SpeechProcessError("Silero VAD returned more segments than max_segments")

        intervals: list[SpeechInterval] = []
        previous_end = 0
        for item in raw_segments:
            if not isinstance(item, dict) or "start" not in item or "end" not in item:
                raise SpeechProcessError("Silero VAD returned a malformed speech interval")
            start_sample, end_sample = item["start"], item["end"]
            if (isinstance(start_sample, bool) or not isinstance(start_sample, int)
                    or isinstance(end_sample, bool) or not isinstance(end_sample, int)
                    or start_sample < 0 or end_sample <= start_sample or end_sample > frame_count):
                raise SpeechProcessError("Silero VAD returned out-of-range speech samples")
            if start_sample < previous_end:
                raise SpeechProcessError("Silero VAD returned overlapping or unordered intervals")
            intervals.append(SpeechInterval(start_sample, end_sample, sample_rate))
            previous_end = end_sample

        return VADResult(
            intervals=tuple(intervals),
            sample_rate=sample_rate,
            audio_duration_seconds=duration,
            input_bytes=size,
            processing_seconds=time.monotonic() - started,
            model=self.config.model_label,
        )

    def _load_model(self):
        if self._model is not None and self._engine is not None:
            return self._model, self._engine
        try:
            from silero_vad import get_speech_timestamps, load_silero_vad
            model = load_silero_vad(onnx=self.config.use_onnx, opset_version=16)
        except ImportError as exc:
            raise SpeechBackendUnavailable(
                "Silero VAD is not installed; install the optional silero-vad[onnx-cpu] dependency"
            ) from exc
        except Exception as exc:
            raise SpeechBackendUnavailable("Silero VAD model could not be loaded") from exc
        self._model = model
        self._engine = get_speech_timestamps
        return model, get_speech_timestamps
