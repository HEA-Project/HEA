# HEA v1.22.0 — Verification Report

**Release:** 1.22.0 — EFES I3 Bounded Episode Manager
**Environment:** Arch Linux x86_64, kernel 7.3.10-arch1-1, Python 3.14.10.
**Verification date:** 2026-12-28 (Costa Rica local date).
**Git baseline:** `b0a54d0a4bdbe5ce8c0c6c19f7392a7355123489` (`Commit inicial`).

## 1. Compilation and regression

| Check | Result |
|---|---|
| `python3 -m compileall -q src tests scripts scanv.py` | PASS |
| Complete unit/integration suite | **874 tests, 0 failures, 0 errors — PASS** |
| I3 EpisodeManager suite | **41 tests, 0 failures, 0 errors — PASS** |
| P9 synthetic evaluation | **9/9 scenarios — PASS** |
| Wheel build | `hea-1.22.0-py3-none-any.whl` — PASS |
| Isolated wheel install and P1 → I2 → I3 test | PASS |
| Public exports duplicate check | PASS — 124 core names, 148 top-level names |
| Documentation local links | PASS — checked at release close |
| `git diff --check` | PASS — checked at release close |

Complete regression command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v
~~~

Result: 874 tests in 8.651 seconds, 0 failures and 0 errors.

I3-specific command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -p 'test_efes_episode_manager.py' -v
~~~

Result: 39 tests, 0 failures and 0 errors.

I3 coverage includes:
- creation from P1 AppraisalRunResult and I2 ProfileMatch;
- end-to-end appraisal → matching → episode creation;
- deterministic episode IDs and duplicate retries;
- semantic conflict detection for reused identities;
- parallel profiles and profile versions;
- newer MATCH supersession, NO_MATCH resolution and INDETERMINATE preservation;
- manual terminal transitions and timestamp monotonicity;
- stale/late update rejection;
- batch atomicity, rollback, component and source limits;
- configured total/active/processed-match capacities;
- concurrent duplicate delivery (24 retries across 12 workers create exactly one episode);
- getters, history and immutable snapshots.

The I3 suite adds 41 tests to the prior 833-test baseline.

## 2. Lifecycle and concurrency smoke tests

A focused thread-pool regression submitted the same ProfileMatch 24 times through 12 workers. Exactly one call created an episode and the other 23 reused the manager's stored snapshot.

A staged batch test forced a stale update after an earlier profile in the batch would otherwise have been created. The manager retained its original history and active index unchanged, confirming that failed batches are not partially committed.

The integration suite verifies:
- a newer MATCH for the same event/profile/version transitions the prior episode to SUPERSEDED and creates a new ACTIVE revision;
- a newer NO_MATCH resolves an active episode;
- a newer INDETERMINATE leaves an active episode unchanged;
- a late appraisal cannot supersede a more recent revision.

## 3. P9 synthetic evaluation

Command:

~~~bash
PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py --output logs/efes-evaluation-v1.22.json
~~~

Result: 9/9 passed.

- Report: `logs/efes-evaluation-v1.22.json`
- SHA-256: `5d81ef2646586ccad8dcf0f81161cee49ad008e35893fdf63886ad5b00af9557`

This is a software-level synthetic regression suite. It is not a human emotion recognition benchmark, clinical evaluation, psychological validation or evidence of subjective experience.

## 4. Wheel build and isolated verification

Build command:

~~~bash
python3 -m build --wheel --no-isolation
~~~

Result: PASS.

- Artifact: `dist/hea-1.22.0-py3-none-any.whl`
- Size: 184,340 bytes
- SHA-256: `89534745f5902b768f1938f3d7b8869bb1700a1ae4c5ec96834d52fb172bd1f0`
- Metadata version: `hea 1.22.0`
- Runtime dependencies: unchanged; no I3 dependency added.

The wheel was installed with `pip install --no-deps --target` into a fresh temporary directory and imported with that target on `PYTHONPATH`. An isolated smoke test used the public `EpisodeManager.open_or_update()` P15 entry point and verified:
- `hea.__version__ == "1.22.0"`;
- public `EpisodeManager`, `EpisodeUpdateResult` and I2 engine imports;
- a synthetic P1 event produces a P1 appraisal result and I2 MATCH;
- I3 creates the first ACTIVE episode;
- a duplicate delivery is idempotent and reuses the episode;
- a newer appraisal creates a second episode and transitions the prior episode to SUPERSEDED;
- two episode snapshots are retained and exactly one remains active;
- importing the new APIs does not eagerly load `hea.efes.engine`.

Result: PASS.

## 5. Backup and source boundary

A pre-change archive was created before I3 modifications, including the existing I1/I2 working-tree state:

- `/home/mrrat0/HEA-I3-prechange-20261228-093212.tar.gz`
- SHA-256: `b61f43b0d29bfa73291be96361ff7d1a3d5dad0c944a5bca997c584e304ff59c`

I3 adds `src/hea/efes/core/episode_manager.py` and `tests/test_efes_episode_manager.py`, plus public exports, version/changelog updates and documentation. P2 episode contracts and P3 graph implementation are reused; they were not modified by I3. I3 does not automatically mutate EmotionGraph or change existing persistence formats.

The working tree has Git metadata; changes remain in the working tree and were not committed as part of this task.

## 6. Scope and limitations

- EpisodeManager is process-local and in-memory; a restart clears manager indexes and processed-match idempotency records.
- Default bounds are 128 retained episode snapshots, 64 active episodes and 1,024 processed-match records. Per-batch matches are bounded at 256.
- History is not evicted automatically. A capacity error is explicit; no silent deletion or archival is performed.
- A new MATCH revision requires a different appraisal_profile_id and a strictly newer evaluated_at for the same event/profile/version.
- NO_MATCH resolves an active episode; INDETERMINATE never resolves one by absence of evidence.
- Manual terminal transitions are explicit and monotonic. No expiration timer or human-duration default is introduced.
- P3 EmotionGraph is not modified automatically; callers may perform an explicit graph update as a separate operation.
- There is no Host, LLM, memory, tool or persistence integration in I3.
- Episode records are functional software state. Tests do not validate human emotion recognition, clinical or psychological constructs, consciousness or subjective experience.

## 7. Release conclusion

I3 is verified at the declared engineering scope in HEA 1.22.0. Compilation, all 874 tests, all 41 I3 tests, P9 synthetic evaluation, wheel build, isolated installation and end-to-end lifecycle smoke tests passed.

**Next increment:** I4 — SentimentDisposition contracts and engine/store design, with non-personal target restrictions carried forward from P17.
