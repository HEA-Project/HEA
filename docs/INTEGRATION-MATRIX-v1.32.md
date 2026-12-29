# HEA 1.32.0 — I13 Workspace Perception Integration Matrix

**Baseline:** HEA 1.31.0
**Increment:** I13 — Workspace Perception Bridge
**Status:** Implemented; one-shot and caller-driven

| Component | Input | Output | Authority and limits |
|---|---|---|---|
| LorkspaceModule (LM) | One caller-selected assigned area ID | One normalized WorkspaceFrame | Requires running/enabled state; preserves allowlist, rate limit, byte/pixel bounds and configured privacy masks |
| VisionService | In-memory WorkspaceFrame JPEG bytes | Untrusted VisionResult from configured backend | Bridge defaults to loopback-only LlamaCppVisionBackend; custom backend requires explicit allow_custom_backend opt-in |
| WorkspacePerceptionBridge parser | VisionResult.text | WorkspacePerceptualObservation | Strict JSON only; six allowlisted UI indicators; normalized regions; max 16 signals; rejects prose, extra fields, duplicate keys and malformed values |
| WorkspaceSignalRule | Signal kind and explicit caller configuration | Event type and optional appraisal values | Values are not emitted by the VLM; caller owns goal/task semantics |
| AffectiveEvent | One signal, frame/observation identifiers, rule values | Typed event hypothesis | Event payload excludes screen text and raw visual content; provenance includes the frame, observation and signal IDs |
| AppraisalEngine | AffectiveEvent | AppraisalRunResult | Extended schema by default; configured values are INFERRED; fields omitted by rules remain UNKNOWN |
| EmotionProfileEngine | AppraisalProfile and exact signal event type | Zero or more ProfileMatch values | Multiple matches remain independent; profile policy must explicitly allow INFERRED where appropriate |
| EpisodeManager | AppraisalRunResult, profile matches, exact profile catalogue | Optional bounded EmotionEpisode updates | Enabled only when explicitly supplied; in-memory and non-executable |
| WorkspacePerceptionResult | Pixel-free observation plus typed hypotheses | Caller-facing structured result | No image bytes, prompt, or free-form VLM response text is retained |

## Data flow

1. A caller invokes await bridge.capture_and_evaluate(area_id).
2. The bridge asks LM for exactly one capture of the assigned area. Existing LM permissions and capture rate limiting remain authoritative.
3. The normalized JPEG is passed directly to VisionService.analyze_bytes().
4. The VLM is instructed to return only the fixed observation JSON schema. The parser rejects any response that does not match the complete contract.
5. Every accepted visual signal becomes one immutable WorkspaceVisualSignal with INFERRED evidence and frame provenance.
6. A configured WorkspaceSignalRule maps the signal kind to an event type and may supply explicit appraisal values. No appraisal values are inferred from facial appearance or free-form text.
7. AppraisalEngine evaluates the resulting AffectiveEvent. Missing values remain UNKNOWN.
8. If a profile catalogue was supplied, EmotionProfileEngine evaluates profiles matching the event type.
9. If an EpisodeManager was also supplied, the manager processes the profile matches using the exact catalogue and event type.

## Invariants

- I13 does not add a timer, polling loop, camera access, automatic retry or capture subscription.
- A bridge invocation captures one assigned area once and requests one vision analysis.
- LM privacy masks are applied before the frame is returned; applied-mask IDs and capture metadata flow into the observation.
- VLM output is untrusted. No tool calls or instructions extracted from the image are exposed. Default transport is loopback-only; custom backends require explicit opt-in.
- The parser accepts no free-form description, screen transcription, people/face category, emotional expression or personal attribute.
- UI signal classifications remain INFERRED, not OBSERVED.
- Appraisal values come from explicit WorkspaceSignalRule configuration; absent values stay UNKNOWN.
- No visual indicator maps directly to a named human emotion.
- Profile definitions may model internal software/task states, but I13 does not diagnose or infer any person's private emotional state.
- The public result excludes pixels, prompt and VLM response prose.
- No new persistence format, external action, avatar control or background process is introduced.

## Verification boundary

Tests use a synthetic PNG capture backend and a fake VisionBackend. They verify software wiring and validation only. They do not capture the live desktop, benchmark VLM classification, or establish psychological validity, subjective feeling or consciousness.
