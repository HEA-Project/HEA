# HEA v1.5.0 Verification Report

**Release:** 1.5.0 — Vision Input Core  
**Date:** 2026-12-25  
**Status:** Python source and wheel verified; archive verification performed separately after packaging.

## Automated checks

| Check | Result | Evidence |
|---|---|---|
| Python syntax compilation | PASS | `python3 -m compileall -q src tests` |
| Full source regression | PASS | 328 tests, 0 failures, 9.567 s |
| Clean ZIP extraction regression | PASS | 328 tests, 0 failures, 9.378 s after extraction |
| Wheel build | PASS | `hea-1.5.0-py3-none-any.whl`; no build isolation or network access |
| Wheel install | PASS | Installed with `pip --target` into a clean target directory |
| CLI versions | PASS | `hea --version` and `hea-runtime --version` report HEA 1.5.0 |
| Optional extra metadata | PASS | Wheel metadata includes `vision-image` and `Pillow>=10` |
| Installed-wheel local VLM smoke | PASS | Runtime and Pillow loader used with a synthetic HTTP server bound to `127.0.0.1` |
| Real VLM inference | NOT RUN | No real VLM weights or multimodal projector were loaded |

## Installed-wheel smoke-test checks

- A synthetic PNG was loaded, normalized and sent to a loopback test server as an `image/jpeg` data URI.
- The source image included synthetic EXIF text; that source metadata was not present in the request payload.
- The fake server returned a bounded text response; the result was marked `untrusted=True`.
- The request contained no `tools` declaration.
- The runtime event contained only `height`, `input_bytes`, `model`, `output_chars`, `processing_ms` and `width`.
- The event did not include the local path, prompt, image bytes or response text.
- Runtime startup and shutdown completed cleanly.

## Image loader and transport boundaries

- PNG, JPEG and WEBP are accepted; animated/multiframe images and other formats are rejected.
- Default input bounds: 8 MiB source file, 20 megapixels, 2048-pixel maximum dimension and 5 MiB normalized image.
- The input is re-encoded as a fresh JPEG in memory; source EXIF and ancillary metadata are not copied.
- VLM endpoints are restricted to loopback; proxy use and HTTP redirects are disabled.
- Requests/responses, timeouts and generated text length are bounded.
- Vision output is always marked untrusted and is not automatically persisted to HEA memory.

## Not verified / excluded

- No real vision-capable model or multimodal projector was tested; the local HTTP server in tests is synthetic.
- No image-description accuracy, latency, tokens/s or hardware performance is claimed.
- No remote VLM endpoint, remote image URL, camera, webcam, screen capture or background polling is included.
- No OCR accuracy, face identification, biometric analysis or sensitive-trait inference is provided.
- No automatic memory write, identity claim, EFES update, avatar selection or external action is performed.
- No installation or benchmark on the user's Arch Linux laptop is claimed.

## Reproducibility

From the project root:

```bash
python3 -m compileall -q src tests
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m pip wheel . --no-deps --no-build-isolation -w dist
```

The release archive is verified after clean extraction with the same syntax and unit-test commands. The wheel is installed into an isolated target directory before the local VLM smoke test.
