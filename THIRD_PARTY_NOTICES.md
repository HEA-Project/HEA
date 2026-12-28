# Third-party dependency notices

HEA v0.5.0 uses these external Python packages at runtime. They are declared as dependencies in `pyproject.toml`; they are not copied into this repository or redistributed inside the HEA source archive.

| Package | Minimum version | License expression observed in build environment | Upstream |
|---|---:|---|---|
| `cryptography` | 42 | Apache-2.0 OR BSD-3-Clause (installed build version 46.0.4) | https://github.com/pyca/cryptography |
| `argon2-cffi` | 23.1 | MIT (installed build version 25.1.0) | https://github.com/hynek/argon2-cffi |

The license expression and package version must be checked against the exact distribution installed in a deployment. HEA does not vendor either dependency.


## v0.7.0 additions

The EFES core introduces no additional third-party runtime dependency. It uses Python standard-library math, dataclasses and JSON, plus the existing encrypted-memory adapter from v0.5.0.


## v0.8.0 additions

The ACP scheduler introduces no additional third-party runtime dependency; it uses Python standard-library async, dataclasses, JSON, time and collections.


## v0.9.0 additions

The identity engine adds no third-party runtime dependency. It uses Python standard-library dataclasses, datetime, enums, JSON and UUID, plus the existing encrypted memory store.


## v1.0.0 additions

The integrated runtime adds no new third-party runtime dependency. It reuses the existing LLM adapter, encrypted memory store and Python standard-library asyncio/runtime facilities. A llama.cpp server and model are separate local software/assets and are not vendored or redistributed by HEA.


## v1.1.0 additions

HEA adds adapters for external local speech programs but does not add a Python runtime dependency or bundle those programs. `whisper.cpp` is an external MIT-licensed project; its model artifacts require separate provenance/license review. The OHF-Voice Piper engine is external GPL-3.0-or-later software; each voice model has separate licensing metadata in its `MODEL_CARD`. See `docs/SPEECH-DEPENDENCIES.md`.


## v1.2.0 additions

HEA offers an optional `vad-silero` extra (`silero-vad[onnx-cpu]`). The Silero VAD upstream repository states that it is published under the MIT license. Its package dependencies include PyTorch and, for ONNX CPU usage, ONNX Runtime and NumPy. These packages are not vendored into the HEA source archive; verify exact versions and license metadata in the deployed environment. The VAD model is supplied as part of the separately installed Silero package. See `docs/VAD.md` and `docs/SPEECH-DEPENDENCIES.md`.


## v1.3.0 additions

The file-based speech pipeline adds no new third-party runtime dependency. It uses the standard-library `wave`, `tempfile`, `asyncio` and filesystem APIs and composes the previously optional VAD, STT, TTS and chat adapters. The upstream licenses and model notices for Silero VAD, whisper.cpp, Piper and each individual voice remain applicable; none of their model files or executables are bundled.


## v1.4.0 additions

The renderer-neutral GS, viseme mapping, asset catalog and JSON bridge add no Python runtime dependency. The optional example targets Godot 4.x; consult the Godot project license and the importer's/asset's own license for each deployed project. HEA does not redistribute Godot, avatar meshes, VRM/GLB assets, textures, motion clips or voice assets. Each avatar asset must be audited independently and recorded with its own license identifier and provenance.


## v1.5.0 additions

HEA adds an optional `vision-image` extra (`Pillow>=10`) for local image decoding and normalization. Pillow is not a core dependency, is not vendored in the HEA source archive, and is loaded lazily. Pillow's upstream project publishes its license text in the [Pillow repository](https://github.com/python-pillow/Pillow/blob/main/LICENSE); verify the exact package version and license metadata in any deployment. No VLM weights, multimodal projector, image assets or llama.cpp binaries are bundled. The llama.cpp server and compatible multimodal model are external local software/assets; the request format is based on the upstream [server documentation](https://github.com/ggml-org/llama.cpp/tree/master/tools/server).
