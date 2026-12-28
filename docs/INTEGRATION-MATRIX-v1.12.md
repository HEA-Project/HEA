# HEA v1.12.0 — Integration Matrix

**Release:** 1.12.0 — EFES P6 Motivational Proposal Arbitration  
**Runtime status:** standalone arbitration policy; no Host or ACP adapter.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Event, appraisal, provenance and modulator contracts. |
| P1 Appraisal Engine | Implemented | Versioned structured appraisal. |
| P2 Emotion Episode | Implemented | Immutable episodes and lifecycle. |
| P3 Emotion Graph | Implemented | Concurrent episodes and typed relations. |
| P4 Core Affect / Mood | Implemented | Configured valence/arousal projection and caller-driven mood. |
| P5 Motivational Tendencies | Implemented | Non-executable rule-based proposals. |
| P6 Arbitration | Implemented | Explicit conflict policy; selected/suppressed/expired outputs. |
| Global conflict optimization | Not implemented | Greedy policy is local to one motivation run. |
| Host integration | Not implemented | Host may choose whether to consume the result later. |
| ACP/action adapter | Not implemented | No capabilities, tool calls or execution. |
| Persistence | Not implemented | Results remain caller-owned data. |
| Legacy EFES | Unchanged | efes-affect-v1 remains. |

## Boundaries

- Arbitration policies are explicit and versioned.
- Conflict rules apply to TendencyKind pairs.
- Preferred-kind overrides proposal priority for that pair.
- Without a preference, priority/urgency/ID order is used.
- Expired proposals are separated; no timer or automatic deletion exists.
- Result contains typed data only and no execution command.
