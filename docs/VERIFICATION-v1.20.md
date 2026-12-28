# HEA v1.20.0 — Verification Report

**Release:** 1.20.0 — EFES I1 Profile Contracts  
**Environment:** Arch Linux x86_64, kernel 7.3.10-arch1-1, Python 3.14.10.  
**Verification date:** 2026-12-27 (Costa Rica local date)  
**Repository metadata:** no Git metadata is present in this working tree; no commit identifier is available.

## 1. Compilation and complete regression suite

| Check | Result |
|---|---|
| Compile | python3 -m compileall -q src tests scripts scanv.py — PASS |
| Complete unit/integration suite | **795 tests, 0 failures, 0 errors — PASS** |
| I1 profile contract suite | **68 tests, 0 failures, 0 errors — PASS** |
| P9 synthetic evaluation | **9/9 scenarios — PASS** |
| Wheel build | HEA 1.20.0 wheel built successfully — PASS |
| Isolated wheel import | public profile API and P5 compatibility — PASS |
| Documentation local links | docs/EFES.md and spec/EFES/README.md — PASS |

Full regression command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v
~~~

Final test runtime: 8.163 seconds. The compile command was chained before the test command; the test process ran only after compilation exited successfully.

I1-specific command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -p 'test_efes_profiles.py' -v
~~~

Result: 68 tests, 0 failures, 0 errors.

The I1 suite covers public API exports and lazy import behavior; numeric, categorical and structured conditions; scale requirements; boolean/NaN/infinity rejection; evidence policy; UNKNOWN; profile validation; required/optional dimensions; deep immutability; strict schema deserialization; MATCH / NO_MATCH / INDETERMINATE consistency; coverage; provenance; evidence propagation; catalog versioning, duplicates and capacity bounds.

## 2. P9 synthetic evaluation

Command:

~~~bash
PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py --output logs/efes-evaluation-v1.20.json
~~~

Result: 9/9 passed.

- Report: logs/efes-evaluation-v1.20.json
- SHA-256: 4dfbb49e838df3b60776d563dc012c114b30ad9eb794fa1e203bc84b2706791e

This is a software-level synthetic regression matrix. It is not a human emotion recognition benchmark, clinical evaluation, psychological validation or evidence of subjective experience.

## 3. Package build and isolated wheel smoke test

Build command:

~~~bash
python3 -m build --wheel --no-isolation
~~~

Result: PASS.

- Artifact: dist/hea-1.20.0-py3-none-any.whl
- Size: 174,914 bytes
- SHA-256: c76b0fd286cce9b0f146ea944a5113a9e960d8679e461168c9a20f5b40984ba6
- Package metadata: hea 1.20.0, Python >=3.11.
- No new runtime dependencies added.

The wheel was installed with pip --no-deps into the isolated directory /tmp/hea-i1-wheel-verify.uJtqOs and imported with that target as the only package path. The smoke test verified:
- hea.__version__ == "1.20.0";
- ProfileDefinition and its EmotionProfile alias are importable;
- ProfileConditionOperator is separate from the original P5 ConditionOperator;
- the original P5 enum remains importable and unchanged;
- importing the public profile contracts does not eagerly load hea.efes.engine.

Result: PASS.

## 4. Backup and change boundary

A pre-change archive was created before editing implementation files:

- /home/mrrat0/HEA-I1-prechange-20261227.tar.gz
- SHA-256: 74289d26f33aac9795ec000b15257e1a47a3988da83ad2d096c962cd50782ec9

The checksum was re-verified after implementation and release build. The archive contains the original public API initializers, package metadata and release documentation.

There is no Git metadata in this working tree, so no Git diff or commit hash is available. File inspection confirms the new implementation is isolated in the profile contract module; existing P0–P13 implementations were not edited.

## 5. I1 scope and limitations

- There is no Profile Matching Engine in I1; no profile is evaluated against an AppraisalProfile.
- There is no default emotion catalog or calibrated emotional threshold.
- No EpisodeManager, sentiment engine, representation builder, regulation engine or operational-need provider is implemented.
- No Host, LLM, memory, persistence or action-execution integration was added.
- No dataset benchmark, human-participant evaluation or psychological validation was conducted.
- The contracts represent software data, not actual subjective feeling, consciousness or emotion in a person.

## 6. Release conclusion

I1 is closed as a contracts-and-validation increment at the declared engineering scope. Compilation, all 795 tests, 68 I1 tests, the 9-scenario synthetic evaluation, wheel build, isolated wheel import and local documentation-link checks passed.

I2 remains the next implementation increment: deterministic evaluation of ProfileDefinition against AppraisalProfile. No I2 engine code is present in HEA 1.20.0.
