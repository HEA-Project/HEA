# HEA v1.1.0 Verification Report

## Scope

File-based STT/TTS adapters and runtime injection. All test audio, model files, WAV output and transcripts are synthetic fixtures. No actual speech model weights, user recordings or microphone devices are used in the test suite.

## Checks

- Python compile check: passed.
- STT/TTS backend tests: 16.
- Runtime regression tests: 16.
- Full regression suite: **241 tests passed** in 6.269 seconds.
- Python compilation: passed.
- Targeted STT/TTS + runtime suite: 32 tests passed.
- Wheel build: passed using installed setuptools without build isolation or network access.
- Wheel installation into an isolated target directory: passed; package imports and both CLI version commands report 1.1.0.
- ZIP integrity test: passed.
- Clean ZIP extraction and full regression suite: **241 tests passed** in 6.210 seconds.
- SHA-256 manifests: generated and verified for the source ZIP and wheel.

## Test coverage

- whisper.cpp command argument construction and transcript result.
- Unsupported audio extension, input size limit, missing executable, nonzero process exit, language and thread validation.
- Piper command argument handling with shell metacharacters treated as plain text.
- Piper refuses overwriting, rejects non-WAV output, oversized text, embedded NUL, missing output files, malformed WAV and missing parent directories.
- Runtime feature flags, metadata-only STT/TTS events, opt-in availability and clean feature-unavailable errors.

## Limitations

Tests use fake local executables to validate argument safety and file handling. They do not certify actual whisper.cpp/Piper binary compatibility, voice quality, model licensing, performance or target-hardware operation. Microphone capture, VAD, streaming, diarization, wake-word and playback are not included.
