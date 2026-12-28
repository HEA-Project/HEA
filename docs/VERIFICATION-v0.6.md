# Verification record — HEA v0.6.0

## Scope

Text chat engine, privacy defaults, explicit lexical memory retrieval, package integration and command-line entry point. Tests use a deterministic capture backend and synthetic memory records.

## Test results

- Full test suite: **124 passed** (21 chat tests plus 103 carried forward from v0.1–v0.5).
- Syntax compilation: passed for all modules and tests.
- New-session behavior, successful turns, history inclusion, history trimming and clearing: passed.
- Failed model generation leaves session history unchanged: passed.
- Conversation is not persisted, both with memory disabled and with explicit retrieval: passed.
- Memory retrieval is disabled by default: passed.
- Explicit retrieval selects matching synthetic records and returns record IDs: passed.
- SECRET records are excluded: passed.
- Retrieved memory is JSON-serialized, marked untrusted, and sent as user context rather than a system-role message: passed.
- Input, output, context, history, memory count and record-candidate limits: passed.
- Chat uses only system/user/assistant roles; no tool role: passed.
- Wheel built with the environment's preinstalled build backend and installed into an isolated target directory: passed.
- Installed wheel import/version check: passed (HEA 0.6.0).
- Installed `hea-chat --help`, `hea --version` and `hea-memory --help`: passed.

## Security and privacy boundaries

- Chat history remains inside the `ChatSession` object in RAM.
- The chat engine does not call memory write/update/delete APIs.
- `SECRET` records are never added to model context by the retrieval function.
- Retrieved records are untrusted content, not privileged instructions. This is a mitigation, not a proof that prompt injection is impossible.
- Memory retrieval scans at most the configured number of newest active records and uses lexical token overlap only. It is not semantic or vector retrieval.
- The model still depends on the existing local-only, loopback-restricted LLM adapter.

## Not measured or verified

- No real llama.cpp model was used for quality or throughput measurements in this build.
- No target Arch laptop performance or RAM measurement has been performed; Desktop Commander device remains offline.
- The model's language quality, template compatibility, and prompt-injection resilience are not certified.
- Session RAM is not secure erasure; data may remain in interpreter memory until reclaimed.

## Status

- Source tests: passed in build environment.
- Wheel build/install: passed in isolated target directory.
- Actual runtime/model integration: not tested against a live inference model.
- Target Arch machine: not tested or modified.
