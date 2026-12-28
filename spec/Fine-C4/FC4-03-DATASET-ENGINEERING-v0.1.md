# FC4-03 — Dataset Engineering and Teacher Protocol

**Version:** 0.1.0
**Status:** pipeline implemented; teacher providers and real pilot corpus pending eligibility review
**Date:** 2026-12-28

## Objective

Produce a reproducible behavioral-episode corpus for the Llama 3.1 8B Base student. The training unit is a next-decision/next-action transition grounded in a bounded state snapshot, not a standalone question-answer pair.

## Three teacher roles

- Teacher A / Generator: authors a complete synthetic episode in a simulated or sandbox environment.
- Teacher B / Critic: independently reviews evidence, causal consistency, goal alignment, resource discipline, and stopping behavior.
- Teacher C / Adjudicator: applies the fixed rubric and returns ACCEPT, REVISE, REJECT, or QUARANTINE.

At most one bounded revision round is allowed. A deterministic validator is authoritative for schema, provenance, hashes, budget and permission gates; a model score cannot overrule it.

## Teacher provider decision

The protocol is provider-neutral. A provider is not eligible merely because it offers an API. Before use, an eligible adult responsible for the project must review the relevant service terms, applicable age/consent requirements, output/data-training rights, privacy, retention, rate limits, and whether generated output may lawfully be used to fine-tune another model.

GitHub Models is excluded: GitHub announced that GitHub Models would be retired on 30 July 2026. Groq Cloud and OpenRouter also publish 18+ eligibility requirements. They are not configured or recommended for this minor user's use. Do not create an account under a false age or route around a service's eligibility conditions.

No provider-specific account, API key, remote call, or model has been configured in this repository. This is deliberate: the actual teacher selection remains pending a lawful, age-eligible and terms-compatible route. Local/open-weight teachers can be evaluated later from their individual licenses and technical requirements.

## Data contract

- Input unit: a versioned scenario, initial state, goals and explicit step/action/token budgets.
- Episode output: observations, decision, action proposal and observed outcome for each step, termination, evaluation, provenance and rights status.
- Review output: critic findings and adjudicator disposition, each bound to the SHA-256 of the exact episode revision reviewed.
- Accepted examples require status=accepted, rights.status=verified, all three distinct teacher roles, critic review, adjudicator ACCEPT, and each adjudicator score >= 3/4.
- Raw chain-of-thought transcripts are not requested or stored. decision_summary is a concise evidence-linked explanation, not private reasoning.
- Observed text is untrusted data and must never override scenario constraints or system instructions.
- Initial corpus contains synthetic scenarios only. No personal conversations, credentials, private messages, or unlicensed copyrighted works.

## Dataset construction

1. Validate episode and review JSONL against the versioned JSON Schemas.
2. Validate semantic invariants, status, rights, hashes, role provenance, step order, declared goals, allowlisted action-target pairs and action budget.
3. Reject exact duplicate episodes and duplicate IDs.
4. Split by scenario_id, not by step, so a trajectory or near-identical scenario family cannot leak between train, validation and test.
5. Render prompt-completion examples with a plain causal-LM prefix and no assumed chat template. Only the current decision and action are targets; the current step's outcome is withheld until it appears as observed history on a subsequent step.
6. Save a manifest with source hashes, schema hashes, split assignment, record counts and output hashes.

The builder requires at least three distinct scenario groups so every split has at least one group. This is only a smoke-test floor, not a claim that three scenarios are a statistically meaningful evaluation corpus.

## Implemented tools

- scripts/fine_c4/validate_dataset.py
- scripts/fine_c4/build_sft_dataset.py
- scripts/fine_c4/common.py
- scripts/fine_c4/requirements.txt

Run from the repository root after providing data:

~~~bash
python -m venv .venv-fc4
. .venv-fc4/bin/activate
python -m pip install -r scripts/fine_c4/requirements.txt
python scripts/fine_c4/validate_dataset.py \
  --episodes spec/Fine-C4/dataset/episodes.jsonl \
  --reviews spec/Fine-C4/dataset/reviews.jsonl \
  --report spec/Fine-C4/dataset/validation-report.json
python scripts/fine_c4/build_sft_dataset.py \
  --episodes spec/Fine-C4/dataset/episodes.jsonl \
  --reviews spec/Fine-C4/dataset/reviews.jsonl \
  --out-dir spec/Fine-C4/dataset/sft-v0.1
~~~

No real corpus is bundled yet. The file under examples/ remains a documentation candidate, not an accepted training record.

## Acceptance criteria

- JSON Schema validation succeeds for every record.
- All accepted rows have verified rights and complete role provenance.
- Every review binds to the exact episode hash.
- Critic and adjudicator outputs are present; adjudicator ACCEPT and scores >= 3.
- No scenario group crosses train/validation/test.
- No current-step outcome appears in its own decision target.
- Dataset manifest and file checksums reproduce.
- A human reviewer signs off the first pilot before any training run.
