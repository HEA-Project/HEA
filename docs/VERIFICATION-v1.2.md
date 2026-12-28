# HEA v1.2.0 Verification Report

## Scope

File-based VAD adapter, bounded turn-state machine and runtime integration. All WAV input and Silero module behavior in unit tests are synthetic; no actual model weights, user recordings, microphone devices or audio players are used.

## Checks

- Targeted VAD + turn + runtime tests: 50 passed.
- Full regression suite: **275 tests passed** in 6.966 seconds.
- Python compile check: passed.
- Wheel build: passed using installed setuptools without build isolation or network access.
- Wheel installed in an isolated target; both CLI version commands report 1.2.0.
- Wheel smoke test confirms VAD imports lazily without importing Torch; optional `vad-silero` extra is present in wheel metadata.
- ZIP integrity check: passed.
- Clean ZIP extraction and regression: **275 tests passed** in 6.965 seconds.
- SHA-256 manifests: generated and verified for the release ZIP and wheel.

## Coverage

- VAD configuration validation, WAV input contract, size/duration/segment bounds, missing optional backend, model-load caching, malformed/out-of-range/overlapping intervals and empty speech result.
- Turn-state legal/illegal transitions, reason matching, barge-in flag, retry/cancel, bounded history and immutable history snapshots.
- Runtime feature injection, metadata-only VAD events, unavailable-feature handling and turn event integration.

## Limitations

VAD tests replace the Silero package with a stub and use synthetic mono PCM WAV files. They do not certify real Silero/ONNX installation, model accuracy, inference performance or target-hardware behavior. No microphone capture, live VAD streaming, wake-word, speaker diarization, audio playback, or automatic VAD-to-turn orchestration is implemented.
