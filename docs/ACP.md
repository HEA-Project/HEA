# ACP core — v0.8.0

## Scope and terminology

ACP is the HEA subsystem for **Autonomous Processing**, implemented here as a bounded candidate scheduler. v0.8.0 does not independently invent goals, query an LLM or run itself in the background. A caller supplies a finite set of structured candidates; ACP filters, ranks and schedules them.

A candidate is data, not executable code. It names an operation that must already exist in a sealed, explicit registry. The scheduler does not dynamically import modules or accept shell commands, URLs, scripts or function bodies in candidate payloads.

## Internal-operation trust boundary

The operation registry is an allowlist and must be populated only by trusted project code before it is sealed. This is not an operating-system sandbox: a malicious or incorrectly implemented registered Python handler could still use resources available to its process. Production deployment must register only reviewed internal handlers and run the HEA process with minimum OS privileges. No network client, shell wrapper, browser, message sender or permission-management API is supplied by ACP v0.8.0.

## Candidate format

Each `Candidate` includes:

- safe opaque IDs for candidate, operation, topic and duplicate key;
- normalized utility, novelty and risk in [0, 1];
- estimated token reservation and execution time;
- a small JSON object payload (maximum 8192 UTF-8 bytes);
- a short rationale field.

Identifiers must use a restricted ASCII syntax. The payload must be valid standard JSON and cannot contain executable code. Operation handlers must validate any payload fields they consume. Candidate content is never automatically written to long-term memory.

## Scoring and selection

The current version uses a deterministic heuristic:

```text
score = 0.60 * utility + 0.25 * novelty - 0.75 * risk
```

Candidates are considered by descending score. A candidate is skipped if it is duplicated, above the configured risk ceiling, below the score threshold, in topic cooldown, or its operation is not allowlisted. This score is a scheduling heuristic, not a learned reward or measure of consciousness.

## Budgets

Each cycle has maximum steps, estimated tokens and wall-clock seconds. The process also tracks per-UTC-day step and token reservations. A reservation is consumed before an operation begins, including failed or timed-out operations, to discourage retry loops. A handler receives its reserved token budget and monotonic deadline, and must remain cooperative and respect them.

The daily ledger in v0.8.0 is **RAM-only**. It resets when the process restarts and is therefore an operational throttle, not a tamper-proof security control. A later release may move it into a durable, host-controlled store.

Topic cooldowns and a bounded duplicate-key history reduce repeated work. Both histories are bounded to prevent unbounded state growth.

## Idle behavior

An empty candidate list, or a cycle in which no candidate passes the filters, returns `IDLE` with zero steps. ACP does not create work merely to stay active. No spontaneous messages are produced.

## Failure handling

Individual operation exceptions and timeouts are recorded as failed decisions; they do not crash the scheduler. Their budgets remain consumed. A handler exceeding its token reservation is treated as a contract failure. `asyncio.wait_for` requests cancellation on timeout, but a handler that blocks the event loop or ignores cancellation can still harm process responsiveness; implementations must be async and cooperative.

## Limitations

- No autonomous candidate generation or LLM integration.
- No automatic scheduler/background daemon.
- No external actions or permissions are available to the engine.
- No durable daily budget ledger across process restarts.
- No semantic duplicate detection; duplicate keys are exact identifiers.
- Registry allowlisting is not process isolation or a sandbox.
