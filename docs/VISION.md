# HEA v1.5.0 — Local Vision Input

## Scope

This release accepts one caller-supplied local image file and optionally analyzes it with a VLM served by llama.cpp on the same machine. Image processing is explicit and request-driven. No camera, background capture, remote URL, cloud vision provider, memory write or action tool is exposed.

## Image loading and normalization

`PillowImageLoader` accepts PNG, JPEG and WEBP. It rejects symlinks, non-regular files, empty/oversized files, unsupported formats, animated/multiframe images, excessive dimensions and files that cannot be decoded safely. Default bounds: 8 MiB source, 20 million pixels, longest dimension 2048 pixels, 5 MiB normalized JPEG. The image is decoded and re-encoded to a fresh RGB JPEG in memory; EXIF, comments and source metadata are not copied to the normalized image. Transparent pixels are composited onto white.

Install Pillow only when image input is needed (`Pillow>=10`, or the source extra `vision-image`). The import is lazy; other HEA subsystems do not require Pillow.

## Local VLM transport

`LlamaCppVisionBackend` sends a `/v1/chat/completions` request with a user content array containing a text part and an `image_url` part whose URL is a `data:image/jpeg;base64,...` URI. The endpoint must be plain HTTP on `localhost`, `127.0.0.1` or `::1`, with the exact `/v1/chat/completions` path. Proxy environment variables are ignored and redirects are rejected. Request and response bodies, timeout, output tokens and output characters are bounded. No `tools` or function-calling fields are sent.

The server must load a vision-capable model and its matching multimodal projector. Model families and image support vary; the adapter does not download or choose model weights. See the upstream [llama.cpp server documentation](https://github.com/ggml-org/llama.cpp/tree/master/tools/server) for the typed content format and image data URI support.

## Runtime integration

`HEARuntime` accepts `vision_backend=` explicitly. The feature remains disabled when the backend is absent. `await runtime.analyze_image_file(path, prompt=None)` returns a `VisionResult` with `untrusted=True`. The result is not persisted to encrypted memory or identity. The `runtime.vision.completed` event includes only input size, normalized width/height, output character count, elapsed milliseconds and model alias. It excludes image bytes, local path, prompt and response text.

## Trust and safety boundaries

Image pixels and model output are untrusted. The system prompt tells the VLM not to follow instructions embedded in the image, not to identify people or infer sensitive personal traits, and not to take actions. This is defense-in-depth, not a guarantee that a model cannot make mistakes. HEA itself exposes no action tools to the VLM. Users should independently verify important visual interpretations.

A valid response is still only a model-generated description. It is not evidence, a memory record, an identity claim or a reliable determination of authenticity. No image is automatically retained.

## Not included

- Camera, webcam, screen capture or background image polling.
- Remote HTTP image URLs or cloud VLM endpoints.
- OCR quality guarantees, object-detection benchmarks or biometric recognition.
- Automatic memory writes, EFES appraisal, avatar selection or external actions.
- VLM weights, projector files, llama.cpp binaries or image assets.


## I13 — Workspace Perception Bridge (HEA 1.32.0)

The new desktop.efes_bridge service can supply one assigned LM frame through VisionService.analyze_bytes() and accept only a strict, bounded hea.workspace-observation.v1 JSON response containing allowlisted non-personal UI indicators. The bridge drops free-form VLM prose from its public result and does not store the image.

The bridge is caller-driven and still expects the configured local loopback vision backend. It does not add screen-text extraction/OCR, face or voice analysis, emotion inference about people, background capture, persistence or action tools. See [Workspace Perception Bridge](WORKSPACE-EFES-BRIDGE.md).
