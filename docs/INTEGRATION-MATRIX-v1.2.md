# HEA v1.2.0 Integration Matrix

| Subsystem | Integrated surface | Optional dependency | Activation | Limitation |
|---|---|---|---|---|
| Core host | Host lifecycle and event bus | None | Runtime start | Single process |
| Event contracts | VAD and turn metadata contracts added | None | Registered before start | Metadata-only notifications |
| Module manager | Readiness markers and dependency graph | None | Runtime start | Not OS process isolation |
| LLM, chat and memory | v1.0 integrated surfaces | Local llama.cpp / encrypted DB | Explicit injection | No external tools; transcripts remain RAM-only |
| STT / TTS | File-based whisper.cpp and Piper | Local binaries and model/voice assets | Explicit injection | No microphone, playback or streaming |
| VAD | `SileroVADBackend` | `silero-vad[onnx-cpu]` optional extra | Inject backend; `detect_speech(path)` | Caller-supplied mono PCM WAV only |
| Turn control | `TurnController` | None | Explicit `transition_turn()` calls | No automatic audio-device monitoring or player |
| EFES / ACP / Identity | v1.0 integrated surfaces | Existing optional adapters | Explicit operations | Functional models, not subjective states |

## Verified integration paths

- VAD result event contains only file size, duration, elapsed processing time, sample rate, segment count and model label.
- Turn events contain only sequence, previous/current state and fixed reason code.
- `SPEAKING -> INTERRUPTED` sets `output_cancel_required`; the external player remains application-owned.
- Invalid transition pairs and mismatched reason codes are rejected.
- VAD validates file type, channel count, sample width, sample rate, duration, file size, segment count and interval ordering.

## Not verified in v1.2.0

The test suite uses a stub Silero module and synthetic WAV files. It does not load a real Silero model, test recognition quality, measure ONNX runtime performance, capture microphone audio, stream, play audio, or test a target laptop. Real whisper.cpp/Piper models, avatar, vision, web research, OS process isolation and long-duration hardware tests remain outside the verified scope.
