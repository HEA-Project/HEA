# HEA v1.7.0 — Integration Matrix

**Release:** 1.7.0 — EFES P1 Appraisal Engine  
**Runtime status:** appraisal engine implemented as a standalone component; runtime/Host integration is deferred.

| Component | State | Notes |
|---|---|---|
| Host | Existing / unchanged | Retains lifecycle, permissions and authority. |
| EFES P0 contracts | Implemented | Versioned event, dimension, profile and modulator contracts. |
| EFES P1 appraisal engine | Implemented | Schema, evaluator protocol, payload-field adapter, profile result and safe diagnostics. |
| Default appraisal schema | Implemented | Ten dimensions; validation ranges are software conventions. |
| Concrete semantic/LLM evaluator | Not implemented | No free-text interpretation or LLM inference included. |
| Appraisal rule weights | Not implemented | No unsupported universal coefficients. |
| Concrete appraisal modulators | Not implemented | No mood/context/goal modulator is auto-activated. |
| Emotion Graph / episodes | Not implemented | Next phase. |
| Mood Dynamics | Not implemented | Not connected. |
| Sentiment dispositions | Not implemented | Concept only. |
| Motivational tendencies | Not implemented | No proposals are generated. |
| Legacy EFES engine | Existing / unchanged | efes-affect-v1 retained. |
| LLM / memory / GS / avatar | Existing / unchanged | No P1 connection or automatic writes. |
| ACP | Existing / unchanged | P1 provides no action capabilities. |

## Boundaries

- P1 accepts AffectiveEvent only.
- Default adapter accepts only event_type appraisal.observation.
- Free-form text is never parsed.
- Missing or invalid values become UNKNOWN with sanitized diagnostics.
- AppraisalRunResult records the exact schema ID and version.
- Evaluators are trusted in-process Python code, not sandboxed.
- Event producer authorization remains a Host responsibility.

## Acceptance

P1 is verified as a standalone deterministic orchestration layer. It is not a cognitively complete appraisal model, does not assign emotion labels and does not demonstrate human-like feelings.
