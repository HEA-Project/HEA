# HEA v1.23.0 — Verification Report

**Release:** 1.23.0 — EFES I4 SentimentDisposition
**Environment:** Arch Linux x86_64, kernel 7.3.10-arch1-1, Python 3.14.10.
**Verification date:** 2026-12-28 (Costa Rica local date).
**Git baseline:** `b0a54d0a4bdbe5ce8c0c6c19f7392a7355123489` (`Commit inicial`).

## 1. Compilation and complete regression

| Check | Result |
|---|---|
| `python3 -m compileall -q src tests scripts scanv.py` | PASS |
| Complete unit/integration suite | **955 tests, 0 failures, 0 errors — PASS** |
| I4 sentiment contracts/engine/store suite | **72 tests, 0 failures, 0 errors — PASS** |
| I4 P10 encrypted integration suite | **9 tests, 0 failures, 0 errors — PASS** |
| Existing P10 persistence regression | **40 tests, 0 failures, 0 errors — PASS** |
| P9 synthetic evaluation | **9/9 scenarios — PASS** |
| Public export uniqueness | PASS |
| Documentation local links | PASS — checked at release close |
| `git diff --check` | PASS — checked at release close |

Complete regression command:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -v
~~~

Result: 955 tests in 8.424 seconds, 0 failures and 0 errors.

I4-specific commands:

~~~bash
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -p 'test_efes_sentiment.py' -v
PYTHONPATH=src:.test-deps python3 -m unittest discover -s tests -p 'test_efes_sentiment_persistence.py' -v
~~~

Results: 72 and 9 tests respectively, all passing. The existing P10 regression suite also passed all 40 tests with the new state kind present.

## 2. I4 behavior verified

The 72 core I4 tests cover:
- explicit non-personal target registration, target registry ownership and bounded capacity;
- rejection of personal/account/relationship namespaces, unknown targets and invalid target references;
- structured evidence validation, provenance, duplicate IDs, timestamps and numeric bounds;
- policy versioning, evidence windows/status allowlists, minimum/maximum evidence counts and contradiction modes;
- POSITIVE, NEGATIVE, AMBIVALENT and UNRESOLVED behavior;
- distinction between insufficient evidence and known contradictory evidence;
- preservation of INFERRED status and rejection of UNKNOWN evidence records;
- policy-gated valence and importance; no calibrated confidence is fabricated;
- deterministic disposition IDs derived from target/policy identity;
- immutable revisions, stale revision rejection, idempotent append and concurrent duplicate retries;
- explicit expiry, retraction, read-time expiry views, and reactivation only with new supporting event references;
- bounded revision histories, canonical snapshot serialization, export and explicit deletion.

The 9 I4/P10 integration tests cover:
- persistence disabled by default;
- rejection unless SENTIMENT_DISPOSITIONS is explicitly in the P10 allowlist;
- encrypted save, restore and multi-revision round trip;
- rollback when encrypted persistence fails;
- explicit deletion of non-empty and empty persisted snapshots;
- use of a distinct PRIVATE P10 record source and existing retention policy.

## 3. Existing P9 synthetic evaluation

Command:

~~~bash
PYTHONPATH=src:.test-deps python3 scripts/evaluate_efes.py --output logs/efes-evaluation-v1.23.json
~~~

Result: 9/9 passed.

- Report: `logs/efes-evaluation-v1.23.json`
- SHA-256: `3b95e370f44fc7a7211608e8e2edf6ef3e4c37b018194f3343af2ddad52a3760`

This remains an engineering regression suite for existing EFES components. It is not a human sentiment benchmark, psychological evaluation, clinical assessment or evidence of subjective experience.

## 4. P10 encrypted persistence boundary

I4 adds `EFESStateKind.SENTIMENT_DISPOSITIONS` to P10 and maps it to the bounded `SentimentDispositionSnapshot` serializer. P10 continues using the existing EncryptedMemoryStore; I4 introduces no second cryptographic implementation.

The type is not inserted into any existing application allowlist automatically. An application must construct an `EFESStatePersistenceConfig` that explicitly includes SENTIMENT_DISPOSITIONS and pass the adapter to `SentimentStore`. The default `SentimentStore(registry)` is in-memory and performs no disk I/O.

On restore, the caller must register permitted non-personal targets before constructing the persisted store. A snapshot referencing an unknown or kind-mismatched target fails closed. Retention follows P10's explicit adapter configuration. No timer or background expiry task is started.

## 5. Wheel build and isolated verification

Build command:

~~~bash
python3 -m build --wheel --no-isolation
~~~

The final wheel is built and then installed in a fresh temporary target directory with `pip install --no-deps --target`. The isolated smoke test verifies:
- `hea.__version__ == "1.23.0"`;
- public I4 target registry, evidence, policy, engine, store and disposition imports;
- a synthetic registered project target yields a POSITIVE disposition from structured evidence;
- a repeated revision append is idempotent;
- P10 SENTIMENT_DISPOSITIONS allowlist save, close/reopen, encrypted restore and explicit delete work;
- importing the ordinary EFES/I4 API does not eagerly load P10 persistence or the legacy affect engine; requesting P10 types loads the persistence module lazily.

Final artifact:

- Wheel: `dist/hea-1.23.0-py3-none-any.whl`
- Size: **196,958 bytes**
- SHA-256: `78c40240e808830a808ec38271c04a61b1bc241cb0f5ad052e29911c3792aef3`

The isolated smoke test passed using the installed wheel and the test environment's declared runtime dependencies. It exercised a registered PROJECT target, a POSITIVE disposition, idempotent in-memory append, explicit P10 encrypted save/reopen/restore and explicit deletion of the encrypted logical record.

## 6. Backup and source boundary

A complete pre-change working-tree archive was created before I4 modifications, including the existing I1–I3 working-tree state:

- `/home/mrrat0/HEA-I4-prechange-20261228-094539.tar.gz`
- SHA-256: `1711a5b260dcf3f5005c6e08ae87fe16100e7ed90f7761cf7ba825d884b217bf`

I4 adds `src/hea/efes/core/sentiment.py` and its test suites, updates P10's serialization dispatch for one new allowlisted state type, exports the public API, and updates release/specification documentation. The encrypted-memory implementation, existing P10 envelope and existing state serializers are reused.

The working tree has Git metadata; changes remain uncommitted. No commit was created as part of this task.

## 7. Scope and limitations

- Targets must be registered explicitly as non-personal objects. The registry enforces allowed kinds and rejects known personal/account/relationship namespaces. The application owner is responsible for validating the actual semantic nature of an opaque registered reference; this is not a general-purpose entity classifier.
- Evidence is structured metadata and references only. I4 does not ingest or parse conversations, prompts, transcripts, webpages, audio or arbitrary raw text.
- No person/relationship dispositions, attachment model, dependency model or mention-frequency preference inference is implemented.
- UNKNOWN or insufficient evidence remains UNRESOLVED; AMBIVALENT requires known opposing evidence and a policy that preserves it.
- Valence and importance are optional policy-controlled outputs. They are algorithmic fields, not human feeling intensity. Confidence remains unset and uncalibrated.
- P10 persistence is opt-in and allowlisted. No Host/runtime default or existing allowlist is silently widened.
- Store expiry and retraction are explicit operations; I4 creates no timer or background worker.
- `delete_all()` removes the in-memory history and P10 logical record when configured. It does not guarantee forensic erasure of independent backups or external copies.
- I4 does not update EmotionGraph automatically, connect to Host/LLM/memory text, grant capabilities or execute actions.
- Synthetic tests do not prove real-world sentiment accuracy, psychological validity, consciousness or subjective experience.

## 8. Release conclusion

I4 is verified at its declared engineering scope in HEA 1.23.0. Compilation, all 955 tests, all 72 I4 core tests, all 9 I4/P10 integration tests, the existing 40-test P10 suite, P9 synthetic evaluation and the final isolated wheel smoke test passed.

**Next increment:** I5 — AffectiveRepresentation, a read-only integrated snapshot built from validated references without inventing missing or neutral state.
