# Voice Turn Control — HEA v1.2.0

## Purpose

`TurnController` is a deterministic state machine for coordinating externally managed audio turns. It does not record audio, transcribe speech, synthesize audio, play audio or monitor devices.

## States

- `IDLE`: no active turn.
- `LISTENING`: the caller is accepting user input.
- `PROCESSING`: an utterance is ready for recognition or response generation.
- `SPEAKING`: the host application is responsible for audio playback.
- `INTERRUPTED`: new user speech interrupted the current output; the host application must stop its own player.

## Allowed transitions

| From | To | Reason |
|---|---|---|
| IDLE | LISTENING | `SESSION_STARTED` |
| LISTENING | PROCESSING | `UTTERANCE_READY` |
| LISTENING | IDLE | `CANCELLED` |
| PROCESSING | SPEAKING | `RESPONSE_READY` |
| PROCESSING | LISTENING | `RETRY_REQUESTED` |
| PROCESSING | IDLE | `CANCELLED` |
| SPEAKING | IDLE | `PLAYBACK_FINISHED` |
| SPEAKING | INTERRUPTED | `USER_BARGE_IN` |
| INTERRUPTED | LISTENING | `SESSION_STARTED` |
| INTERRUPTED | IDLE | `CANCELLED` |

Other transitions are rejected. The host application decides when a VAD result is sufficient to mark an utterance ready; the runtime does not infer conversation policy from raw VAD intervals.

## Barge-in behavior

When `SPEAKING -> INTERRUPTED` is accepted, `runtime.output_cancel_required` becomes true. The caller's audio player must stop output. After the user input is ready, the caller may resume with `INTERRUPTED -> LISTENING`. The flag is not an audio cancellation primitive and cannot stop a player owned by another application.

## History and events

The controller records a bounded history of the latest 256 transitions. Each transition has a monotonically increasing sequence number and process monotonic timestamp. `HEARuntime.transition_turn()` publishes metadata-only `runtime.turn.changed` events; event payloads contain states and a fixed reason code, never speech text, transcripts or local paths.

## Example

```python
from hea.speech import TurnState, TurnReason

await runtime.transition_turn(TurnState.LISTENING, TurnReason.SESSION_STARTED)
await runtime.transition_turn(TurnState.PROCESSING, TurnReason.UTTERANCE_READY)
await runtime.transition_turn(TurnState.SPEAKING, TurnReason.RESPONSE_READY)

# When the application detects new user speech while it is playing output:
await runtime.transition_turn(TurnState.INTERRUPTED, TurnReason.USER_BARGE_IN)
if runtime.output_cancel_required:
    audio_player.stop()  # owned and controlled by the host application
```

The example's `audio_player` is application-owned; HEA does not provide one.
