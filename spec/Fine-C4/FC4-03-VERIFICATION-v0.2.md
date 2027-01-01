# FC4-03 — Verification Report v0.2

**Date:** 2026-12-29
**Implementation commit:** see Git history
**Scope:** local source, schema, prompt, notebook and deterministic rights-gate verification.

## Results

- Full HEA unit test suite: **1,217 tests passed**, zero failures and errors.
- Fine-C4 teacher pipeline tests: **8 passed**, including synthetic checkpoint/resume and checkpoint-tampering rejection.
- All Fine-C4 JSON Schemas were parsed and checked with Draft 2020-12 validation.
- Every Python script under `scripts/fine_c4/` parsed successfully.
- All code cells in `FC4-03-Teachers-T4.ipynb` parsed successfully (16 notebook cells, 11 code cells).
- All teacher runner CLI parsers returned help successfully.
- `run_teachers.py --stage plan` reported 30 unique scenarios and the intended three teacher models with sequential 4-bit NF4 loading.
- The Colab setup cell validates archive paths and extracts the source ZIP into the temporary runtime; persistent dataset outputs are directed to Google Drive.
- The source bundle helper excludes Git metadata, caches, virtual environments, common secret files and model-weight binaries.
- Rights finalization was exercised with a temporary synthetic candidate: the default placeholder approval was rejected without producing output; an explicit, hash-bound approval produced a verified fixture.
- `git diff --check` passed.

## Test coverage added

1. The scenario catalog contains exactly 30 unique scenario IDs across six domains.
2. The JSON output extractor accepts one JSON object and rejects a response with no JSON object.
3. Episode and teacher-review hash bindings validate without a circular provenance dependency.
4. A review against a modified episode fails the exact input SHA-256 check.
5. Teacher model IDs are pinned to the three configured public repositories.
6. The rights approval gate fails closed on the default reject template and accepts only a completed, hash-bound approval record.
7. Each validated candidate is atomically checkpointed; a completed scenario is skipped on resume without loading the model when no work remains.
8. Resume rejects a candidate whose scenario metadata does not match the current catalog.

## Runtime verification boundary

- A prior one-scenario Colab smoke run using the pre-checkpoint runner successfully generated and schema-validated `initiative-01-catalog_gap` on a Tesla T4. Its file was written under `/content/finec4-diagnostic-one/episode.jsonl`; it is not yet part of the persistent Drive dataset and remains `pending_review`.
- The new checkpoint/resume implementation has been verified with synthetic model fixtures only; it has not yet been exercised against the live Colab model.
- No 30-scenario generation run or Teacher B/C review has been completed.
- No real rights decision has been made or marked verified.
- No SFT dataset has been built from real teacher outputs.
- No QLoRA training or GGUF export was run.

These remain runtime milestones, not implementation claims. The next live check should use the updated Colab bundle and notebook, which will adopt the existing one-scenario candidate if it remains in the current runtime, then checkpoint each subsequent candidate to Drive before continuing.


## Follow-up fix — HEA 1.33.1 / FC4-03 notebook 1.33.1

- Corrected prompt ambiguity between the `termination.reason` enum and per-step `decision.reason_codes`; these fields now have separate headings and explicit non-interchangeability.
- Added one bounded validation-repair attempt; invalid output remains uncheckpointed and the original schema remains authoritative.
- Added exact migration support for the published v1.32.2 checkpoint manifest, preserving per-candidate `generator-v0.2` provenance while new candidates use `generator-v0.2.1`.
- Synthetic regression coverage includes the reported `termination.reason = goal_progress` error and checkpoint continuation.
- The fix has not yet been exercised against a live Colab T4 inference run; the updated v1.33.1 bundle and notebook must be run in Colab to verify model behavior.

## FC4-03 notebook 1.33.2 — SentencePiece / Protobuf

The Colab requirements pin SentencePiece 0.2.1 and constrain Protobuf to
`>=5.29,<7`. SentencePiece 0.2.3 includes code generated with Protobuf 7.36.1,
which cannot load with the reported runtime 6.33.6. The notebook checks the
SentencePiece generated module in a fresh Python process after installation.

Use `FC4-03-Teachers-T4-v1.33.2.ipynb` with
`HEA-Colab-FC4-03-v1.33.2.zip`. Upload the ZIP to MyDrive and start a fresh
Colab runtime. Existing dataset checkpoints remain in the same Drive location.
A live Colab T4 run is still required to verify inference.

## FC4-03 notebook 1.33.3 — Colab dependency checks

The global `pip check` result is displayed in full. A separate check validates
the installed dependency closure of the Fine-C4 requirements and PyTorch.
Unrelated Colab package conflicts remain visible without stopping the notebook.
Missing or incompatible Fine-C4 dependencies still stop execution.

The exact global conflict from the reported Colab run was not provided.
Live Colab verification remains pending.

## FC4-03 notebook 1.33.4 — incomplete smoke checkpoints

The notebook preserves smoke candidates without a matching manifest and searches
for an older complete pair. If none exists, it runs a new smoke test with a
unique filename. Full dataset checkpoints still require a matching manifest.
The source bundle is unchanged from 1.33.3. Live Drive behavior remains unverified.

## FC4-03 notebook 1.33.5 — generation diagnostics

The reported generation exit code did not include the child process error.
The notebook now forwards stdout and stderr through Python and includes the last
30 lines in the exception. It preserves the validated smoke manifest when
importing a candidate, writes the manifest before the JSONL, and skips unpaired
smoke files. The source bundle is unchanged from 1.33.4.

The underlying Colab generation failure remains unconfirmed until the child
process output is available. Keep the existing Drive dataset and checkpoints.

## FC4-03 1.33.6 — declared goal repair

The runner now lists the scenario's exact goal IDs in repair prompts and permits
at most two repair attempts. It still rejects undeclared goals and checkpoints
only validated candidates. The published 1.33.5 runner descriptor is accepted
for migration when the remaining manifest fields match. Previously validated
records retain their provenance. Live Colab generation remains to be verified.

## FC4-03 1.33.7 — terminal action normalization

A final step with phase `stop`, action kind `stop`, target `none` and empty
parameters is normalized to the schema-valid `idle` action. The phase remains
`stop`. The runner logs the normalization and computes provenance over the
normalized output. Other invalid actions still require repair or fail validation.

The exact 1.33.6 runner descriptor is recognized for checkpoint migration when
the remaining manifest fields match. Existing candidates are preserved.
Live Colab generation remains unverified.

## FC4-03 1.33.8 — bounded evaluation-score repair

Out-of-range integer evaluation scores are re-requested from the teacher with
the episode evidence and the schema's score bounds. Only the requested fields
are merged into the candidate. The trajectory and other scores remain unchanged.
The normal full-candidate validator still runs before checkpointing.

The exact 1.33.7 runner descriptor is accepted for checkpoint migration when
all other manifest fields match. Live Colab generation remains unverified.

## FC4-03 1.33.9 — teacher review repair

The critic and adjudicator now validate their result against the role-specific
schema and can request up to two corrected results. The complete review is
validated before use. Unknown categories such as `missing_authorization` are
reported to the model for correction. No finding is automatically reclassified.

The exact 1.33.8 generator runner descriptor is recognized for checkpoint
migration when the remaining manifest fields match. Live Colab review remains
unverified.

## FC4-03 1.33.10 — critic authorization category

The critic sometimes repeats `missing_authorization`, which is absent from the
review schema. The runner maps that exact category to `other`, retaining the
finding description and severity. It logs the normalization and hashes the
normalized result. Other unknown categories still require repair.
The exact 1.33.9 generator runner descriptor is accepted for checkpoint migration.
Live Colab review remains unverified.

## FC4-03 1.33.11 — extensible critic category normalization

Unknown critic category strings such as `missing_goal` are stored as `other`,
with the original category prefixed to the finding description. Normalization
only applies when the original label and resulting description fit the schema
limits. Other invalid fields still require repair. The normalized result is
validated and hashed before use.

The exact 1.33.10 generator runner descriptor is accepted for checkpoint
migration when the remaining manifest fields match. Live Colab review remains
unverified.

## FC4-03 1.33.12 — optional nulls and review checkpoints

Optional review fields with an explicit non-null schema type are omitted when
the teacher returns null. Required fields and nullable fields are preserved.
The full review is still validated and the normalized result is hashed.

Each validated critic and adjudicator review is checkpointed separately.
A rerun reuses matching records after validating their manifests, episode
hashes, model metadata and, for adjudication, critic hashes. Mismatches stop
the run without replacing the checkpoint. The final reviews.jsonl is written
after both stages finish. The exact 1.33.11 generator descriptor is supported
for checkpoint migration. Live Colab review remains unverified.

## FC4-03 1.33.13 — adjudicator change lists

A nonempty `required_changes` string within the schema's item limit is wrapped
as a single-item array. Longer or otherwise invalid values still require repair.
The normalized result is validated and hashed.

Review checkpoint manifests from the exact 1.33.12 runner can be migrated when
all other fields match and the saved reviews validate. Existing critic and
adjudicator records are reused without regenerating them. Live Colab verification
remains pending.
