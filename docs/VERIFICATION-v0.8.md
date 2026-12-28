# Verification record — HEA v0.8.0

## Scope

Candidate validation, registry sealing, deterministic scheduling, duplicate suppression, topic cooldown, cycle/daily budgets, timeout/failure behavior and regression suite.

## Test results

## Test results

- Full test suite: **181 passed** (32 ACP-specific tests plus 149 carried forward from v0.1–v0.7).
- Syntax compilation: passed for all source and test modules.
- Empty/no-useful-candidate cycles return IDLE without executing work.
- Risk ceiling, minimum score, allowlist, exact duplicate and topic cooldown filters: passed.
- Candidate scoring order is deterministic and stable for fixed inputs.
- Per-cycle and daily step/token limits: passed.
- UTC day rollover uses the host-provided clock; callers cannot override the timestamp per cycle.
- Timeout and exception handling: passed; attempted operations consume reserved budget.
- Payload shape/size, safe identifiers and numeric validation: passed.
- Topic cooldown and duplicate history are bounded.
- Wheel build/install into an isolated target directory: passed.
- Installed-wheel import, version check and deterministic ACP cycle smoke test: passed.
- Installed `hea --version`, `hea-chat --help` and `hea-memory --help`: passed.
- Extracted ZIP test suite: pending final packaging run.

## Explicit limitations

- The daily ledger is in-memory and resets after process restart.
- The operation registry is an allowlist for trusted code, not an OS sandbox.
- No real background ACP daemon, LLM candidate generator or external operation adapter is included.
- Async timeouts rely on cooperative cancellation.
- Scoring coefficients are prototype scheduling heuristics, not scientifically validated reward values.
