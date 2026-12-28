# HEA 1.26.0 — I7 Verification Report

**Environment:** Arch Linux x86_64, Python 3.14.10  
**Increment:** I7 OperationalNeed  
**Baseline after I6:** 1,022 full-suite tests passed.

## I7 tests

    PYTHONPATH=src:.test-deps python3 -m unittest tests.test_efes_needs -v

Result: **49 tests passed**.

Coverage includes explicit provider registration/approval, unsupported metric rejection, units/ranges, integer count semantics, personal-target rejection, duplicate provider/sample/metric-target conflicts, snapshot/policy/need round trips, deterministic order-independent outputs, stale/future samples, UNKNOWN emission/suppression, INFERRED preservation, TTL and tamper detection.

## Scope limitations

- I7 does not include any hardware/OS telemetry collector. The Host/application must provide typed samples.
- OperationalNeed is a scheduling signal; no resource reservation, task execution or external action occurs.
- I7 does not persist results. Optional Host events and allowlisted persistence remain for I8.
- No LLM or model training is part of I7.
