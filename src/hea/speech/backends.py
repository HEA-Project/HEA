"""Local whisper.cpp and Piper command adapters.

Commands are invoked with argument arrays and shell=False. No microphone access,
network access, downloads, shell evaluation or audio playback is performed.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import wave
from typing import Sequence

from .types import (
    SpeechBackendUnavailable,
    SpeechConfigurationError,
    SpeechInputError,
    SpeechProcessError,
    SpeechTimeout,
    SpeechArtifact,
    Transcript,
)


_AUDIO_SUFFIXES = {".wav", ".mp3", ".flac", ".ogg"}
_LANGUAGE_RE = re.compile(r"^(?:auto|[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?)$")


def _bounded_timeout(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpeechConfigurationError(f"{name} must be a number")
    numeric = float(value)
    if not math.isfinite(numeric) or not 1.0 <= numeric <= 600.0:
        raise SpeechConfigurationError(f"{name} must be between 1 and 600 seconds")
    return numeric


def _regular_file(path: Path, name: str) -> Path:
    try:
        resolved = path.expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise SpeechInputError(f"{name} does not exist or cannot be resolved") from exc
    if not resolved.is_file():
        raise SpeechInputError(f"{name} must be a regular file")
    return resolved


def _resolve_executable(value: str, name: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        raise SpeechConfigurationError(f"{name} must be a non-empty executable path/name")
    found = shutil.which(value)
    if found:
        return found
    candidate = Path(value).expanduser()
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return str(candidate.resolve())
    raise SpeechBackendUnavailable(f"{name} was not found or is not executable")


def _run_command(args: Sequence[str], *, timeout: float, label: str) -> subprocess.CompletedProcess[bytes]:
    # Do not leak Python import overrides, proxy settings or loader injection
    # variables into a speech subprocess. Keep only basic runtime environment.
    child_env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "TMPDIR", "LANG", "LC_ALL", "TZ")
        if key in os.environ
    }
    child_env["PYTHONNOUSERSITE"] = "1"
    child_env["PYTHONDONTWRITEBYTECODE"] = "1"
    try:
        result = subprocess.run(
            list(args),
            stdin=subprocess.DEVNULL,
            # These tools write their useful results to bounded output files.
            # Discard process streams so a faulty child cannot exhaust RAM.
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=False,
            shell=False,
            close_fds=True,
            env=child_env,
        )
    except subprocess.TimeoutExpired as exc:
        raise SpeechTimeout(f"{label} exceeded its {timeout:g}-second time limit") from exc
    except FileNotFoundError as exc:
        raise SpeechBackendUnavailable(f"{label} executable was not found") from exc
    except OSError as exc:
        raise SpeechBackendUnavailable(f"Could not start {label}: {type(exc).__name__}") from exc
    if result.returncode != 0:
        raise SpeechProcessError(f"{label} exited with status {result.returncode}")
    return result


@dataclass(frozen=True, slots=True)
class WhisperCppConfig:
    executable: str = "whisper-cli"
    model_path: Path = Path("models/ggml-base.bin")
    language: str = "auto"
    threads: int = 2
    timeout_seconds: float = 180.0
    max_audio_bytes: int = 25 * 1024 * 1024
    max_transcript_bytes: int = 100_000

    def __post_init__(self) -> None:
        if not isinstance(self.executable, str) or not self.executable.strip() or "\x00" in self.executable:
            raise SpeechConfigurationError("executable must be a non-empty path/name")
        if not isinstance(self.model_path, Path):
            object.__setattr__(self, "model_path", Path(self.model_path))
        if not isinstance(self.language, str) or not _LANGUAGE_RE.fullmatch(self.language):
            raise SpeechConfigurationError("language must be 'auto' or a short language tag such as 'es'")
        if isinstance(self.threads, bool) or not isinstance(self.threads, int) or not 1 <= self.threads <= 16:
            raise SpeechConfigurationError("threads must be an integer from 1 to 16")
        object.__setattr__(self, "timeout_seconds", _bounded_timeout(self.timeout_seconds, "timeout_seconds"))
        for name, minimum, maximum in (
            ("max_audio_bytes", 1024, 100 * 1024 * 1024),
            ("max_transcript_bytes", 1, 1_000_000),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise SpeechConfigurationError(f"{name} must be an integer from {minimum} to {maximum}")


class WhisperCppBackend:
    """File-based STT backend for the official whisper.cpp CLI."""

    def __init__(self, config: WhisperCppConfig) -> None:
        if not isinstance(config, WhisperCppConfig):
            raise TypeError("config must be WhisperCppConfig")
        self.config = config

    async def transcribe(self, audio_path: str | Path) -> Transcript:
        if not isinstance(audio_path, (str, Path)) or not str(audio_path) or "\x00" in str(audio_path):
            raise SpeechInputError("audio_path must be a non-empty local path without NUL characters")
        return await asyncio.to_thread(self._transcribe_sync, audio_path)

    def _transcribe_sync(self, audio_path: str | Path) -> Transcript:
        started = time.monotonic()
        audio = _regular_file(Path(audio_path), "audio input")
        model = _regular_file(self.config.model_path, "Whisper model")
        if audio.suffix.lower() not in _AUDIO_SUFFIXES:
            raise SpeechInputError(f"unsupported audio extension: {audio.suffix or '(none)'}")
        input_bytes = audio.stat().st_size
        if input_bytes <= 0 or input_bytes > self.config.max_audio_bytes:
            raise SpeechInputError("audio input is empty or exceeds max_audio_bytes")
        executable = _resolve_executable(self.config.executable, "whisper-cli")
        with tempfile.TemporaryDirectory(prefix="hea-whisper-") as directory:
            prefix = Path(directory) / "transcript"
            command = [
                executable,
                "-m", str(model),
                "-f", str(audio),
                "-l", self.config.language,
                "-t", str(self.config.threads),
                "-otxt",
                "-of", str(prefix),
                "-np",
            ]
            _run_command(command, timeout=self.config.timeout_seconds, label="whisper.cpp")
            transcript_path = prefix.with_suffix(".txt")
            try:
                size = transcript_path.stat().st_size
                if size > self.config.max_transcript_bytes:
                    raise SpeechProcessError("whisper.cpp transcript exceeded configured size limit")
                text = transcript_path.read_text(encoding="utf-8").strip()
            except FileNotFoundError as exc:
                raise SpeechProcessError("whisper.cpp did not create its text output") from exc
            except UnicodeDecodeError as exc:
                raise SpeechProcessError("whisper.cpp output was not valid UTF-8") from exc
        return Transcript(
            text=text,
            language_hint=self.config.language,
            model=model.name,
            input_bytes=input_bytes,
            processing_seconds=time.monotonic() - started,
        )


@dataclass(frozen=True, slots=True)
class PiperConfig:
    python_executable: str = "python3"
    model_path: Path = Path("voices/voice.onnx")
    config_path: Path | None = None
    timeout_seconds: float = 180.0
    max_text_bytes: int = 16_000
    max_output_bytes: int = 25 * 1024 * 1024

    def __post_init__(self) -> None:
        if not isinstance(self.python_executable, str) or not self.python_executable.strip() or "\x00" in self.python_executable:
            raise SpeechConfigurationError("python_executable must be a non-empty path/name")
        if not isinstance(self.model_path, Path):
            object.__setattr__(self, "model_path", Path(self.model_path))
        if self.config_path is not None and not isinstance(self.config_path, Path):
            object.__setattr__(self, "config_path", Path(self.config_path))
        object.__setattr__(self, "timeout_seconds", _bounded_timeout(self.timeout_seconds, "timeout_seconds"))
        for name, minimum, maximum in (
            ("max_text_bytes", 1, 100_000),
            ("max_output_bytes", 1024, 100 * 1024 * 1024),
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                raise SpeechConfigurationError(f"{name} must be an integer from {minimum} to {maximum}")


class PiperBackend:
    """File-based TTS backend for the OHF-Voice Piper Python CLI."""

    def __init__(self, config: PiperConfig) -> None:
        if not isinstance(config, PiperConfig):
            raise TypeError("config must be PiperConfig")
        self.config = config

    async def synthesize(self, text: str, output_path: str | Path) -> SpeechArtifact:
        if not isinstance(output_path, (str, Path)) or not str(output_path) or "\x00" in str(output_path):
            raise SpeechInputError("output_path must be a non-empty local path without NUL characters")
        return await asyncio.to_thread(self._synthesize_sync, text, output_path)

    def _synthesize_sync(self, text: str, output_path: str | Path) -> SpeechArtifact:
        if not isinstance(text, str) or not text.strip():
            raise SpeechInputError("text must be a non-empty string")
        if "\x00" in text:
            raise SpeechInputError("text must not contain NUL characters")
        if len(text.encode("utf-8")) > self.config.max_text_bytes:
            raise SpeechInputError("text exceeds max_text_bytes")
        model = _regular_file(self.config.model_path, "Piper voice model")
        voice_config = None
        if self.config.config_path is not None:
            voice_config = _regular_file(self.config.config_path, "Piper voice config")
        python = _resolve_executable(self.config.python_executable, "Python interpreter")
        destination = Path(output_path).expanduser()
        if destination.suffix.lower() != ".wav":
            raise SpeechInputError("Piper output_path must use a .wav extension")
        try:
            parent = destination.parent.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise SpeechInputError("output parent directory does not exist or cannot be resolved") from exc
        if not parent.is_dir():
            raise SpeechInputError("output parent must be an existing directory")
        destination = parent / destination.name
        if destination.exists():
            raise SpeechInputError("output_path already exists; refusing to overwrite it")

        fd, temporary_name = tempfile.mkstemp(prefix=".hea-piper-", suffix=".wav", dir=parent)
        os.close(fd)
        os.unlink(temporary_name)
        temporary = Path(temporary_name)
        try:
            command = [python, "-m", "piper_tts", "-m", str(model), "-f", str(temporary)]
            if voice_config is not None:
                command.extend(["--config", str(voice_config)])
            command.extend(["--", text])
            _run_command(command, timeout=self.config.timeout_seconds, label="Piper")
            try:
                output_size = temporary.stat().st_size
                if output_size <= 44 or output_size > self.config.max_output_bytes:
                    raise SpeechProcessError("Piper output WAV is empty or exceeds max_output_bytes")
                with wave.open(str(temporary), "rb") as audio:
                    channels = audio.getnchannels()
                    sample_width = audio.getsampwidth()
                    sample_rate = audio.getframerate()
                    frames = audio.getnframes()
                    if channels not in {1, 2} or sample_width not in {1, 2, 3, 4} or sample_rate < 8000 or frames <= 0:
                        raise SpeechProcessError("Piper created an unsupported or empty WAV file")
                    duration = frames / sample_rate
            except FileNotFoundError as exc:
                raise SpeechProcessError("Piper did not create its output WAV file") from exc
            except (wave.Error, EOFError) as exc:
                raise SpeechProcessError("Piper output is not a valid PCM WAV file") from exc
            try:
                os.link(temporary, destination)
            except FileExistsError as exc:
                raise SpeechInputError("output_path appeared during synthesis; refusing to overwrite it") from exc
            return SpeechArtifact(
                path=destination,
                size_bytes=output_size,
                duration_seconds=duration,
                sample_rate=sample_rate,
                channels=channels,
                sample_width_bytes=sample_width,
                model=model.name,
            )
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
