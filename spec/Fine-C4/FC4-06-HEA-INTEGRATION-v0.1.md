# FC4-06 — HEA Runtime Integration

**Version:** 0.1.0
**Status:** adapter and decision-proposal layer implemented; real model integration pending trained/exported artefacts
**Date:** 2026-12-28

## Design

HEA already provides a loopback-only LlamaCppBackend for chat-completion models. Llama 3.1 Base is not an Instruct model, so Fine-C4 adds LlamaCppCompletionBackend, which uses the raw llama.cpp /completion endpoint and a dedicated HEA-C4-BASE-PROMPT-V1 serialization rather than assuming a chat template.

AutonomyDecisionController accepts a bounded JSON snapshot of the current scenario, initial state, observations, history and remaining budget. It requests exactly one JSON decision/action proposal and validates:
- selected goal is declared or null;
- reason codes belong to the fixed enum;
- uncertainty is finite and in [0, 1];
- action kind and target are an allowlisted pair;
- parameters are bounded and contain no shell, command, URL or credential fields;
- response contains no extra fields.

The result is a typed AutonomyDecisionProposal. It has no execution method and does not itself invoke ACP, OS, network, filesystem or tools. Downstream operations remain subject to the Host's existing allowlists, P13 authorization and application/human confirmation for consequential effects.

## Use

~~~python
from hea.autonomy import AutonomyDecisionContext, AutonomyDecisionController
from hea.core.config import HEAConfig
from hea.runtime import HEARuntime

runtime = HEARuntime.with_local_base_llm(HEAConfig())
controller = AutonomyDecisionController(runtime.llm_service)
~~~

Start the runtime and the local llama.cpp server before calling controller.propose(context). Provide only a structured, bounded current snapshot. Stop the runtime cleanly after use.

## Scope boundary

FC4-06 does not implement a complete autonomous scheduler loop. It does not demonstrate free will, subjective experience or human-equivalent cognition. It supplies a base-model decision proposal interface that future HEA orchestration can call repeatedly under explicit budgets, state persistence, monitoring and action authorization.

## Acceptance tests still required with the real model

- Verify exact base revision and adapter pair.
- Verify prompt serialization against the training prompt protocol.
- Parse JSON response with no extra fields.
- Exercise wait/idle/abstain behavior and unknown-goal rejection.
- Exercise over-budget, malformed, adversarial-observation and out-of-scope action rejections.
- Verify no model proposal bypasses P13 or directly executes an external effect.
- Measure decision quality on held-out scenarios; report results by rubric dimension.
