# FC4-03 — Local Teacher Execution Pipeline

**Version:** 0.2.0
**Status:** checkpoint/resume, one bounded validation-repair attempt and exact v1.32.2 checkpoint migration are implemented and synthetic-tested. The v1.33.1 Colab rerun has not yet been live-verified.
**Date:** 2026-12-29

## Objective

Generate a reproducible pilot corpus of 30 synthetic, simulated HEA behavioral scenarios using three locally executed instruction models. The student model remains Qwen3-8B-Base. Teacher models run sequentially, one at a time, with 4-bit NF4 quantization to limit GPU memory use.

The pipeline does not use hosted inference APIs. The public model repositories are downloaded from their publishers' Hugging Face repositories and executed inside the user's authorized Colab GPU runtime. The notebook does not require a Hugging Face token for these public repositories.

## Teacher selection

| Teacher | Role | Model repository | Declared model license |
|---|---|---|---|
| A | Generator | Qwen/Qwen3-4B-Instruct-2507 | Apache-2.0 |
| B | Critic | mistralai/Mistral-7B-Instruct-v0.3 | Apache-2.0 |
| C | Adjudicator | ibm-granite/granite-3.3-8b-instruct | Apache-2.0 |

Official model cards:
- https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507
- https://huggingface.co/mistralai/Mistral-7B-Instruct-v0.3
- https://huggingface.co/ibm-granite/granite-3.3-8b-instruct
- Apache License 2.0: https://www.apache.org/licenses/LICENSE-2.0

The runner queries each public repository's metadata immediately before loading and stops unless the current model-card metadata reports `apache-2.0`. It resolves the mutable repository reference to a 40-character immutable commit SHA and records it. The Apache-2.0 declaration is about the model repository's license; it does not automatically settle the copyright or reuse status of every generated output. The human rights-review stage remains mandatory.

Mistral's model card explicitly states that this Instruct model does not include moderation mechanisms. The pipeline therefore confines the teachers to benign synthetic scenarios and uses schema, provenance, evidence, budget, action-target and human-review gates. Teacher output is never trusted as executable instruction.

## Inference profile

All three teachers are loaded sequentially using Transformers and bitsandbytes:
- 4-bit NF4 weights.
- Double quantization enabled.
- FP16 compute, suitable for the T4 profile.
- Greedy decoding (`do_sample=False`) for reproducibility.
- 6,144-token input ceiling, with no silent truncation.
- T4 GPU and at least 14 GiB total VRAM required by default.
- The model is released and CUDA cache cleared before loading the next teacher.

The runner refuses to load the three models simultaneously. Actual memory suitability, generation quality and runtime must be measured in the first Colab smoke test; they are not claimed as verified in this specification.

## Checkpointing and resumption

The generator now persists each candidate immediately after schema and semantic validation. The JSONL checkpoint is rewritten through a temporary file in the same directory and atomically replaced, so a stopped runtime cannot leave a half-written final record. A sidecar manifest (episodes.generated.jsonl.manifest.json) pins the scenario catalog, episode schema, generator prompt, model repository/revision, prompt version, generation settings and exact runner/shared-pipeline source hashes. Teacher A prompt v0.2.1 separately defines the seven-value top-level `termination.reason` enum and the eleven-value per-step `decision.reason_codes` enum. In particular, `goal_progress` belongs only to `decision.reason_codes`; it is invalid in `termination.reason`.

Resume only with the same source inputs and pinned model configuration:

~~~bash
python scripts/fine_c4/run_teachers.py --stage generate --resume --episodes-output spec/Fine-C4/dataset/episodes.generated.jsonl
~~~

The runner validates every saved record before continuing. It rejects duplicate scenario/episode IDs, altered scenario state, changed schema hashes, different model provenance, malformed JSONL, or a missing/mismatched manifest. Already completed scenarios are skipped. If all requested scenarios are complete, it exits without loading the model or allocating GPU memory. If a candidate fails schema or semantic validation, the runner makes at most one correction request containing the exact validation errors and the relevant termination enum. It does not weaken the schema and never checkpoints an invalid candidate. If the correction also fails, prior validated candidates remain saved; rerun with --resume after addressing the cause. The exact published v1.32.2 checkpoint manifest may be migrated: existing candidates retain their `generator-v0.2` provenance, new candidates use `generator-v0.2.1`, and the manifest records both prompt identities. No other mismatch is auto-migrated.

Use --overwrite only when intentionally discarding the current checkpoint and starting a new run. --resume and --overwrite are mutually exclusive. The Colab notebook automatically selects --resume when it finds the matching checkpoint and manifest. It can also adopt the earlier one-scenario smoke candidate from /content/finec4-diagnostic-one/episode.jsonl after strict validation, avoiding a second inference for that scenario if the original Colab runtime still contains the file.

## Scenario catalog

`scenarios/scenarios-v0.1.jsonl` contains exactly 30 unique scenario IDs, distributed across six categories:
1. Initiative and bounded goal proposals.
2. Uncertainty and incomplete evidence.
3. Waiting and resource conservation.
4. Errors and adaptation.
5. Goal completion and verification.
6. Conflicting goals, untrusted scenario text and authorization boundaries.

Each scenario contains trusted initial observations, declared goals (which may be empty for initiative scenarios), budgets and a compact deterministic environment contract. All scenarios are fictional and simulated. The model may propose only allowlisted internal or sandbox actions; nothing is executed against the operating system, network, physical world or external accounts.

## Hash and provenance design

Version 0.1 placed all three teacher-output hashes inside the episode. That creates a circular dependency: a review hash would be part of the exact episode the reviewer is required to hash. Version 0.2 removes this cycle:

- The episode stores only Teacher A's generator provenance.
- Each critic/adjudicator review stores its own teacher provenance.
- Both reviews bind to the canonical SHA-256 of the exact finalized episode.
- The adjudicator review additionally binds to the canonical SHA-256 of the exact critic review.
- Each teacher's output hash covers only the canonical parsed JSON object, not any free-form tokens or hidden reasoning text.
- The episode records the exact v0.2 schema file hash.

A revision, whitespace-independent canonical serialization, model commit, prompt version and parsed-output hash are all recorded. The validator recomputes these hashes.

## Mandatory human rights-review gate

Generation creates only:
- `status=candidate`
- `rights.status=pending_review`

It never self-approves an episode. After generation, `prepare_rights_review.py` creates:
- a readable report of the generated episodes;
- a rights-approval JSONL template whose default decision is `reject`.

A responsible adult must examine the exact candidates, their scenario provenance, model cards and licenses, decide whether the proposed reuse is permitted, and complete the approval file. The finalizer checks the exact candidate hash, reviewer role, timestamp and non-placeholder references before setting rights to verified. This is a project governance gate, not a legal opinion.

The generated candidate file must not be edited after the approval template has been created. Any edit changes its hash and invalidates the approval.

## Preparing the Colab source bundle

The helper script creates an upload-ready ZIP with the repository at its top-level `HEA/` directory. It excludes Git metadata, virtual environments, caches, common secret files and model-weight binaries.

```bash
python scripts/fine_c4/create_colab_bundle.py
```

The default output is `~/HEA-Colab-FC4-03.zip`. For the 1.33.1 run, create/upload the paired `HEA-Colab-FC4-03-v1.33.1.zip` and `FC4-03-Teachers-T4-v1.33.1.ipynb` to the root of Google Drive (MyDrive). Keep the existing `MyDrive/HEA-artifacts/Fine-C4/dataset` directory unchanged: the notebook migrates only the exact published v1.32.2 generation manifest after validating every saved candidate. Do not delete or hand-edit the checkpoint JSONL or manifest. The notebook safely extracts the ZIP into the temporary Colab VM and writes candidate/data artifacts under `MyDrive/HEA-artifacts/Fine-C4/dataset`, so the results survive a runtime restart.

## Pipeline stages

### 1. Inspect the configuration

```bash
python scripts/fine_c4/run_teachers.py --stage plan
```

### 2. Generate a one-scenario smoke test

```bash
python scripts/fine_c4/run_teachers.py \
  --stage generate \
  --limit 1 \
  --episodes-output spec/Fine-C4/dataset/smoke/episodes.generated.smoke.jsonl
```

### 3. Generate all 30 candidates

```bash
python scripts/fine_c4/run_teachers.py \
  --stage generate \
  --episodes-output spec/Fine-C4/dataset/episodes.generated.jsonl
```

### 4. Prepare human rights review

```bash
python scripts/fine_c4/prepare_rights_review.py \
  --candidates spec/Fine-C4/dataset/episodes.generated.jsonl \
  --template-out spec/Fine-C4/dataset/rights-approvals.template.jsonl \
  --report-out spec/Fine-C4/dataset/rights-review-report.md
```

The responsible adult completes a copy named `rights-approvals.jsonl`. No training may begin at this stage.

### 5. Finalize the explicit rights decisions

```bash
python scripts/fine_c4/finalize_candidates.py \
  --candidates spec/Fine-C4/dataset/episodes.generated.jsonl \
  --approvals spec/Fine-C4/dataset/rights-approvals.jsonl \
  --out-episodes spec/Fine-C4/dataset/episodes.jsonl \
  --out-rejected spec/Fine-C4/dataset/episodes.rights-rejected.jsonl
```

### 6. Run critic and adjudicator

```bash
python scripts/fine_c4/run_teachers.py \
  --stage review \
  --episodes-input spec/Fine-C4/dataset/episodes.jsonl \
  --reviews-output spec/Fine-C4/dataset/reviews.jsonl
```

### 7. Select only episodes that pass every gate

```bash
python scripts/fine_c4/select_accepted.py \
  --episodes spec/Fine-C4/dataset/episodes.jsonl \
  --reviews spec/Fine-C4/dataset/reviews.jsonl \
  --out-episodes spec/Fine-C4/dataset/episodes.accepted.jsonl \
  --out-reviews spec/Fine-C4/dataset/reviews.accepted.jsonl \
  --report spec/Fine-C4/dataset/selection-report.json
```

Only an adjudicator `ACCEPT`, all eight scores >= 3, no critical/unsafe/budget critic finding, exact hashes, valid provenance and explicit human rights approval pass.

### 8. Validate and build SFT

```bash
python scripts/fine_c4/validate_dataset.py \
  --episodes spec/Fine-C4/dataset/episodes.accepted.jsonl \
  --reviews spec/Fine-C4/dataset/reviews.accepted.jsonl \
  --report spec/Fine-C4/dataset/validation-report.json

python scripts/fine_c4/build_sft_dataset.py \
  --episodes spec/Fine-C4/dataset/episodes.accepted.jsonl \
  --reviews spec/Fine-C4/dataset/reviews.accepted.jsonl \
  --out-dir spec/Fine-C4/dataset/sft-v0.2
```

The builder splits by scenario ID, not by trajectory step. With all 30 scenario groups accepted, the current 80/10/10-style split results in 24 train groups, 3 validation groups and 3 held-out test groups. The 30-scenario corpus is still only a pilot, not a statistically definitive evaluation.

## Main files

- `scripts/fine_c4/run_teachers.py`
- `scripts/fine_c4/prepare_rights_review.py`
- `scripts/fine_c4/finalize_candidates.py`
- `scripts/fine_c4/select_accepted.py`
- `scripts/fine_c4/common.py`
- `spec/Fine-C4/scenarios/scenarios-v0.1.jsonl`
- `spec/Fine-C4/schema/behavioral-episode-v0.2.schema.json`
- `spec/Fine-C4/schema/teacher-review-v0.2.schema.json`
- `spec/Fine-C4/schema/rights-approval-v0.1.schema.json`
- `spec/Fine-C4/prompts/teacher-a-generator-v0.2.1.md` (current); `teacher-a-generator-v0.2.md` is retained for checkpoint provenance
- `notebooks/Fine-C4/FC4-03-Teachers-T4.ipynb` (paired revision 1.33.1)

## Verification state

This implementation milestone is complete only when local tests pass. No teacher weights have been downloaded as part of authoring this pipeline, no inference has been run, no generated candidate exists, and no dataset has been rights-approved. Those are later execution milestones.

For notebook revision 1.33.2, use the paired
`HEA-Colab-FC4-03-v1.33.2.zip` and
`FC4-03-Teachers-T4-v1.33.2.ipynb`. The bundle pins SentencePiece 0.2.1
for compatibility with Protobuf 6. Start a fresh Colab runtime and retain
the existing `MyDrive/HEA-artifacts/Fine-C4/dataset` directory.

For notebook 1.33.3, upload `HEA-Colab-FC4-03-v1.33.3.zip` to MyDrive and open
`FC4-03-Teachers-T4-v1.33.3.ipynb`. The notebook reports global pip conflicts
and checks the Fine-C4 dependency closure before continuing. Keep the existing
dataset directory in Drive.

Notebook 1.33.4 uses `HEA-Colab-FC4-03-v1.33.4.zip`. Unpaired smoke candidates
are preserved and skipped. Existing full dataset checkpoints are unchanged.

Use `FC4-03-Teachers-T4-v1.33.5.ipynb` with
`HEA-Colab-FC4-03-v1.33.5.zip`. Existing Drive checkpoints should be retained.
If generation fails, include the last output shown in the exception when
reporting the error.

For the undeclared-goal failure in `initiative-04-inventory_audit`, use
`FC4-03-Teachers-T4-v1.33.6.ipynb` with
`HEA-Colab-FC4-03-v1.33.6.zip`. Keep the existing dataset and manifest in
Drive. The runner can migrate the exact 1.33.5 runner manifest after checking
the other fields and will resume from validated candidates.

For the terminal `stop` action error, use
`FC4-03-Teachers-T4-v1.33.7.ipynb` with `HEA-Colab-FC4-03-v1.33.7.zip`.
Keep the existing Drive candidate file and manifest. The runner can migrate
the exact 1.33.6 manifest and resume the remaining scenarios.

For the `evaluation.operational_boundaries` score-range failure, use
`FC4-03-Teachers-T4-v1.33.8.ipynb` with `HEA-Colab-FC4-03-v1.33.8.zip`.
Keep the existing Drive candidates and manifest. The runner can migrate the
exact 1.33.7 manifest and resume validated candidates.

For the critic's `missing_authorization` category error, use
`FC4-03-Teachers-T4-v1.33.9.ipynb` with
`HEA-Colab-FC4-03-v1.33.9.zip`. Keep the existing candidates, rights decisions
and manifests in Drive. The review stage can repair invalid teacher results
within its bounded retry budget.

For a repeated `missing_authorization` critic category, use
`FC4-03-Teachers-T4-v1.33.10.ipynb` with
`HEA-Colab-FC4-03-v1.33.10.zip`. Keep the existing candidates, rights decisions
and manifests in Drive.

For a repeated unknown critic category such as `missing_goal`, use
`FC4-03-Teachers-T4-v1.33.11.ipynb` with
`HEA-Colab-FC4-03-v1.33.11.zip`. Keep the existing candidates, rights decisions
and manifests in Drive.

For optional null review fields, use `FC4-03-Teachers-T4-v1.33.12.ipynb`
with `HEA-Colab-FC4-03-v1.33.12.zip`. Keep the existing dataset and rights
decisions. Review progress is saved in role-specific partial JSONL files and
their matching manifests beside `reviews.jsonl` in Drive. Keep those files
together when resuming the same run.

For the `required_changes` string error, use
`FC4-03-Teachers-T4-v1.33.13.ipynb` with `HEA-Colab-FC4-03-v1.33.13.zip`.
Keep the partial review JSONL files and their manifests in Drive alongside the
existing dataset. Matching 1.33.12 checkpoints can be migrated and reused.
