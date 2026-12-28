# HEA v1.15.0 — Verification Report

**Release:** 1.15.0 — EFES P9 Synthetic Evaluation  
**Runtime tested:** Python 3.14.10  
**P8 dedicated suite:** 16/16 passed  
**P9 dedicated evaluation:** 9/9 passed  
**Full suite:** 636/636 passed in 4.944 s  
**Compilation:** compileall passed for src, tests and scripts.

## P9 scenario results

- Equivalent synthetic inputs yield matching functional appraisal/motivation/arbitration outputs, while generated opaque IDs remain lineage identifiers.
- Missing appraisal dimensions remain UNKNOWN.
- Immutable graph revisions preserve concurrent episodes.
- Unknown affect does not fabricate neutral mood values.
- Repeated updates toward a fixed target remain bounded and monotonic.
- Changing one axis time constant does not cross-couple the other axis.
- Alternating extreme inputs remain within numeric ranges.
- Motivational tendency TTL is enforced at the expiry boundary.
- Acknowledgement remains review metadata without an execution surface.

The runner completed successfully and wrote logs/efes-evaluation-v1.15.json: 9 scenarios passed, 0 failed.

## Wheel artifact

- File: dist/hea-1.15.0-py3-none-any.whl
- Size: 148,552 bytes
- SHA-256: f8d07641a0a16a507dbe59b05b1fbcfcad245db8c402c89be9de1ab2e9961e9a

The wheel was imported from its archive path, not from the source tree. The isolated smoke test confirmed HEA version 1.15.0, imports for the P8 Host adapter and HEARuntime, successful module registration/start/health/stop, and the absence of an execute method on ProposalInbox.

## Interpretation

These results validate software invariants and behavior under synthetic fixtures. They do not validate human psychological constructs, clinical use, emotional experience, consciousness or empirical accuracy. No human-subject dataset or user profiling is included. Projection weights and mood time constants remain explicit engineering parameters, not biological constants.

P9 does not add an optimizer, auto-calibration, live user evaluation, automatic emotion inference or autonomous action loop.
