# Local Speech I/O — HEA v1.1.0

## Scope

This release adds explicit, file-based speech-to-text (STT) and text-to-speech (TTS) adapters. It does not implement microphone capture, voice activity detection (VAD), live streaming, speaker diarization, wake-word detection or audio playback. A caller supplies a local audio file and chooses a destination WAV file.

## STT: whisper.cpp

`WhisperCppBackend` invokes the installed `whisper-cli` executable using an argument array (`shell=False`). A configured local model file is required. The adapter accepts `.wav`, `.mp3`, `.flac` and `.ogg` file names within its input size limit, uses a temporary directory for text output, and removes the temporary transcript after reading it. The transcript returns `language_hint`, the configured language hint (`auto` by default), not a guaranteed language-detection result. `processing_seconds` measures elapsed inference time, not the recording duration.

Example:

```python
from pathlib import Path
from hea.speech import WhisperCppBackend, WhisperCppConfig

stt = WhisperCppBackend(WhisperCppConfig(
    executable="whisper-cli",
    model_path=Path("models/ggml-base.bin"),
    language="es",
    threads=2,
))
transcript = await stt.transcribe(Path("input.wav"))
print(transcript.text)
```

The whisper.cpp project is published under MIT. That does not automatically settle the licensing of a separately downloaded model artifact; retain and review the exact model provenance and license. The CLI and its accepted flags can vary by build, so verify the installed binary with `whisper-cli --help`.

## TTS: Piper

`PiperBackend` invokes the installed Piper Python CLI as a separate process, passing the supplied text as one argument after `--`. It writes to a temporary WAV in the destination directory, validates the generated WAV and then links it to the requested output path without overwriting an existing file. It does not play audio or download voices.

Example:

```python
from pathlib import Path
import sys
from hea.speech import PiperBackend, PiperConfig

tts = PiperBackend(PiperConfig(
    python_executable=sys.executable,
    model_path=Path("voices/es_voice.onnx"),
    config_path=Path("voices/es_voice.onnx.json"),
))
artifact = await tts.synthesize("Hola. Esto es una prueba local.", Path("output.wav"))
print(artifact.path, artifact.duration_seconds)
```

The current OHF-Voice Piper engine repository declares GPL-3.0-or-later. Voice models are separately licensed: inspect the exact voice's `MODEL_CARD` and retain it with the model if redistributing. Piper does not grant a license to voice models merely by distributing its engine. HEA does not bundle Piper, model weights or voice files.

## Runtime integration

Inject the adapters into `HEARuntime`:

```python
runtime = HEARuntime.with_local_llm(
    config,
    stt_backend=stt,
    tts_backend=tts,
)
await runtime.start()
try:
    session = runtime.new_chat_session()
    transcript = await runtime.transcribe_audio(Path("input.wav"))
    reply = await runtime.send_text(session, transcript.text)
    artifact = await runtime.synthesize_speech(reply.content, Path("answer.wav"))
    await session.close()
finally:
    await runtime.stop()
```

This is an explicit three-step file workflow. Audio is not captured automatically. `transcribe_audio()` does not save raw audio or transcripts to encrypted memory. `synthesize_speech()` does not play the generated file. Chat history remains RAM-only under the v1.0 rules.

## Limits and controls

- STT input size, transcript size, thread count and process timeout are bounded in `WhisperCppConfig`.
- TTS text/output size and process timeout are bounded in `PiperConfig`.
- Both adapters use argument arrays, no shell and a reduced child environment without Python import overrides or proxy variables. The HEA adapters make no network requests; however, the configured local executable still runs with the same operating-system user permissions and is not sandboxed by HEA.
- TTS refuses to overwrite an existing file and does not create missing parent directories.
- Runtime events include byte counts, durations, language/model identifiers and WAV format metadata only; they exclude transcript text, speech text and local file paths.
- No VAD or automatic turn detection is included. It will be a separate feature and must be explicit before enabling live microphone input.
