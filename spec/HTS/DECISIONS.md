# HTS architectural decision record

## ADR-001 — Deterministic host is the authority
**Decision:** The host alone controls lifecycle, scheduling, memory writes, permissions, resource budgets and external capabilities.  
**Reason:** Model outputs are probabilistic and must not become privileged commands.  
**Status:** Accepted.

## ADR-002 — LLM is a replaceable adapter
**Decision:** HEA uses an `LLMBackend` interface; no single model family is mandatory.  
**Reason:** Model quality, licensing, hardware fit and availability change.  
**Status:** Accepted. Concrete model: pending benchmarks and license audit.

## ADR-003 — Typed event communication
**Decision:** Modules communicate through versioned event envelopes and documented interfaces.  
**Reason:** Reduces coupling and supports testing and replacement.  
**Status:** Accepted. Transport implementation: provisional.

## ADR-004 — External actions denied by default
**Decision:** Initial web capability is read-only. Writes, publishing, purchases, account changes and execution of downloaded code are outside v1.0.  
**Reason:** Prevents an LLM or untrusted content from acquiring authority.  
**Status:** Accepted.

## ADR-005 — External memory, not model fine-tuning, stores experiences
**Decision:** Episodic and semantic learning is handled by explicit memory services. Fine-tuning is optional and not the live learning mechanism.  
**Reason:** Makes data inspectable, deletable and auditable.  
**Status:** Accepted.

## ADR-006 — EFES is functional emulation only
**Decision:** EFES variables are computational state estimates, never evidence of subjective feeling.  
**Reason:** Maintains scientific and user-facing honesty.  
**Status:** Accepted.

## ADR-007 — Target first, model second
**Decision:** Hardware benchmarks precede final model selection. CPU fallback remains mandatory.  
**Reason:** The reported Ryzen/Vega machine has a constrained shared-memory budget.  
**Status:** Accepted.

## ADR-008 — No relational attachment objective
**Decision:** HEA will not optimize for user dependence, exclusivity, emotional attachment or increased session time. Relationship-related state is limited to operational context and continuity.  
**Reason:** Prevents manipulative behavior and keeps the system task-oriented.  
**Status:** Accepted.

## ADR-009 — v1.0 is a specification release
**Decision:** HTS v1.0 does not imply that any runtime module has been implemented.  
**Reason:** Design artifacts and tested software are distinct evidence categories.  
**Status:** Accepted.
