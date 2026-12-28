# HEA v1.4.0 Verification Report

**Release:** 1.4.0 — GS & Avatar Core  
**Date:** 2026-12-25  
**Status:** Python source, wheel and source archive verified; Godot scene integration remains an example.

## Automated verification

| Check | Result | Evidence |
|---|---|---|
| Python syntax compilation | PASS | `python3 -m compileall -q src tests` |
| Full source test suite | PASS | 310 tests, 0 failures, 7.907 s |
| Wheel build | PASS | `hea-1.4.0-py3-none-any.whl` built with no network/build isolation |
| Wheel install | PASS | Installed with `pip --target` into a clean directory |
| CLI version | PASS | `hea --version` and `hea-runtime --version` report HEA 1.4.0 |
| Installed-wheel avatar smoke test | PASS | Runtime started, JSON backend wrote frame sequence 1, metadata verified, runtime stopped |
| Godot engine test | NOT RUN | No `godot` or `godot4` executable is installed in the build environment |

## Avatar smoke-test checks

- The installed wheel created a JSON state file using the configured local backend.
- `schema_version` was 1 and `sequence` was 1.
- The payload contained a viseme identifier and bounded numeric shape channels.
- The payload did not contain chat text or a transcript.
- The backend receipt SHA-256 matched the written JSON content.
- Runtime feature detection reported `avatar=True` only when the backend was injected.

## Scope not verified by this report

- The GDScript sample was not parsed or executed by a Godot binary.
- No Godot project/scene, avatar mesh, VRM/GLB asset or texture is included.
- No actual 3D rendering, bone retargeting, head-pose application or model import is claimed.
- No real microphone, speech playback, phoneme alignment or audio-to-viseme generation is claimed.
- No real model or user asset was downloaded; asset-license status remains a caller attestation.
- No installation or performance benchmark on the user's Arch Linux laptop is claimed.

## Reproducibility

From the project root:

```bash
python3 -m compileall -q src tests
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 -m pip wheel . --no-deps --no-build-isolation -w dist
```

The archive is verified separately after extraction using the same test command. The wheel is installed into an isolated target directory before the runtime smoke test.
