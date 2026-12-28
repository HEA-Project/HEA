# Voice Activity Detection — HEA v1.2.0

## Scope

`SileroVADBackend` runs VAD only on an existing audio file explicitly passed by the caller. It does not enumerate audio devices, request microphone permissions, record, stream, resample or play audio.

## Input contract

- A regular, readable WAV file.
- Uncompressed PCM, mono, 16-bit samples.
- Sample rate exactly equal to `VADConfig.sample_rate`: 16,000 Hz by default, or 8,000 Hz.
- Default maximum input size: 25 MiB.
- Default maximum duration: 300 seconds.
- Default maximum segment count: 512.
- No automatic resampling; normalize the audio in a separate, trusted application before passing it to HEA.

Rejected inputs raise a controlled `SpeechInputError`. Invalid model results, unordered/overlapping intervals and out-of-range sample positions raise `SpeechProcessError`.

## Optional dependency

HEA's base wheel does not depend on Silero, Torch, ONNX Runtime or NumPy. Install the optional CPU extra from the project directory:

```bash
python -m pip install '.[vad-silero]'
```

The upstream Silero package requires PyTorch and offers an `onnx-cpu` extra that installs ONNX Runtime and NumPy. The adapter loads the model lazily using the official `load_silero_vad(onnx=True, opset_version=16)` interface. Silero's ONNX wrapper is configured for CPU execution. No model download is initiated by HEA during `detect()`; the separately installed package supplies its model data. Check dependency versions and upstream license metadata before redistributing. The Silero VAD repository states the project is MIT-licensed. See:

- https://github.com/snakers4/silero-vad
- https://github.com/snakers4/silero-vad/blob/master/src/silero_vad/model.py
- https://github.com/snakers4/silero-vad/blob/master/src/silero_vad/utils_vad.py

## Python example

```python
from pathlib import Path
from hea.speech import SileroVADBackend, VADConfig

vad = SileroVADBackend(VADConfig(sample_rate=16000))
result = await vad.detect(Path('recording.wav'))
for interval in result.intervals:
    print(interval.start_seconds, interval.end_seconds)
```

The returned boundaries are sample-based and also expose convenience properties in seconds. The result contains metadata and intervals only, not audio bytes or a transcript.

## Runtime integration

```python
from pathlib import Path
from hea.runtime import HEARuntime
from hea.core.config import HEAConfig
from hea.speech import SileroVADBackend

runtime = HEARuntime(HEAConfig(), vad_backend=SileroVADBackend())
await runtime.start()
try:
    result = await runtime.detect_speech(Path('recording.wav'))
finally:
    await runtime.stop()
```

VAD detection emits a metadata-only event containing input byte count, audio duration, processing time, sample rate, segment count and model label. It omits the file path and audio content.

## Performance and verification limits

The adapter is asynchronous at the HEA API and runs the synchronous Silero call in a worker thread. One backend instance serializes model use behind a lock. It does not provide a hard cancellation timeout while the model is executing; the input byte and duration limits bound the workload. Unit tests use synthetic PCM WAVs and a stub `silero_vad` Python module. They do not certify a real model installation, recognition quality, latency or target-laptop performance.
