# HEA v1.3.0 — File-based Speech Pipeline

## Purpose

`HEARuntime.process_voice_file()` composes the already-injected VAD, STT, chat and TTS interfaces for a caller-supplied audio recording. It is a file-processing API, not a live voice assistant daemon.

## Requirements

- A running `HEARuntime`.
- Explicitly configured VAD, STT, TTS and LLM-backed chat adapters.
- An open `ChatSession` created by that runtime.
- An existing input WAV file: uncompressed mono, signed 16-bit PCM, 8 kHz or 16 kHz.
- An existing output directory. HEA does not create directories.
- A runtime turn state of `IDLE`.

## API

```python
report = await runtime.process_voice_file(
    session,
    audio_path="recording.wav",
    output_directory="./generated-audio",
    use_memory=False,
)
```

`use_memory` defaults to false. When true, the existing chat engine may retrieve eligible memory records according to its configured policy; `SECRET` records remain excluded. Conversation turns remain in session RAM and are not automatically written to memory.

## Processing sequence

1. Check input and output paths and acquire the pipeline lock.
2. Transition `IDLE → LISTENING`.
3. Run VAD on the caller-supplied WAV.
4. Reopen and validate WAV format, byte count, duration and sample-based intervals against the VAD result.
5. Transition `LISTENING → PROCESSING`.
6. Crop every detected interval into a temporary mono PCM WAV.
7. Transcribe each segment, skipping empty transcripts.
8. Send each non-empty transcript through the supplied chat session.
9. Synthesize each reply to a unique WAV file in the selected output directory and validate its WAV header and metadata.
10. Transition to `OUTPUT_READY` when at least one response file exists; otherwise return to `IDLE`.

Temporary segment files are deleted automatically. Successfully generated response WAV files remain in the output directory. If synthesis or validation fails, a partial output at the target path is removed when possible.

## Turn states and playback handoff

- `IDLE → LISTENING → PROCESSING → OUTPUT_READY` is the pipeline path.
- `OUTPUT_READY` means files exist, **not** that audio is playing.
- An application that owns a player explicitly transitions `OUTPUT_READY → SPEAKING` with `PLAYBACK_STARTED` only after playback really begins.
- When playback ends, the application transitions `SPEAKING → IDLE` with `PLAYBACK_FINISHED`.
- The application may cancel unplayed output from `OUTPUT_READY`.
- Existing direct `PROCESSING → SPEAKING` is retained for older integrations, but new file-based code should use `OUTPUT_READY`.

HEA itself does not start playback or observe whether an external player is audible.

## Resource and privacy limits

Default bounds are 25 MiB of input, 300 seconds of audio, at most 16 detected segments and 25 MiB per output file. These are configurable via `SpeechPipelineConfig`. There is one pipeline operation at a time per runtime.

Runtime events include only input bytes, segment count, processed/skipped turn counts, output-file count and processing time. Events never contain transcript text, assistant reply text, audio contents or local file paths. The application should treat generated speech as potentially sensitive output and choose an appropriately private destination.

## Not included

- Microphone permission or capture.
- Background recording or wake-word detection.
- Live audio streaming.
- Audio playback or playback completion detection.
- Automatic transcript persistence or automatic memory writes.
- Remote STT/TTS services.

## Synthetic integration check

The release tests use synthetic WAV files and stub VAD/STT/TTS executables. A real Silero model, Whisper model, Piper voice and target-device latency must be validated separately.
