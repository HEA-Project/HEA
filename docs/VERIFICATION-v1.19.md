# HEA v1.19.0 — Verification Report

**Release:** 1.19.0 — EFES P12 Research Review and P13 Host Authorization Boundary  
**Environment:** Arch Linux, Python 3.14.10, kernel 7.3.10-arch1-1 x86_64  
**Verification date:** 2026-12-27 (Costa Rica local date)  
**Repository metadata:** no Git metadata is present in this working tree; no commit identifier is available.

## 1. Full software verification

| Check | Result |
|---|---|
| Compile | `python3 -m compileall -q src tests scripts scanv.py` — PASS |
| Complete unit/integration suite | 727 tests, 0 failures, 0 errors — PASS |
| P13 execution-boundary suite | 26 tests, 0 failures, 0 errors — PASS |
| P9 deterministic synthetic evaluation | 9/9 scenarios — PASS |
| P11 concurrency stress runner | 4/4 scenarios — PASS |
| Static local scan | 790 text files and 11 archives; two non-blocking dependency notices |

Full-suite command:

```bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v
```

Final recorded runtime: 7.933 seconds.

## 2. P13 regression coverage

The 26 P13 tests cover:
- JSON payload contract, deep immutability, canonical digest, size limit and rejection of non-JSON/non-finite values/non-string object keys;
- exact action and resource scope, no wildcard scopes, timezone-aware request timestamps and bounded TTL;
- mandatory audit configuration and explicit human-confirmation assertion;
- rejection of unknown actions and unsealed handler registries;
- binding to the exact request ID, approver, payload digest, action, resource and expiry;
- revocation, expiry and pruning/revocation of expired approvals before capacity checks;
- one-shot behavior during concurrent replays and handler failures;
- synchronous and asynchronous trusted handlers;
- audit outage during approval, dispatch and completion;
- cancellation auditing without making the approval replayable;
- Host/HEARuntime integration, registry sealing, shutdown revocation and waiting for an in-flight async handler;
- closing an unused boundary when Runtime is stopped before startup;
- confirming proposal review metadata does not grant execution authority.

P13 only dispatches fixed trusted callables registered by the application before Host startup. The test suite does not validate arbitrary plugins, untrusted handlers or OS sandboxing.

## 3. P9 synthetic evaluation

Report: `logs/efes-evaluation-v1.19.json`  
SHA-256: `5097e080bfa39a4fa5c82201a0c18ba036dd1802ab5b013eba65a458a101a9de`

Result: 9/9 passed. The scenarios test deterministic behavior, UNKNOWN propagation, graph snapshot immutability, bounded mood dynamics, single-axis ablation and proposal TTL/review-only semantics.

This report is a software-level synthetic regression matrix. It is not a human emotion recognition benchmark, clinical evaluation, psychological validation or evidence of subjective experience.

## 4. P11 concurrency stress

Command:

```bash
PYTHONPATH=src:.test-deps python3 scripts/stress_efes.py \
  --workers 16 --rounds 64 --capacity 64 \
  --output logs/efes-stress-v1.19.json
```

Report: `logs/efes-stress-v1.19.json`  
SHA-256: `14b1185120b362949240ef87023681afac51147ec99f38ff8e10998f2705ffc1`  
Elapsed: 1.169 seconds.

| Scenario | Result |
|---|---:|
| Duplicate submission | 1,024 operations; one accepted, 1,023 duplicates |
| Capacity contention | 128 attempts; 64 accepted; 64 capacity rejections; 128 snapshots checked |
| Review contention | 16 reviewers; one accepted state transition; 15 rejected |
| Independent persistence writers | 16 writers; 1,024 writes; one record ID; 1,024 history versions |

All four scenarios passed using synthetic data and temporary local SQLite databases.

## 5. Static scan

Command: `python3 scanv.py . --min-severity INFO --json`; saved report: `logs/scan-v1.19.json`.

- 790 text files scanned.
- 11 archives and 580 inner archive text files inspected.
- No HIGH or CRITICAL findings.
- LOW DEP002: no common dependency lockfile; minimum version declarations do not fully reproduce a dependency environment.
- INFO DEP001: the local scanner does not query vulnerability databases.

This scan is heuristic and offline. It is not a CVE, malware, penetration or complete security audit. A lockfile with hashes and a separate current dependency-advisory scan remain future maintenance tasks.

## 6. Non-fatal test warnings

The successful full test run emitted four pre-existing ResourceWarnings outside the P13 change:
- three HTTPError cleanup warnings from synthetic redirect/service-error cases in LLM transport tests (302, 503 and 500);
- one unclosed SQLite connection warning in a Runtime vision-bridge test.

They did not fail the suite. Several Host/module tests also deliberately emit error-level logs while verifying failure paths; those expected logs are not suite failures.

## 7. P12 research boundary

P12 completed a narrative review and evaluation protocol. No public dataset was downloaded, no dataset benchmark was executed and no human-subject study was performed. Tier A has the software evidence listed above. Tier B remains limited to synthetic model-behavior scenarios. Tier C remains unperformed.

The report therefore makes no empirical psychological-validity, clinical-performance, consciousness or subjective-feeling claim.

## 8. P13 deployment limitations

- The application must authenticate the approver and obtain explicit confirmation for the exact request. HEA does not supply an identity provider, MFA or confirmation UI.
- Registered handlers execute as trusted code in the same process. There is no OS/container/process isolation.
- No general shell, eval, subprocess or dynamic module loader is exposed.
- Dispatch attempts are at-most-once per approval, not an exactly-once transaction across external systems.
- A handler with blocking or non-terminating synchronous behavior can delay the event loop or Host shutdown.
- The approval registry is in memory; there is no persistent/distributed replay ledger, multi-Host coordination or leader election.
- Audit records are local hash-chain records. Protect the file, directory, host and backups; a sufficiently privileged local attacker can tamper with the log and its anchor.

## 9. Package build and artifact smoke test

- Built with `python3 -m build --wheel --no-isolation`.
- Artifact: `dist/hea-1.19.0-py3-none-any.whl`.
- Size: 166,056 bytes.
- SHA-256: `6bc02389ad9cb137390ac05b600e42770201e9470a4e0c86eaea31b3b7921a01`.
- Wheel metadata verified: package `hea`, version `1.19.0`, Python `>=3.11`; no new runtime dependencies were added for P13.
- Imported HEA directly from the built wheel archive (not from `src/`) and verified `hea.__version__ == "1.19.0"`.
- Wheel smoke test registered a trusted handler, started Host, approved and dispatched one exact JSON request, verified the hash-chain audit, and stopped Host: PASS.

## 10. Release conclusion

P12 and P13 are closed as development phases at the declared scope. P0–P13 are implemented at software level. This closure does not imply that the open scientific questions have been experimentally resolved or that the application-level identity/confirmation infrastructure and OS handler isolation exist.
