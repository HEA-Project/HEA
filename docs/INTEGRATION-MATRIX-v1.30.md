# HEA Integration Matrix v1.30.0

**Release:** 1.30.0
**Baseline:** 1.29.0
**Scope:** LM privacy/integrity metadata, LRMM coordinate/history diagnostics, EFES trace expansion.

| Component | Input | Output | Activation | Authority / limits |
|---|---|---|---|---|
| LM privacy masks | Explicit normalized masks attached to WorkspaceArea | Opaque RGB-redacted JPEG frame | Per-area configuration + explicit capture | Up to 16 masks/area; no automatic sensitive-data detection |
| LM frame metadata | Normalized image bytes and capture timing | SHA-256, elapsed milliseconds, applied-mask IDs | Each explicit capture | Hash proves byte identity only |
| LRMM frame mapping | WorkspaceFrame + matching CursorSnapshot | Pixel and normalized cursor position | Explicit mapping call | Requires matching workspace/area |
| LRMM CursorHistory | Explicit observe() samples | Bounded path, displacement and speed summary | history_capacity > 0 | Maximum 512 samples; no background polling; cleared on stop |
| ModulatorPipeline | Declared ordered modulators + exact contexts | Profile, stage trace and config fingerprint | Explicit caller | Stage chain validated; fingerprint excludes runtime signal values |
| Sentiment trace | Target/evidence/policy used by propose_update | Contributions + reason-coded exclusions | Explicit evaluation | Diagnostic only; disposition algorithm unchanged |

## Compatibility

- LM remains caller-driven and has no capture scheduler or persistence.
- LRMM history is disabled at history_capacity=0; pointer movement remains separately opt-in.
- Cursor overlays do not cover LM privacy-masked rectangles and preserve frame metadata.
- EFES modulators remain explicit; UNKNOWN still abstains and INFERRED does not become OBSERVED.
- Sentiment exclusions are diagnostic; future timestamps, duplicates, target mismatches and excessive batches remain errors.
- No default module activation, background worker, click/keyboard injection or ACP action execution is introduced.

See docs/LM.md, docs/LRMM.md, docs/EFES-MODULATORS.md and docs/EFES-SENTIMENT-TRACE.md.
