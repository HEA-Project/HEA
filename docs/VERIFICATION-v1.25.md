# HEA 1.25.0 — I6 Verification Report

**Environment:** Arch Linux x86_64, Python 3.14.10  
**Increment:** I6 Regulation Engine  
**I5 baseline:** 980 full-suite tests passed.

## I6 tests

    PYTHONPATH=src:.test-deps python3 -m unittest tests.test_efes_regulation -v

Result: **42 tests passed**.

Coverage includes strict contracts, round trips, content-derived proposal IDs, schema and parameter validation, all five operations, UNKNOWN/INFERRED handling, exact target revision, stale/future timestamps, new-evidence gating, reassessment budgets, single-request suppression, determinism, and source immutability.

## Full regression

    python3 -m compileall -q src tests scripts scanv.py
    PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v

Result: **1,022 tests passed, 0 failures, 0 errors** (8.562 seconds).

## Scope limitations

- I6 produces proposals only. No proposal is applied by the engine.
- Host-mediated acceptance, event delivery and persistence are reserved for I8.
- No asynchronous worker, timer, external action, LLM, model training, or human psychological validation is part of I6.
