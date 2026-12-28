"""Typed speech I/O contracts for local, file-based processing."""

from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Protocol, runtime_checkable


class SpeechError(RuntimeError):
    """Base class for speech I/O failures."""


class SpeechConfigurationError(SpeechError, ValueError):
    """Invalid executable, model or speech configuration."""


class SpeechInputError(SpeechError, ValueError):
    """Invalid or oversized audio/text input."""


class SpeechBackendUnavailable(SpeechError):
    """The configured local speech tool could not be executed."""


class SpeechProcessError(SpeechError):
    """A local speech process failed or returned invalid output."""


class SpeechTimeout(SpeechError, TimeoutError):
    """A local speech process exceeded its time budget."""


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    language_hint: str
    model: str
    input_bytes: int
    processing_seconds: float

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or len(self.text.encode("utf-8")) > 100_000:
            raise SpeechInputError("transcript text must be a string up to 100000 UTF-8 bytes")
        if not isinstance(self.language_hint, str) or not self.language_hint or len(self.language_hint) > 32:
            raise SpeechInputError("language_hint must be a non-empty string up to 32 characters")
        if not isinstance(self.model, str) or not self.model or len(self.model) > 256:
            raise SpeechInputError("model must be a non-empty string up to 256 characters")
        if isinstance(self.input_bytes, bool) or not isinstance(self.input_bytes, int) or self.input_bytes < 0:
            raise SpeechInputError("input_bytes must be a non-negative integer")
        if (isinstance(self.processing_seconds, bool) or not isinstance(self.processing_seconds, (int, float))
                or not math.isfinite(self.processing_seconds) or self.processing_seconds < 0):
            raise SpeechInputError("processing_seconds must be a finite non-negative number")


@dataclass(frozen=True, slots=True)
class SpeechArtifact:
    path: Path
    size_bytes: int
    duration_seconds: float
    sample_rate: int
    channels: int
    sample_width_bytes: int
    model: str

    def __post_init__(self) -> None:
        if not isinstance(self.path, Path):
            raise SpeechInputError("path must be a pathlib.Path")
        for name in ("size_bytes", "sample_rate", "channels", "sample_width_bytes"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise SpeechInputError(f"{name} must be a positive integer")
        if (isinstance(self.duration_seconds, bool) or not isinstance(self.duration_seconds, (int, float))
                or not math.isfinite(self.duration_seconds) or self.duration_seconds <= 0):
            raise SpeechInputError("duration_seconds must be a finite positive number")
        if not isinstance(self.model, str) or not self.model or len(self.model) > 256:
            raise SpeechInputError("model must be a non-empty string up to 256 characters")


@runtime_checkable
class STTBackend(Protocol):
    async def transcribe(self, audio_path: str | Path) -> Transcript: ...


@runtime_checkable
class TTSBackend(Protocol):
    async def synthesize(self, text: str, output_path: str | Path) -> SpeechArtifact: ...
