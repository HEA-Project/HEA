# HEA v1.6.0 — Integration Matrix

**Release:** 1.6.0 — EFES P0 Contracts  
**Runtime status:** contracts implemented; runtime integration intentionally deferred

| Component | State | Notes |
|---|---|---|
| Host | Existing | Retains lifecycle, permissions and authority. |
| EFES legacy engine | Existing / unchanged | AffectVector, AppraisalInput, AffectEngine, efes-affect-v1. |
| EFES P0 contracts | Implemented | AffectiveEvent, EventProvenance, AppraisalDimension, NumericScale, AppraisalProfile. |
| EFES Modulator protocol | Implemented | Declared inputs/targets; validated profile lineage and provenance. |
| Appraisal calculation engine | Not implemented | P0 defines data contracts only. |
| Concrete appraisal modulators | Not implemented | No mood/context/goal modulator is activated. |
| Emotion Graph | Not implemented | No episodes or component graph exist in runtime. |
| Mood Dynamics | Not implemented | No persistent mood process exists. |
| Sentiment dispositions | Not implemented | Concept only. |
| Motivational tendencies | Not implemented | No proposals are generated. |
| Feeling/Affective Representation | Not implemented | Concept only; no subjective-experience claim. |
| LLM integration | Existing / unchanged | LLM remains an optional replaceable backend; not connected to P0. |
| Encrypted memory | Existing / unchanged | P0 does not write to memory. |
| GS / avatar | Existing / unchanged | P0 outputs are not connected to renderer. |
| ACP | Existing / unchanged | Modulator contracts do not provide action capabilities. |

## Integration boundaries

- P0 contracts are importable through hea.efes and hea.efes.core.
- P0 currently uses the Python standard library only.
- The existing engine is lazy-loaded when a legacy engine symbol is accessed.
- No runtime component automatically creates an AffectiveEvent or AppraisalProfile.
- No data is persisted by P0.
- apply_modulator() validates output scope, but does not sandbox Python implementations.
- Only reviewed modulators should be explicitly registered by a future Host-controlled registry.

## Release acceptance

P0 is a standalone implementation milestone. Full HEA runtime integration remains a later phase and must add explicit data adapters, lifecycle ownership, event schema registration and integration tests.
