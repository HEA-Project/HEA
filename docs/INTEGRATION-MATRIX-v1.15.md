# HEA v1.15.0 — Integration Matrix

**Release:** 1.15.0 — EFES P9 Synthetic Evaluation  
**Runtime status:** P0–P8 implementation remains unchanged; P9 adds repeatable evaluation and reports.

| Component | State | Notes |
|---|---|---|
| P0 Contracts | Implemented | Typed evidence, schema and provenance contracts. |
| P1 Appraisal Engine | Implemented | Structured appraisal and UNKNOWN propagation. |
| P2 Emotion Episode | Implemented | Immutable episode lifecycle. |
| P3 Emotion Graph | Implemented | Bounded graph with typed relations. |
| P4 Core Affect / Mood | Implemented | Explicitly configured dimensional dynamics. |
| P5 Motivational Tendencies | Implemented | Non-executable tendencies with TTL. |
| P6 Arbitration | Implemented | Deterministic policy arbitration. |
| P7 Proposal Inbox | Implemented | Bounded, RAM-only review inbox. |
| P8 Host Integration | Implemented | Lifecycle module and reviewer capability boundary. |
| P9 Synthetic Evaluation | Implemented | Repeatability, UNKNOWN, graph immutability, mood stability, ablation, TTL and review-only checks. |
| Empirical psychological validation | Not performed | Synthetic software tests are not human-subject evidence. |
| Automated calibration/learning | Not implemented | Weights and time constants remain explicit engineering configuration. |
| External reviewer identity provider | Not implemented | Bearer-token authentication only; application authenticates its account. |
| Persistent proposal history | Not implemented | Inbox remains RAM-only. |
| ACP/action execution | Not implemented | Review status cannot cause execution. |

## Evaluation outputs

- Runner: \`scripts/evaluate_efes.py\`
- Scenario suite: \`tests/test_efes_evaluation.py\`
- Default report: \`logs/efes-evaluation-v1.15.json\`
- Report format: versioned JSON with Python/platform, timestamp, counts, scenario IDs, status and limitations.
