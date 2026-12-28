# EFES P9 — Synthetic Evaluation

**Release:** HEA 1.15.0  
**Evaluation matrix:** \`tests/test_efes_evaluation.py\`  
**Runner:** \`scripts/evaluate_efes.py\`  
**Default report:** \`logs/efes-evaluation-v1.15.json\`

## Purpose

P9 adds a repeatable software regression matrix for the implemented EFES P0–P8 contracts and behavior. It exercises deterministic outputs for equivalent synthetic inputs, uncertainty propagation, concurrent immutable episode graphs, bounded mood dynamics, parameter ablation, proposal TTL and review-only semantics.

Run the evaluation from the repository root:

\`\`\`bash
python3 scripts/evaluate_efes.py
\`\`\`

The runner executes the P9 suite, prints each test result and atomically writes a JSON report containing the release, Python/platform metadata, execution time, summary counts, scenario IDs, status and scope limitations. A failing scenario gives the process a non-zero exit status. An alternate report destination can be supplied with \`--output PATH\`.

## Evaluation scenarios

1. Equal synthetic appraisal/motivation/arbitration inputs produce equivalent functional proposal outputs. Generated opaque IDs are compared as lineage identifiers rather than treated as deterministic model values.
2. Missing appraisal evidence remains \`UNKNOWN\`; no neutral numeric value is fabricated.
3. Graph updates preserve immutable snapshots and concurrent episodes.
4. Fully unknown affect does not change mood state or create an artificial neutral observation.
5. Repeated updates toward a fixed target remain bounded and monotonically reduce distance to that target.
6. Changing the valence time constant changes the valence response without cross-coupling into the arousal response.
7. Alternating extreme synthetic values remain inside the declared valence/arousal bounds.
8. A motivational proposal expires at its TTL boundary.
9. Acknowledgement is review metadata and does not create an action or executor.

The P8-specific integration tests separately verify Host lifecycle registration, runtime facade use, reviewer-token validation, exact-scope capabilities, revocation, host-owned time, metadata-only events and lack of ACP/execution methods.

## Interpretation and limits

Passing these tests is evidence of software behavior under the defined synthetic fixtures. It is not evidence of psychological validity, a model of human emotional experience, consciousness, clinical performance or empirical accuracy. No human-subject data, psychological labels or learned coefficients are included in this evaluation. Projection weights and mood time constants remain explicit engineering parameters that need independent empirical justification before any psychological interpretation.

P9 does not add an optimizer, auto-calibration, live user evaluation, automatic emotion inference or autonomous action loop.
