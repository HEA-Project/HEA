# Integrated Runtime — HEA v1.0.0

## Purpose

`HEARuntime` is the application facade that coordinates the host, module lifecycle, LLM service, chat, encrypted memory, EFES, ACP and technical identity profile. It provides one explicit lifecycle and a small asynchronous API; it does not start autonomous background work.

## Availability and opt-in rules

| Feature | Available when | Default behavior |
|---|---|---|
| Host + event bus | Always | Starts only after `await runtime.start()` |
| EFES numeric state | Always | In-memory; updates must be requested explicitly |
| Local LLM + text chat | An LLM backend is injected or `with_local_llm()` is used | Not connected unless configured |
| Encrypted memory | An unlocked `EncryptedMemoryStore` is injected | Not opened implicitly |
| Chat memory retrieval | Memory and chat exist | Disabled for every request unless `use_memory=True` |
| EFES persistence | Memory exists and `persist_efes=True` | Disabled |
| ACP | A preconfigured `ACPEngine` with a sealed operation registry is injected | No engine, no cycles, no background loop |
| Technical identity | Encrypted memory exists | No automatic profile/claim generation |
| STT | An `STTBackend` is injected | No backend; caller must supply a local audio file |
| TTS | A `TTSBackend` is injected | No backend; caller chooses a WAV destination |

Chat sessions remain in RAM. The runtime does not write conversation transcripts to memory. EFES stores only numerical snapshots when persistence is explicitly enabled. Identity operations require caller-supplied proposals and exact evidence references.

## Lifecycle

`HEARuntime` is single-use: `CREATED -> RUNNING -> STOPPED`. A failed startup transitions to `FAILED`; callers should construct a new runtime rather than restart a stopped/failed host. Start/stop methods are asynchronous. Optional memory ownership is explicit through `close_memory_on_stop=True`; injected stores are not closed by default.

The runtime registers readiness marker modules with the module manager. They establish deterministic startup/shutdown ordering and health reporting for already-constructed services. They are **not separate OS processes**, do not provide process isolation, and do not supervise arbitrary plugin code.

## Minimal local use

Start llama.cpp separately on the configured loopback address, then run:

```bash
hea-runtime --config config/hea.toml
```

Optional memory opening and retrieval:

```bash
hea-runtime \
  --config config/hea.toml \
  --memory-db ~/.local/share/hea/memory.sqlite3 \
  --use-memory
```

The CLI requests the database passphrase interactively using a hidden prompt. It is not accepted on the command line. Supplying `--memory-db` alone unlocks memory but does not enable retrieval. `--use-memory` is explicit per CLI session. `/clear` clears only the in-memory chat session; `/exit` closes the runtime.

## API example

```python
import asyncio
from hea.core.config import load_config
from hea.llm import MockLLMBackend
from hea.runtime import HEARuntime

async def main():
    config = load_config("config/hea.toml")
    runtime = HEARuntime(
        config,
        llm_backend=MockLLMBackend(["Synthetic test response"]),
    )
    await runtime.start()
    try:
        session = runtime.new_chat_session()
        reply = await runtime.send_text(session, "Synthetic test prompt")
        print(reply.content)
        await session.close()
    finally:
        await runtime.stop()

asyncio.run(main())
```

The example uses a deterministic mock backend and synthetic text. Production uses `HEARuntime.with_local_llm(config, ...)`, which wraps the existing loopback-only llama.cpp adapter.

## Runtime events

The runtime emits metadata-only notifications for completed chat, EFES updates, ACP cycles and identity changes. Events do not include prompt/response content, memory text, evidence text, passphrases or keys. Notifications are best-effort after the underlying operation commits: a closed/full event subscriber is logged and does not cause the caller to repeat an already-completed write.

## Trust and safety boundaries

- The LLM has no tools and cannot authorize capabilities.
- Chat memory retrieval is opt-in and `SECRET` records remain excluded by the chat subsystem.
- Retrieved memory is untrusted context, not a system instruction.
- ACP accepts explicit candidates and invokes only registered internal operations. The operation registry is not an OS sandbox; handlers must be trusted. No ACP daemon or autonomous candidate generator is started. STT/TTS adapters process only caller-supplied files; they do not access microphones or play audio.
- Identity stores a technical, evidence-backed profile. It is not a personality, user profile or relationship model.
- The runtime does not expose shell, browser, external network writes, account access, publishing or messaging capabilities.
- The llama.cpp adapter accepts loopback HTTP only. A real local model, its prompt template and target-device performance still require separate testing.

## Graceful degradation

If optional LLM, memory, ACP or identity dependencies are absent, their feature flags are false and related methods raise `RuntimeErrorHEA`. EFES numeric state remains usable without memory; live microphone capture, speech streaming, audio playback, avatar, vision and web research are not part of this release. Optional file-based VAD is available when a Silero backend is explicitly injected. Runtime health reports module states and feature availability only; it is not a full hardware/resource monitor.


## Speech methods (v1.1.0)

Inject an `STTBackend` and/or `TTSBackend` when constructing the runtime. `transcribe_audio(path)` returns a `Transcript`; `synthesize_speech(text, output_path)` returns a validated WAV `SpeechArtifact`. Each can be enabled independently. The methods do not start capture or playback. See `docs/SPEECH.md` for adapter configuration and license/provenance cautions.


## VAD and turn control (v1.2.0)

Inject an optional `VADBackend` such as `SileroVADBackend` to enable `detect_speech(path)`. The adapter accepts caller-supplied mono 16-bit PCM WAV at 8 or 16 kHz and emits metadata-only results. It never opens a microphone. `transition_turn(target, reason)` delegates to a deterministic state machine; `output_cancel_required` signals that the host application's own audio player must stop after a barge-in. HEA includes no audio player, live microphone capture or automatic VAD-to-turn policy. See `docs/VAD.md` and `docs/TURN-CONTROL.md`.

## Desktop modules

Pass a paired Lorkspace Module and Lursor MiniModule when constructing
`HEARuntime`:

    cursor = LRMM(lm, cursor_backend, CursorConfig(enabled=True))
    runtime = HEARuntime(config, workspace_module=lm, cursor_module=cursor)
    await runtime.start()
    try:
        frame = runtime.workspace_module.capture("main")
        annotated = runtime.cursor_module.annotate_frame(frame)
    finally:
        await runtime.stop()

Construct `lm` with the intended workspace areas and capture backend first.
The area name must exist in its configuration. Both modules are optional and
are registered together. The runtime starts LM before LRMM and stops them in
reverse order. Feature flags `lm` and `lrmm` report their presence. No capture
or cursor polling starts automatically. See [LM](LM.md) and [LRMM](LRMM.md).

### Workspace perception

Enable the existing workspace perception bridge with the paired desktop modules
and a vision backend:

    runtime = HEARuntime(
        config,
        workspace_module=lm,
        cursor_module=cursor,
        vision_backend=vision_backend,
        workspace_perception=True,
    )
    await runtime.start()
    try:
        result = await runtime.evaluate_workspace("main", include_cursor=True)
        for hypothesis in result.hypotheses:
            print(hypothesis.event.event_type, hypothesis.appraisal)
        print(result.cursor_position)
    finally:
        await runtime.stop()

The runtime shares its VisionService with the bridge. The cursor sample is
optional and mapped to the same frame when it is in the assigned area.
A pointer outside the area or in a masked region produces no cursor position.
Cursor coordinates are not passed to the visual model or used to infer emotion.
Configure task-specific mappings with `workspace_signal_rules`, and optional
profiles and episodes with `workspace_profiles` and
`workspace_episode_manager`. Custom vision backends require the explicit
`workspace_allow_custom_vision=True` option. No background capture is started.
