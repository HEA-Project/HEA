# HEA v1.4.0 Integration Matrix

| Component | v1.4 status | Evidence / limitation |
|---|---|---|
| Host, contracts and module runtime | Integrated | Same-process module lifecycle |
| LLM/chat/memory/EFES/ACP/identity | Retained | Prior release behavior and tests |
| File-based speech pipeline | Retained | VAD → STT → chat → TTS; no playback |
| Expression mapper (GS) | Implemented | Bounded numerical mapping from EFES vector |
| Expression smoother | Implemented | Exponential smoothing and rate limit |
| Viseme cues | Implemented | Caller-supplied timeline only |
| Avatar JSON backend | Implemented | Atomic file replacement, size cap and mode 0600 |
| Runtime avatar service | Integrated optional | Disabled unless backend is injected |
| Asset catalog | Implemented | Requires specific manually reviewed license declaration |
| Godot reader script | Example supplied | Not executed; Godot engine absent in build environment |
| 3D rendering in Python | Not included | External Godot project owns rendering |
| Avatar/model downloads | Not included | Caller supplies local asset and license evidence |
| Automatic phoneme alignment | Not included | Caller supplies explicit viseme cues |
| Audio playback/microphone | Not included | Out of scope |

## Data-flow guarantees

- Frame payload contains numeric state and a viseme identifier only.
- Runtime events contain metadata only; no local path or frame body.
- The bridge writes to an explicitly selected local `.json` file.
- Asset catalog does not download, convert or redistribute assets.
- Godot reader only applies blend shapes whose names exist on the assigned mesh.
