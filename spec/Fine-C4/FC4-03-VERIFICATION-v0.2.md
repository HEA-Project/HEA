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
