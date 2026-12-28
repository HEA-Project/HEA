"""Explicit local speech input/output adapters."""

from .backends import PiperBackend, PiperConfig, WhisperCppBackend, WhisperCppConfig
from .vad import SileroVADBackend, VADBackend, VADConfig, VADResult, SpeechInterval
from .turns import TurnController, TurnReason, TurnState, TurnTransition
from .pipeline import SpeechPipeline, SpeechPipelineConfig, SpeechPipelineReport, SpeechTurnResult
from .types import (
    SpeechArtifact,
    SpeechBackendUnavailable,
    SpeechConfigurationError,
    SpeechError,
    SpeechInputError,
    SpeechProcessError,
    SpeechTimeout,
    STTBackend,
    TTSBackend,
    Transcript,
)

__all__ = [
    "PiperBackend", "PiperConfig", "WhisperCppBackend", "WhisperCppConfig",
    "SpeechArtifact", "SpeechBackendUnavailable", "SpeechConfigurationError",
    "SpeechError", "SpeechInputError", "SpeechProcessError", "SpeechTimeout",
    "STTBackend", "TTSBackend", "Transcript",
    "SileroVADBackend", "VADBackend", "VADConfig", "VADResult", "SpeechInterval",
    "TurnController", "TurnReason", "TurnState", "TurnTransition",
    "SpeechPipeline", "SpeechPipelineConfig", "SpeechPipelineReport", "SpeechTurnResult",
]
