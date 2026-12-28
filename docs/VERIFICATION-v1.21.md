# HEA v1.21.0 — Verification Report

**Release:** 1.21.0 — EFES I2 Deterministic Emotion Profile Engine
**Environment:** Arch Linux x86_64, kernel 7.3.10-arch1-1, Python 3.14.10.
**Verification date:** 2026-12-28 (Costa Rica local date).
**Git baseline:** `b0a54d0a4bdbe5ce8c0c6c19f7392a7355123489` (`Commit inicial`).

## 1. Compilation and regression

| Check | Result |
|---|---|
| `python3 -m compileall -q src tests scripts scanv.py` | PASS |
| Complete unit/integration suite | **833 tests, 0 failures, 0 errors — PASS** |
| I2 profile engine suite | **38 tests, 0 failures, 0 errors — PASS** |
| P9 synthetic evaluation | **9/9 scenarios — PASS** |
| Wheel build | `hea-1.21.0-py3-none-any.whl` — PASS |
| Isolated wheel installation/import/evaluation | PASS |
| Documentation local links | PASS (checked at release close) |
| `git diff --check` | PASS (after whitespace cleanup) |

Complete regression command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v
~~~

Result: 833 tests in 9.401 seconds, 0 failures and 0 errors.

I2-specific command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -p 'test_efes_profile_engine.py' -v
~~~

Result: 38 tests, 0 failures and 0 errors.

The I2 suite checks all three aggregate statuses, all numeric operators, categorical IN and structured equality, missing/UNKNOWN/disallowed evidence, INFERRED propagation, minimum provenance, required/optional behavior, dimension-based coverage, multiple matches, conflicting patterns, deterministic IDs, timestamp/correlation metadata, serialization, scale/schema compatibility, source bounds, public exports and input immutability.

## 2. Existing implementation provenance

The Git baseline already contained `src/hea/efes/core/profile_engine.py`, `tests/test_efes_profile_engine.py` and the corresponding public exports. They were present in the initial tracked source even though the 1.20.0 release documentation still described I2 as pending.

This release reconciles that discrepancy by reviewing and verifying the existing engine, documenting its actual API and boundaries, and including it in the 1.21.0 release. The implementation received an additional explicit per-dimension provenance bound check; the I2 test suite gained a regression for that guard, increasing it from 37 to 38 tests. The engine and test files were not newly authored from scratch in this increment.

## 3. P9 synthetic evaluation

Command:

~~~bash
PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py --output logs/efes-evaluation-v1.21.json
~~~

Result: 9/9 passed.

- Report: `logs/efes-evaluation-v1.21.json`
- SHA-256: `90318476328c6c1455a877e923084d447aff2085ba55061a73a67157d2d0c842`

This remains a software-level synthetic regression suite for existing EFES components. It is not a human emotion recognition benchmark, clinical evaluation, psychological validation or evidence of subjective experience.

## 4. Wheel build and isolated verification

Build command:

~~~bash
python3 -m build --wheel --no-isolation
~~~

Result: PASS.

- Artifact: `dist/hea-1.21.0-py3-none-any.whl`
- Size: 178,914 bytes
- SHA-256: `d236e2edcc01778ba05f58e6002a23aac61602ef8acd09e8eb1377e7f39116ef`
- Metadata version: `hea 1.21.0`
- Runtime dependencies: unchanged; no dependency added for I2.

The wheel was installed with `pip install --no-deps --target` into a fresh temporary directory and imported with only that target on `PYTHONPATH`. The isolated smoke test verified:
- `hea.__version__ == "1.21.0"`;
- `EmotionProfileEngine` and I2 errors are importable from the public package;
- the existing P5 `ConditionOperator` remains the original enum and is distinct from `ProfileConditionOperator`;
- importing I2 does not eagerly load `hea.efes.engine`;
- a synthetic appraisal is evaluated to `MATCH` with coverage `1.0`.

Result: PASS.

## 5. Backup and source boundary

A complete pre-change working-tree archive was created before modifications:

- `/home/mrrat0/HEA-I2-prechange-20261228-085354.tar.gz`
- SHA-256: `8ac6a0d0bbf1dd48c142ca32ebcda7d4978edb020338b244d804e72437701f56`

The release changes are limited to the I2 release/version/documentation state, the I2 source's provenance cap check, an I1 module docstring clarification, and the I2 regression suite. P0–P13 implementation modules, Host authorization logic and existing persisted formats were not intentionally modified. No new runtime dependency was added.

The working tree has Git metadata; changes remain in the working tree and were not committed as part of this task.

## 6. Scope and limitations

- `event_type` is passed explicitly because AppraisalProfile v1 does not contain it.
- Disabled profiles and profiles that do not list the supplied event type are skipped.
- Multiple profiles may match simultaneously; I2 does not select a winner.
- Missing, UNKNOWN, disallowed or insufficiently sourced required evidence produces INDETERMINATE.
- I2 does not ingest text, infer missing inputs, instantiate component templates, create episodes, access Host/LLM/memory, persist data or execute actions.
- No default emotion catalogue, calibrated confidence or human-participant validation is included.
- The engine's outcomes describe matches against declared software patterns, not actual feelings, consciousness or psychological states.

## 7. Release conclusion

I2 is verified at the declared engineering scope in HEA 1.21.0. Compilation, all 833 tests, all 38 I2 tests, P9 synthetic evaluation, wheel build, isolated installation and isolated matching smoke test passed.

**Next increment:** I3 — EpisodeManager, responsible for explicit episode lifecycle, idempotency, parallel episodes and reappraisal boundaries.
