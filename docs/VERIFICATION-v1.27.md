# HEA 1.27.0 — I8 Verification Report

**Environment:** Arch Linux x86_64, Python 3.14.10  
**Increment:** I8 Host Integration  
**Pre-I8 baseline:** 1,071 tests passed after I7.

## I8 targeted verification

    PYTHONPATH=src:.test-deps python3 -m unittest tests.test_efes_integration -v
    PYTHONPATH=src:.test-deps python3 -m unittest tests.test_efes_runtime_integration -v

Results:
- Host/P10 integration: **25 tests passed**.
- HEARuntime integration: **6 tests passed**.
- Total I8-specific tests: **31 passed**.

Coverage includes pre-start/single registration, lifecycle and health, metadata-only events, event delivery failure semantics, latest-snapshot access, duplicate idempotency, partial P10 allowlists, encrypted save/restore for all three new state families, corrupted-state startup failure, runtime feature gates and facade methods.

## Full regression

    python3 -m compileall -q src tests scripts scanv.py
    PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v

Result: **1,101 tests passed, 0 failures, 0 errors** (8.953 seconds).

## P9 synthetic evaluation

    PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py --output logs/efes-evaluation-v1.27.json

Result: **9/9 passed**. Report SHA-256:
`25a9e759742fefad80d3d88a9ad35b82e814e54b241c5a61f3b31a5ff73335d0`.

## Wheel build and isolated install

- Artifact: `dist/hea-1.27.0-py3-none-any.whl`
- Size: **223,543 bytes**
- SHA-256: `a0a8c7734b10bed011766ae8e7b02f6ee4955ccd41e25292dc9499e55bd0ca2d`
- Metadata: version 1.27.0, Python `>=3.11`; runtime dependencies remain cryptography and argon2-cffi.
- The wheel was installed with `pip --no-deps --target` into a fresh directory, then imported from outside the source tree. I5/I6/I7/I8 public APIs and an AffectiveRepresentation build smoke test passed.

## Scope limitations

- All fixtures are synthetic. No hardware telemetry collector or live OS integration is enabled.
- No RegulationProposal is approved/applied and no OperationalNeed is executed.
- EventBus delivery is metadata-only and not a durable event log.
- P10 persistence is optional per state kind. It is not forensic erasure and does not replace encrypted-memory backups.
- No LLM fine-tuning, model runtime integration or empirical psychological validation was performed in I8.
