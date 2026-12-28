# HEA v1.4.0 — GS & Avatar Core

## Scope

GS transforms the numerical EFES vector into renderer-neutral visual parameters. It does not infer or label real emotions. The result is a visual control signal only. Rendering is optional and delegated to a separately configured backend.

## Expression mapping

`ExpressionMapper.map(AffectSnapshot)` consumes only the bounded EFES vector `[valence, arousal, dominance]`. It produces:

- `smile`, `frown`, `brow_raise`, `brow_lower`, `eye_wide`: normalized weights in `[0, 1]`.
- `head_tilt_degrees`: a bounded pose parameter.
- source vector, timestamp, sequence and algorithm version for traceability.

The formula coefficients are prototype visual defaults, not validated psychological or biometric relationships. A model may not expose matching blend-shape names; the renderer should ignore absent names.

## Smoothing

`ExpressionSmoother` applies exponential smoothing with a configurable time constant and maximum change rate. This avoids large abrupt jumps when EFES changes. It accepts elapsed time explicitly; the application controls update frequency.

## Visemes

`VisemeTimeline` accepts caller-supplied, ordered, non-overlapping cues using `VisemeCue(start_ms, end_ms, viseme)`. `viseme_blend_shapes()` maps a selected viseme to numeric mouth channels. v1.4 does not perform phoneme recognition, forced alignment, speech analysis or audio playback. A caller may provide cue timings from a separate alignment system, but their correctness is not guaranteed by HEA.

## JSON state bridge

`JsonFileAvatarBackend` writes a compact schema-versioned JSON snapshot. The output parent directory must already exist. The backend writes a temporary file in the same directory, applies the configured private mode (default `0600`), flushes and fsyncs it, then atomically replaces the state file and fsyncs the directory. Symlink targets and non-regular files are rejected. The JSON output has a size limit and contains only sequence/timestamp, numeric blend-shape/pose state and viseme ID; it excludes transcripts, reply text, memory records and local file paths.

## Runtime API

```python
from pathlib import Path
from hea.avatar import JsonFileAvatarBackend, JsonFileAvatarConfig, Viseme
from hea.runtime import HEARuntime

backend = JsonFileAvatarBackend(
    JsonFileAvatarConfig(Path("/absolute/path/hea-avatar-state.json"))
)
runtime = HEARuntime(config, llm_backend=llm_backend, avatar_backend=backend)
await runtime.start()
receipt = await runtime.apply_avatar_state(affect_snapshot, viseme=Viseme.REST)
```

The caller must provide an actual `AffectSnapshot` from EFES. The avatar backend is disabled unless injected. Runtime events are metadata-only and do not include the JSON path or content.

## Asset catalog

`AvatarAssetManifest` records an asset ID, local path, format (`glb`, `gltf` or `vrm`), author, a specific license identifier, optional source URL and optional SHA-256. `AvatarAssetCatalog` only registers records with `license_reviewed=True`; that boolean is an explicit user/developer attestation, not an automatic license check. Model files are never downloaded or redistributed by this module.

## Limits

- No avatar assets or textures are bundled.
- No Godot process is started or controlled by HEA.
- No network, WebSocket or UDP bridge is provided.
- No microphone capture, TTS playback or automatic mouth timing.
- No claim that the visual state represents subjective emotion.
