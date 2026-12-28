# HEA v1.3.0 Verification Report

**Release:** 1.3.0 — File-based Speech Pipeline  
**Status:** Verified in an isolated build/test environment; not installed on the user's Arch Linux machine.

## Test results

- Full regression from the working source tree: **289 tests passed, 0 failed**, 6.930 seconds.
- Full regression from a clean extraction of the source ZIP: **289 tests passed, 0 failed**, 6.633 seconds.
- `compileall` over `src` and `tests`: passed.
- Dedicated speech pipeline tests: 14 passed, covering single- and multi-segment flows, empty VAD/transcripts, invalid session/path/configuration, mismatched VAD metadata, TTS failures, oversized output, symlink output rejection, state recovery and external playback handoff.
- Installed-wheel integration smoke test: passed using synthetic VAD/STT/TTS backends and a mock LLM. A real output WAV was created and the final state was `OUTPUT_READY`; no playback was started.

## Wheel verification

- Built with `python3 -m pip wheel . --no-deps --no-build-isolation`.
- Installed using `pip install --no-deps --target <isolated-directory>`.
- `hea --version`: `HEA 1.3.0`.
- `hea-runtime --version`: `HEA 1.3.0`.
- Wheel SHA-256: `898a1ca6e42e8a0b9d67657eb706aa7f99625c1dbb6ef4da2ede8a8a1789c4a6`.

## Source archive verification

- `zip -T`: passed.
- Clean extraction: passed.
- Extracted-source regression: 289/289 passed.
- Source ZIP SHA-256 (recomputed after this report is finalized): see `HEA-v1.3-Speech-Pipeline.zip.sha256` and `HEA-v1.3-SHA256SUMS.txt`.

## Scope of evidence

Tests use synthetic mono PCM WAVs, deterministic mock LLM output and stub VAD/STT/TTS backends. They verify contracts and integration mechanics, not speech recognition quality, real voice synthesis quality, Silero accuracy, model latency or hardware performance. No actual microphone, live stream, audio playback, external network or local Arch installation was tested.

## Release interpretation

HEA v1.3.0 is **Implemented and test-verified against synthetic backends in the isolated environment**. It is not yet validated with real voice models on the target laptop. The user's Desktop Commander `archlinux` device was offline during this work, so no files were installed or modified on that machine.
