# HEA v1.17.0 — Verification Report

**Release:** 1.17.0 — EFES P11 Concurrency and Stress Verification  
**Runtime:** Python 3.14.10 on Arch Linux  
**New P11 regressions:** 11  
**Full test suite:** 701/701 passed in 5.665 s  
**EFES synthetic evaluation:** 9/9 passed  
**Compilation:** compileall passed for src, tests, scripts and scanv.py  
**Stress runner:** four scenarios passed with 16 workers, 64 rounds and inbox capacity 64

## Concurrency regressions

The P11-specific unit/regression coverage includes:

- 32 simultaneous duplicate submissions produce exactly one entry and 31 duplicate receipts.
- 24 unique concurrent submissions against capacity 12 produce 12 accepted and 12 rejected submissions; capacity is never exceeded.
- 24 simultaneous reviewers competing for one PENDING entry produce exactly one terminal transition.
- Concurrent readers observe valid snapshots while writers submit.
- One shared AffectEngine serializes concurrent update calls and remains within all numeric bounds.
- Independent legacy affect persistence adapters append to one version history.
- Independent P10 persistence adapters append 32 versions to one record.
- Concurrent Host submissions with persistence enabled preserve all 32 committed entries and all 32 encrypted versions.
- Concurrent Host submissions/reviews are serialized; reviewer credential grants remain within the 64-credential capacity.

## Stress runner

Runner: scripts/stress_efes.py  
Saved report: logs/efes-stress-v1.17.json  
Parameters: 16 workers, 64 rounds, capacity 64  
Elapsed time: 1.179 seconds

| Scenario | Result |
|---|---:|
| Duplicate submission | 1,024 operations; 1 add; 1,023 duplicates |
| Capacity contention | 128 unique attempts; 64 accepted; 64 capacity rejections; final pending count 64 |
| Review contention | 16 reviewers; 1 accepted transition; 15 rejected transitions |
| Independent persistence writers | 1,024 encrypted writes; 1 record ID; 1,024 history versions |

All four scenarios passed. The runner writes its report atomically and uses synthetic data and temporary local SQLite storage.

## Full verification

- PYTHONPATH=src:.test-deps python3 -m compileall -q src tests scripts scanv.py — passed.
- PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v — 701 passed, 0 failures, 0 errors.
- PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py — 9 passed, 0 failed.
- PYTHONPATH=src:.test-deps python3 scripts/stress_efes.py --workers 16 --rounds 64 --capacity 64 --output logs/efes-stress-v1.17.json — four scenarios passed.

These are deterministic software tests with synthetic fixtures. They do not establish psychological validity, human emotional experience, clinical performance or consciousness.

## Wheel artifact

- File: dist/hea-1.17.0-py3-none-any.whl
- Size: 159,516 bytes
- SHA-256: ab69cbfa7fbaa635593355d0f4ce754e64ee089907e7b1f579dd89c0cf03c1cc
- Metadata reports HEA version 1.17.0 and the existing declared runtime dependencies; P11 adds no third-party dependency.
- The wheel was imported directly from its archive path. The smoke test verified the public Host/P11 imports, legacy encrypted affect persistence, P10 encrypted snapshot persistence and asynchronous Host start/stop.

## Local static scan

scanv.py . --min-severity INFO --json inspected 890 text files, 12 archives and 690 text files within archives. It reported two dependency notices:

- DEP002 LOW: no common dependency lockfile is present.
- DEP001 INFO: the local scan does not query vulnerability databases.

No HIGH or CRITICAL finding was reported. This heuristic scan is not a CVE audit; a lockfile and a separate current dependency-advisory audit remain outstanding.

## Non-fatal test warnings

The successful full-suite run emitted four ResourceWarnings outside P11:
three HTTPError cleanup warnings in LLM transport tests (synthetic 302, 503 and
500 responses), and one unclosed SQLite connection warning in a Runtime vision
bridge test. They did not fail tests and were not changed as part of P11.

## Release scope and limitations

P11 protects concurrent callers sharing the same ProposalInbox, Host adapter,
AffectEngine or persistence adapter in one process. SQLite transactions
serialize writes across independent connections. It does not provide
distributed locking, leader election or merge semantics for separate in-memory
inboxes belonging to multiple concurrently running Hosts. Deploy one Host owner
per inbox/database until a distributed ownership protocol is designed.

P11 does not add OS process isolation, ACP, tools, external action execution,
background workers or empirical psychological validation.

## Reproducibility artifact hashes

- Stress report: logs/efes-stress-v1.17.json
- Stress report SHA-256: 5596df288cfd677077dad6bd72dc37789bed07f92c6eed3757af07a6f20a55c7
