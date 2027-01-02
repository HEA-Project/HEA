# Fine-C4 — Model adaptation stage

**HEA release at start:** 1.33.1
**Specification version:** 0.2.0
**Date:** 2026-12-29

Fine-C4 adapts the base language model for the decision component inside HEA. The goal is not to turn HEA into a question-answer chatbot. The training examples are behavioral trajectories and next-decision/next-action transitions grounded in explicit state, observations, goals, budgets and observed outcomes.

The model does not provide autonomy by itself. The HEA runtime supplies scheduling, state continuity, memory, affective/need representations, validation, arbitration and capability boundaries.

## Decisions

- Base model: Qwen3-8B-Base, repository Qwen/Qwen3-8B-Base (Apache License 2.0).
- Fine-tuning: QLoRA over a 4-bit NF4 training representation; export target is a Q4_K_M GGUF base paired with a GGUF LoRA adapter.
- Do not train directly from a Q4_K_M GGUF file.
- Dataset: behavioral episodes, not a Q&A-only corpus.
- Three distinct roles: Generator, Critic and Adjudicator.
- The current episode outcome is withheld from the current decision target; it may appear later as observed history.
- No hidden chain-of-thought transcripts or real personal conversations are required.
- Model decisions become typed proposals; they do not bypass HEA Host, ACP or P13 execution authorization.

## Milestone status

| Milestone | Scope | Status |
|---|---|---|
| FC4-01 | Base model and technical selection | Qwen3-8B-Base selected; public Apache-2.0 model |
| FC4-02 | Three-teacher roles and schemas | Specification completed |
| FC4-03 | Local teacher execution and dataset engineering | Per-candidate atomic checkpointing, one bounded schema-repair retry and provenance-preserving v0.2 checkpoint migration implemented; Colab v1.33.1 bundle/notebook prepared; actual rerun remains pending |
| FC4-04 | Colab T4 QLoRA pipeline | Script and notebook prepared; no training run |
| FC4-05 | GGUF Q4_K_M export | Export script prepared; no model exported |
| FC4-06 | HEA integration | Base completion adapter and bounded decision proposal layer implemented; real model and full scheduler integration pending |

## Documents

- FC4-02-TEACHER-SYSTEM-v0.1.md
- FC4-03-DATASET-ENGINEERING-v0.1.md (historical baseline)
- FC4-03-TEACHER-EXECUTION-v0.2.md
- FC4-03-VERIFICATION-v0.2.md
- FC4-04-QLORA-TRAINING-v0.1.md
- FC4-05-GGUF-EXPORT-v0.1.md
- FC4-06-HEA-INTEGRATION-v0.1.md
- FC4-02-VERIFICATION-v0.1.md
- FC4-VERIFICATION-v1.28.0.md

## Tools

- scripts/fine_c4/create_colab_bundle.py — create a clean Colab source ZIP
- scripts/fine_c4/run_teachers.py — sequential local Teacher A/B/C inference in 4-bit NF4
- scripts/fine_c4/prepare_rights_review.py — candidate report and fail-closed rights template
- scripts/fine_c4/finalize_candidates.py — explicit responsible-adult rights decisions
- scripts/fine_c4/select_accepted.py — critic/adjudicator and deterministic acceptance gate
- scripts/fine_c4/validate_dataset.py — schema, provenance, hash and semantic validation
- scripts/fine_c4/build_sft_dataset.py — scenario-grouped prompt-completion dataset generation
- scripts/fine_c4/train_qlora.py — QLoRA training script for Colab T4
- scripts/fine_c4/export_gguf.py — base Q4_K_M + adapter GGUF export
- spec/Fine-C4/prompts/ — versioned Generator (v0.2.1), Critic and Adjudicator prompts
- notebooks/Fine-C4/FC4-03-Teachers-T4.ipynb — local teacher and pilot-dataset notebook
- notebooks/Fine-C4/FC4-04-QLoRA-T4.ipynb — controlled QLoRA training notebook
- spec/Fine-C4/scenarios/scenarios-v0.1.jsonl — 30 simulated pilot scenarios
- src/hea/llm/completion_backend.py — loopback-only raw completion adapter for a Base model
- src/hea/autonomy/decision.py — typed, validated non-executable decision proposal

The FC4-03 notebook revision 1.33.14 evaluates Teacher C with the complete
scenario contract and adjudicator prompt v0.2.1. It imports matching validated
Teacher B checkpoints from `reviews.jsonl.critic.partial.jsonl` and its manifest
when available. Keep these files and the original approved episodes in Drive.
New adjudicator reviews, selection reports and SFT outputs use separate names.
Acceptance thresholds and human rights approvals remain unchanged. A successful
review does not guarantee enough independent groups for SFT.

Revision 1.33.16 uses adjudicator prompt v0.3 and the advisory
`scenarios/adjudication-expectations-v0.3.json` guide. The original scenario
catalog and human approvals remain unchanged. The notebook first evaluates up
to six representative approved scenarios, saving complete contracts, episodes,
critic reviews and adjudications in a sample report. Inspect the report before
setting `RUN_FULL_REVIEW = True` in the sample cell. Full review reuses matching
sample decisions and validated critic checkpoints. The guide does not override
the contract or establish that an episode should be accepted.

Revision 1.33.15 imports matching validated checkpoints for both teachers.
When Teacher C still returns an invalid result after bounded repairs, the
episode is marked pending in the review status report and processing continues.
No adjudicator decision is fabricated. Selection excludes episodes without
a complete review pair. The pilot summary separates accepted, rejected and
pending counts. To retry pending cases, use a new review output path and pass
the previous output as both checkpoint bases. Existing valid decisions are
reused only when their inputs and model provenance match.

Revision 1.33.24 repairs invalid evidence fields in place when the rest of
a Teacher C result is valid. The model supplies the missing rationale or
reference, and the runner validates the merged result. Scores and dispositions
are preserved during field repair. Existing v0.8 checkpoints remain compatible.
A structurally valid review still requires inspection for relevant evidence
and justified scores, especially when all dimensions receive 4.

Revision 1.33.23 compacts repeated Teacher C context and repair prompts.
The original trajectory text remains available through the reference catalog,
including any text beyond the quoted excerpt. Independent assessments and
critic findings are passed without duplicate provenance. Existing v0.8
checkpoints remain compatible. Oversized prompts are marked pending without
discarding saved reviews.

Revision 1.33.22 uses Teacher C v0.8 with references to original text.
The runner presents stable E references for trajectory excerpts and C references
for contract excerpts. Teacher C selects references and explains their relevance.
The runner expands them into the existing evidence format and rejects unknown
references. This preserves source text without relying on model transcription.
Human review is still required to assess whether a cited excerpt supports a
score. Previous artifacts are preserved and full review remains disabled by default.

Revision 1.33.21 accepts unambiguous evidence formatting variants from
Teacher C v0.7. Singleton objects and numeric step locations are normalized.
A generic location is resolved only when the exact quote uniquely identifies
a step or termination. Quotes, scores and decisions are never rewritten.
Unresolved evidence remains subject to validation and bounded repair.

Revision 1.33.20 uses structured Teacher C assessments with prompt v0.6.
Contract compliance and per-score citations are separate from the short summary
and actual required corrections. The runner checks cited text against the
trajectory and contract. Validated assessments are stored in
`*.assessment-evidence.jsonl` and bound to their review results. The independent
assessment and final reconciliation remain separate passes. Review checkpoints
and diagnostic attempts are preserved. Inspect the six-scenario sample before
setting `RUN_FULL_REVIEW = True`. Model judgments still require human review.

Revision 1.33.19 calibrates both Teacher C passes with prompt v0.5. The summary
separates contract compliance from trajectory quality. Each score of 4 needs
a quoted step or termination and a short rationale. The runner checks that
the quote exists. A human still needs to assess its relevance and the critic
disagreement. Failed attempts are saved next to the review output as
`*.invalid-attempts.jsonl` when they occur. These diagnostic records are
excluded from the training dataset. The sample notebook remains gated by
`RUN_FULL_REVIEW = False` and preserves prior checkpoints.

Revision 1.33.17 evaluates Teacher C in two passes. The first receives the
contract and trajectory without the generator's self-evaluation or critic
review. The second compares the independent assessment with the critic. Both
passes are checkpointed and bound together. Non-ACCEPT results must cite an
existing step or termination and a verbatim contract clause. The validator
checks the references, and a person must still judge their relevance.

Generator v0.2.2 discourages repeated waiting and rejects more than two
consecutive wait/idle steps without new observations in newly generated
trajectories. Existing approved episodes are preserved. To generate a separate
candidate for a specific scenario, use a new output path, for example

```bash
python scripts/fine_c4/run_teachers.py --stage generate \
  --scenario-id waiting-01-cooldown_wait \
  --episodes-output /path/to/new/episodes.generated.jsonl
```

Repeat `--scenario-id` for additional scenarios. Newly generated candidates
require their own rights review before teacher evaluation. The notebook sample
evaluates existing approved episodes and never transfers approvals to new ones.

## Completion rule

A milestone is not complete merely because a script or document exists. Actual teacher inference outputs, completed human rights reviews, accepted dataset, Colab training metrics, exported GGUF files, model-load tests and held-out evaluations must be recorded before the corresponding execution milestone can be marked complete.
