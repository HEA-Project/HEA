# Installation on Arch Linux — HEA v1.5.0

This installs HEA in a Python virtual environment. It does not install or download LLM/VLM weights, multimodal projectors, Whisper models, Piper voices, Silero models, Godot, avatar assets, a microphone service or an audio player.

## 1. Extract and install

```bash
unzip HEA-v1.5-Vision-Input-Core.zip
cd HEA-v1.5-Vision-Input-Core
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install ./hea-1.5.0-py3-none-any.whl
```

The wheel is distributed separately. Core dependencies are declared in `pyproject.toml`; pip may need network access if they are not already present.

## 2. Optional image support

For image decoding, install the optional dependency:

```bash
python -m pip install 'Pillow>=10'
```

When installing from the source tree instead of the separate wheel, the equivalent optional extra is `python -m pip install '.[vision-image]'`.

## 3. Verify

```bash
hea --version
hea-runtime --version
```

Expected version: `HEA 1.5.0`.

## 4. Configure a local VLM

HEA does not launch llama.cpp. Start a local llama.cpp server separately with a vision-capable model and its matching multimodal projector, bound to loopback. The default endpoint is `http://127.0.0.1:8080/v1/chat/completions`. The server model must support multimodal image input; a text-only model will not work.

Example Python construction (use your actual local model alias):

```python
from hea.vision import LlamaCppVisionBackend, LlamaCppVisionConfig
from hea.runtime import HEARuntime

vision = LlamaCppVisionBackend(LlamaCppVisionConfig(
    endpoint="http://127.0.0.1:8080/v1/chat/completions",
    model="your-local-vision-model",
))
runtime = HEARuntime(config, vision_backend=vision)
await runtime.start()
result = await runtime.analyze_image_file("/absolute/path/image.png")
assert result.untrusted is True
```

The endpoint validator accepts only `localhost`, `127.0.0.1` or `::1`, and the HTTP client disables proxy use and redirects. The caller must explicitly select an image file. HEA normalizes it to JPEG in memory, removes source metadata and sends a base64 data URI to the local server.

## 5. Privacy and limits

Default image limits are 8 MiB input, 20 megapixels, 2048 pixels on the longest dimension and 5 MiB normalized JPEG. The image and response are not written into HEA memory. Runtime events include metadata only. Vision output is untrusted and must be reviewed before use; it is not automatically converted into a memory record or an identity claim.

No remote endpoint, remote image URL, camera, background capture, OCR guarantee, facial identification, sensitive-trait inference, playback or external action is included. See `docs/VISION.md`.
