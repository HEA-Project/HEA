# HEA v1.10.0 — Verification Report

**Release:** 1.10.0 — EFES P4 Core Affect & Mood Dynamics  
**Date:** 2026-12-27  
**Platform:** Arch Linux, Python 3.14.10

## 1. Dedicated P4 tests

| Test module | Result |
|---|---:|
| test_efes_affect.py | 23 passed |
| test_efes_projection.py | 23 passed |
| test_efes_mood.py | 24 passed |
| **Total P4** | **70 passed** |

The tests cover axis ranges/status/provenance, projection config serialization, weighted normalized projection, unknown propagation, inferred-status preservation, time checks, mood baselines, filter coefficients, partial/unknown axes, stale inputs, decay, config lineage and bounded source history.

## 2. Full project suite

Result: 533 tests passed; 0 failures. The complete run includes 39 P0, 35 P1, 33 P2, 28 P3, 70 P4 and the existing HEA tests. Test dependencies use /tmp/hea-p0-test-deps; global system Python remains unchanged.

## 3. Build

Source and tests compile successfully. Wheel hea-1.10.0-py3-none-any.whl was built (129,856 bytes) and copied to dist/hea-1.10.0-py3-none-any.whl. SHA-256: 512802e556374eb1da43a0108a3c39b69b36c9438e425c25ff0d978006375279. P4 public APIs imported successfully from the wheel and a MoodDynamics instance initialized. Ten important Markdown documents passed local-link validation.

## 4. Scope limitations

No scientific coefficient calibration, real user data, LLM/QLoRA integration, runtime/memory persistence, autonomous scheduler or subjective-experience validation is included.
